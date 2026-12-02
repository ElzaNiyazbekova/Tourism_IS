// Step 2 of login (and first-time setup): 6-digit authenticator code, all roles.   Owner: Amina A. (security)
// The password step stores a challenge in AuthService.pendingMfa. No challenge (e.g. page reload) -> back to /login.
import { Component, OnInit, inject, signal } from '@angular/core';
import { FormBuilder, ReactiveFormsModule, Validators } from '@angular/forms';
import { DomSanitizer, SafeUrl } from '@angular/platform-browser';
import { ActivatedRoute, Router, RouterLink } from '@angular/router';
import { TranslatePipe, TranslateService } from '@ngx-translate/core';
import { AuthService } from '../../core/auth.service';
import { errorText, toApiError } from '../../core/api-error';

@Component({
  selector: 'app-mfa',
  imports: [ReactiveFormsModule, RouterLink, TranslatePipe],
  template: `
    <div class="row justify-content-center">
      <div class="col-md-5">
        <div class="card shadow-sm"><div class="card-body p-4">
          @if (error() && !challenge()) {
            <div class="alert alert-danger" role="alert">{{ error() }}</div>
            <a class="btn btn-primary w-100" routerLink="/login">{{ 'auth.mfa_back' | translate }}</a>
          }
          @if (challenge(); as c) {
            @if (c.mfa_setup_required) {
              <h1 class="h4 mb-3">{{ 'auth.mfa_setup_title' | translate }}</h1>
              <p class="small text-body-secondary">{{ 'auth.mfa_setup_hint' | translate }}</p>
              @if (qr()) { <div class="text-center mb-3"><img [src]="qr()" alt="QR" width="200" height="200"></div> }
              <p class="small mb-1">{{ 'auth.mfa_manual' | translate }}</p>
              <p class="mb-3"><code class="user-select-all">{{ c.secret }}</code></p>
            } @else {
              <h1 class="h4 mb-3">{{ 'auth.mfa_title' | translate }}</h1>
              <p class="small text-body-secondary">{{ 'auth.mfa_enter_hint' | translate }}</p>
            }
            @if (error()) { <div class="alert alert-danger" role="alert">{{ error() }}</div> }
            <form [formGroup]="form" (ngSubmit)="submit()" novalidate>
              <div class="mb-3">
                <label class="form-label" for="code">{{ 'auth.mfa_code' | translate }}</label>
                <input id="code" class="form-control form-control-lg text-center" formControlName="code" inputmode="numeric"
                       autocomplete="one-time-code" maxlength="7" placeholder="123456" autofocus>
              </div>
              <button class="btn btn-primary w-100" type="submit" [disabled]="form.invalid || loading()">
                @if (loading()) { <span class="spinner-border spinner-border-sm me-2"></span> }
                {{ 'auth.mfa_verify_button' | translate }}
              </button>
            </form>
            <p class="mt-3 mb-0 small"><a routerLink="/login">{{ 'auth.mfa_back' | translate }}</a></p>
          }
        </div></div>
      </div>
    </div>
  `,
})
export class MfaComponent implements OnInit {
  private fb = inject(FormBuilder);
  private auth = inject(AuthService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private translate = inject(TranslateService);
  private sanitizer = inject(DomSanitizer);

  challenge = this.auth.pendingMfa;
  qr = signal<SafeUrl | null>(null);
  loading = signal(false);
  error = signal('');
  form = this.fb.nonNullable.group({ code: ['', [Validators.required, Validators.pattern(/^\s*\d{3}\s?\d{3}\s*$/)]] });

  ngOnInit(): void {
    const c = this.auth.pendingMfa();
    if (!c) { this.router.navigate(['/login']); return; }
    // data: URI made by our own API (an <img> never runs scripts), so it is safe to trust here.
    if (c.qr_svg?.startsWith('data:image/svg+xml;base64,')) this.qr.set(this.sanitizer.bypassSecurityTrustUrl(c.qr_svg));
  }

  submit(): void {
    if (this.form.invalid) return;
    this.loading.set(true);
    this.error.set('');
    this.auth.verifyMfa(this.form.getRawValue().code.replace(/\s/g, '')).subscribe({
      next: u => this.router.navigateByUrl(this.route.snapshot.queryParamMap.get('returnUrl') || (u.role === 'guide' ? '/guide' : '/tours')),
      error: e => {
        const err = toApiError(e);
        this.error.set(errorText(this.translate, err.message_key, err.message));
        this.loading.set(false);
        this.form.reset({ code: '' });
        if (err.code === 'mfa_token_invalid') this.auth.pendingMfa.set(null);     // ticket expired: show message + link back to login
      },
    });
  }
}
