// Login state (signals) + token storage.   Owner: Amina A. (JWT flow) / Aitore (screens)
import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, finalize, map, shareReplay, tap } from 'rxjs';
import { LanguageService } from './language.service';
import { MfaChallenge, User } from './models';

interface AuthResponse { access: string; refresh: string; user: User; }
/** Set after the password step; the /mfa screen reads it. Kept in memory only (a page reload means: log in again). */
const ACCESS = 'access_token';
const REFRESH = 'refresh_token';

@Injectable({ providedIn: 'root' })
export class AuthService {
  private http = inject(HttpClient);
  private router = inject(Router);
  private language = inject(LanguageService);

  readonly user = signal<User | null>(null);
  readonly isLoggedIn = computed(() => this.user() !== null);
  readonly role = computed(() => this.user()?.role ?? null);
  /** false until the stored token has been checked (so guards do not redirect too early on reload). */
  readonly sessionReady = signal(false);
  private refreshing$: Observable<string> | null = null;
  readonly pendingMfa = signal<MfaChallenge | null>(null);

  get accessToken(): string | null { return this.read(ACCESS); }
  get refreshToken(): string | null { return this.read(REFRESH); }
  hasToken(): boolean { return !!this.accessToken || !!this.refreshToken; }

  /** Step 1: password. Never logs in by itself - it stores the MFA challenge for the /mfa screen. */
  login(email: string, password: string): Observable<MfaChallenge> {
    return this.http.post<MfaChallenge>('/api/auth/login', { email, password }).pipe(tap(c => this.pendingMfa.set(c)));
  }

  /** A new account must set up its authenticator app first, so it gets the same challenge as a first login. */
  register(body: { email: string; password: string; full_name: string; phone: string; preferred_language: string }): Observable<MfaChallenge> {
    return this.http.post<MfaChallenge>('/api/auth/register', body).pipe(tap(c => this.pendingMfa.set(c)));
  }

  /** Step 2: the 6-digit code. Only now are the JWTs issued and the user logged in. */
  verifyMfa(code: string): Observable<User> {
    const token = this.pendingMfa()?.mfa_token ?? '';
    return this.http.post<AuthResponse>('/api/auth/mfa/verify', { mfa_token: token, code }).pipe(
      tap(r => { this.pendingMfa.set(null); this.accept(r); }), map(r => r.user));
  }

  updateProfile(patch: Partial<Pick<User, 'full_name' | 'phone' | 'preferred_language'>>): Observable<User> {
    return this.http.patch<User>('/api/me', patch).pipe(tap(u => this.user.set(u)));
  }

  /** On page reload: if a token is stored, load the profile again. */
  restoreSession(): void {
    if (!this.hasToken()) { this.sessionReady.set(true); return; }
    this.http.get<User>('/api/me').subscribe({
      next: u => { this.user.set(u); this.sessionReady.set(true); },
      error: () => { this.clear(); this.sessionReady.set(true); },
    });
  }

  /** One refresh at a time, even when several requests fail together. */
  refresh(): Observable<string> {
    if (!this.refreshing$) {
      this.refreshing$ = this.http.post<{ access: string }>('/api/auth/refresh', { refresh: this.refreshToken }).pipe(
        map(r => r.access),
        tap(a => this.write(ACCESS, a)),
        finalize(() => (this.refreshing$ = null)),
        shareReplay(1),
      );
    }
    return this.refreshing$;
  }

  logout(redirect = true): void {
    this.clear();
    if (redirect) this.router.navigate(['/login']);
  }

  private accept(r: AuthResponse): void {
    this.write(ACCESS, r.access);
    this.write(REFRESH, r.refresh);
    this.user.set(r.user);
    this.language.set(r.user.preferred_language);     // the profile language wins after login
  }
  private clear(): void { this.remove(ACCESS); this.remove(REFRESH); this.user.set(null); }

  private read(k: string): string | null { try { return localStorage.getItem(k); } catch { return null; } }
  private write(k: string, v: string): void { try { localStorage.setItem(k, v); } catch { /* ignore */ } }
  private remove(k: string): void { try { localStorage.removeItem(k); } catch { /* ignore */ } }
}
