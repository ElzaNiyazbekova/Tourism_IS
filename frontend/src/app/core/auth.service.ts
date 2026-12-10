// Login state (signals) + token storage.   Owner: Amina A. (JWT flow) / Aitore (screens)
import { HttpClient } from '@angular/common/http';
import { Injectable, computed, inject, signal } from '@angular/core';
import { Router } from '@angular/router';
import { Observable, finalize, map, shareReplay, tap } from 'rxjs';
import { LanguageService } from './language.service';
import { User } from './models';

interface AuthResponse { access: string; refresh: string; user: User; }
export interface MfaChallengeResponse {
  challenge_id: string;
  masked_email: string;
  expires_at: string;
  resend_available_at: string;
}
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
  readonly mfaChallenge = signal<MfaChallengeResponse | null>(null);
  /** false until the stored token has been checked (so guards do not redirect too early on reload). */
  readonly sessionReady = signal(false);
  private refreshing$: Observable<string> | null = null;
  get accessToken(): string | null { return this.read(ACCESS); }
  get refreshToken(): string | null { return this.read(REFRESH); }
  hasToken(): boolean { return !!this.accessToken || !!this.refreshToken; }

  login(email: string, password: string): Observable<MfaChallengeResponse> {
    return this.http.post<MfaChallengeResponse>('/api/auth/login', { email, password }).pipe(
      tap(challenge => this.mfaChallenge.set(challenge)),
    );
  }

  verifyOtp(challengeId: string, otp: string): Observable<User> {
    return this.http.post<AuthResponse>('/api/auth/verify-otp', { challenge_id: challengeId, otp }).pipe(
      tap(r => { this.accept(r); this.mfaChallenge.set(null); }),
      map(r => r.user),
    );
  }

  resendOtp(challengeId: string): Observable<MfaChallengeResponse> {
    return this.http.post<MfaChallengeResponse>('/api/auth/resend-otp', { challenge_id: challengeId }).pipe(
      tap(challenge => this.mfaChallenge.set(challenge)),
    );
  }

  register(body: { email: string; password: string; full_name: string; phone: string; preferred_language: string }): Observable<MfaChallengeResponse> {
    return this.http.post<MfaChallengeResponse>('/api/auth/register', body).pipe(
      tap(challenge => this.mfaChallenge.set(challenge)),
    );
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
    this.http.post('/api/auth/logout', {}).subscribe({ error: () => undefined });
    this.clear();
    this.mfaChallenge.set(null);
    if (redirect) this.router.navigate(['/login']);
  }

  cancelMfa(): void { this.mfaChallenge.set(null); }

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
