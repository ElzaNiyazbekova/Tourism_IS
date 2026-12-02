"""
Two-factor login (TOTP, RFC 6238) for EVERY role.   Works with Google Authenticator, Microsoft Authenticator, Authy, 1Password ...

Flow
  1. POST /api/auth/login    {email, password}      -> 200 {mfa_required: true, mfa_token}                  (MFA already set up)
                                                    or 200 {mfa_setup_required: true, mfa_token, secret, otpauth_uri, qr_svg}
                                                                                                             (first login: scan the QR once)
  2. POST /api/auth/mfa/verify {mfa_token, code}    -> 200 {access, refresh, user}
No JWT is issued until step 2 succeeds. The mfa_token is a signed, 5-minute, single-purpose ticket (it is NOT a JWT and
cannot be used on any other endpoint).
"""
import base64
import io

import pyotp
from django.conf import settings
from django.core import signing
from django.core.cache import cache

SALT = "accounts.mfa.login"


def new_secret() -> str:
    return pyotp.random_base32()          # 32 chars, fits User.mfa_secret (64)


def make_ticket(user) -> str:
    return signing.dumps({"uid": user.pk, "purpose": "mfa"}, salt=SALT)


def read_ticket(token: str):
    """Return the user id, or None when the ticket is missing, forged or older than MFA_TICKET_MINUTES."""
    try:
        data = signing.loads(token, salt=SALT, max_age=settings.MFA_TICKET_MINUTES * 60)
    except signing.BadSignature:          # also covers SignatureExpired
        return None
    return data.get("uid") if data.get("purpose") == "mfa" else None


def otpauth_uri(user, secret: str) -> str:
    return pyotp.TOTP(secret).provisioning_uri(name=user.email, issuer_name=settings.MFA_ISSUER)


def qr_svg_data_uri(uri: str) -> str:
    """QR code as an inline SVG data-URI (pure python, no Pillow needed). Empty string if `qrcode` is not installed."""
    try:
        import qrcode
        import qrcode.image.svg
    except ImportError:                   # the screen then shows the secret for manual entry
        return ""
    buf = io.BytesIO()
    qrcode.make(uri, image_factory=qrcode.image.svg.SvgPathImage, box_size=10).save(buf)
    return "data:image/svg+xml;base64," + base64.b64encode(buf.getvalue()).decode()


def check_code(user, code: str) -> bool:
    """True if `code` is the current TOTP code (+-1 step for clock drift). A code can be used only once."""
    code = "".join(str(code or "").split())
    if not (code.isdigit() and len(code) == 6) or not user.mfa_secret:
        return False
    if not pyotp.TOTP(user.mfa_secret).verify(code, valid_window=1):
        return False
    # replay protection: the same code is refused for the next 90 s (covers the whole +-1 step window)
    return cache.add(f"mfa-used:{user.pk}:{code}", 1, 90)
