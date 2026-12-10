import { Component, DestroyRef, inject, signal } from '@angular/core';
import { takeUntilDestroyed } from '@angular/core/rxjs-interop';
import { ActivatedRoute, Router } from '@angular/router';
import { FormsModule } from '@angular/forms';
import { interval } from 'rxjs';
import { AuthService } from '../../core/auth.service';
import { errorText, toApiError } from '../../core/api-error';
import { TranslateService } from '@ngx-translate/core';

@Component({
  selector: 'app-verify-otp',
  imports: [FormsModule],
  template: `
    <div class="row justify-items-center justify-content-center">
      <div class="col-md-5">
        <div class="card shadow-sm"><div class="card-body p-4">
          <h1 class="h4 mb-2">Verify your identity</h1>
          <p class="text-secondary mb-4">We sent a verification code to {{ challenge()?.masked_email || 'your email' }}</p>
          @if (error()) { <div class="alert alert-danger" role="alert">{{ error() }}</div> }
          @if (success()) { <div class="alert alert-success" role="status">{{ success() }}</div> }
          <form (ngSubmit)="verify()" novalidate>
            <div class="mb-3">
              <label class="form-label" for="otp">Verification code</label>
              <input id="otp" name="otp" type="text" inputmode="numeric" autocomplete="one-time-code"
                     class="form-control form-control-lg text-center fs-3 letter-spacing"
                     maxlength="6" pattern="[0-9]*" [(ngModel)]="otp"
                     (input)="onOtpInput($event)" (paste)="onPaste($event)"
                     [disabled]="verifying() || expired()">
            </div>
            <button class="btn btn-primary w-100" type="submit"
                    [disabled]="otp.length !== 6 || verifying() || expired()">
              @if (verifying()) { <span class="spinner-border spinner-border-sm me-2"></span> }
              Verify
            </button>
          </form>
          <div class="d-flex justify-content-between align-items-center mt-3 small">
            <button type="button" class="btn btn-link p-0" (click)="resend()"
                    [disabled]="resending() || resendSeconds() > 0 || expired()">
              @if (resending()) { <span class="spinner-border spinner-border-sm me-1"></span> }
              Resend code
            </button>
            @if (resendSeconds() > 0) { <span class="text-secondary">Available in {{ resendSeconds() }}s</span> }
          </div>
          <div class="mt-3 text-center small text-secondary">
            @if (expired()) { <span>Verification code expired</span>
            } @else { <span>Code expires in {{ formatTime(expireSeconds()) }}</span> }
          </div>
          <button type="button" class="btn btn-outline-secondary w-100 mt-3" (click)="cancel()">
            Return to login
          </button>
        </div></div>
      </div>
    </div>
  `,
  styles: [`.letter-spacing { letter-spacing: .35rem; } .justify-items-center { }`],
})
export class VerifyOtpComponent {
  private auth = inject(AuthService);
  private router = inject(Router);
  private route = inject(ActivatedRoute);
  private destroyRef = inject(DestroyRef);
  private translate = inject(TranslateService);

  otp = '';
  challenge = this.auth.mfaChallenge;
  verifying = signal(false);
  resending = signal(false);
  expired = signal(false);
  resendSeconds = signal(0);
  expireSeconds = signal(0);
  error = signal('');
  success = signal('');

  constructor() {
    if (!this.challenge()) this.router.navigate(['/login']);
    this.updateCountdowns();
    interval(1000).pipe(takeUntilDestroyed(this.destroyRef)).subscribe(() => this.updateCountdowns());
  }

  onOtpInput(event: Event): void {
    const input = event.target as HTMLInputElement;
    input.value = input.value.replace(/[^0-9]/g, '').slice(0, 6);
    this.otp = input.value;
  }

  onPaste(event: ClipboardEvent): void {
    event.preventDefault();
    const pasted = event.clipboardData?.getData('text')?.replace(/[^0-9]/g, '').slice(0, 6) ?? '';
    this.otp = pasted;
  }

  verify(): void {
    const challenge = this.challenge();
    if (!challenge || this.verifying() || this.otp.length !== 6) return;
    this.verifying.set(true);
    this.error.set('');
    this.success.set('');
    this.auth.verifyOtp(challenge.challenge_id, this.otp).subscribe({
      next: user => {
        this.success.set('Identity verified');
        this.verifying.set(false);
        const returnUrl = this.route.snapshot.queryParamMap.get('returnUrl');
        this.router.navigateByUrl(returnUrl || (user.role === 'guide' ? '/guide' : '/tours'));
      },
      error: e => {
        const err = toApiError(e);
        this.error.set(errorText(this.translate, err.message_key, err.message));
        this.verifying.set(false);
      },
    });
  }

  resend(): void {
    const challenge = this.challenge();
    if (!challenge || this.resending() || this.resendSeconds() > 0) return;
    this.resending.set(true);
    this.error.set('');
    this.success.set('');
    this.auth.resendOtp(challenge.challenge_id).subscribe({
      next: () => {
        this.resending.set(false);
        this.success.set('A new verification code was sent');
        this.otp = '';
        this.updateCountdowns();
      },
      error: e => {
        const err = toApiError(e);
        this.error.set(errorText(this.translate, err.message_key, err.message));
        this.resending.set(false);
        this.updateCountdowns();
      },
    });
  }

  cancel(): void {
    this.auth.cancelMfa();
    this.router.navigate(['/login']);
  }

  formatTime(seconds: number): string {
    const m = Math.floor(seconds / 60);
    const s = seconds % 60;
    return `${m}:${s.toString().padStart(2, '0')}`;
  }

  private updateCountdowns(): void {
    const challenge = this.challenge();
    if (!challenge) return;
    const now = Date.now();
    const expires = Math.max(0, Math.ceil((Date.parse(challenge.expires_at) - now) / 1000));
    const resend = Math.max(0, Math.ceil((Date.parse(challenge.resend_available_at) - now) / 1000));
    this.expireSeconds.set(expires);
    this.resendSeconds.set(resend);
    if (expires === 0) this.expired.set(true);
  }
}
