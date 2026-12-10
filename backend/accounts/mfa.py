import secrets

from django.contrib.auth.hashers import check_password, make_password
from django.conf import settings
from django.core.mail import EmailMultiAlternatives
from django.template.loader import render_to_string

OTP_LENGTH = 6
OTP_TTL_MINUTES = 5
MAX_VERIFICATION_ATTEMPTS = 5
RESEND_COOLDOWN_SECONDS = 60
MAX_RESEND_REQUESTS = 5


def generate_otp():
    return "".join(secrets.choice("0123456789") for _ in range(OTP_LENGTH))


def hash_otp(otp):
    return make_password(otp)


def verify_otp_hash(otp, otp_hash):
    return check_password(otp, otp_hash)


def masked_email(email):
    local, _, domain = email.partition("@")
    if not local or not domain:
        return "your email"
    visible = local[:1]
    return f"{visible}{'*' * max(3, min(8, len(local) - 1))}@{domain}"


def get_mfa_destination(user):
    configured = (getattr(user, "mfa_email", "") or "").strip()
    if configured:
        return configured

    privileged_roles = {"admin", "manager", "analyst"}
    if getattr(user, "role_name", "") in privileged_roles:
        raise ValueError("MFA email is not configured for this staff account")

    return user.email


def send_otp_email(user, otp, expires_at):
    destination = get_mfa_destination(user)

    configured_from = getattr(settings, "DEFAULT_FROM_EMAIL", "Tourism Project <noreply@localhost>")
    host_user = getattr(settings, "EMAIL_HOST_USER", "")
    if host_user and "<" not in configured_from:
        configured_from = f"Tourism Project <{host_user}>"

    context = {"full_name": user.full_name, "otp": otp, "expires_at": expires_at}
    text_body = render_to_string("mfa/otp_email.txt", context)
    html_body = render_to_string("mfa/otp_email.html", context)
    message = EmailMultiAlternatives(
        subject="Tourism Project — Login verification code",
        body=text_body,
        from_email=configured_from,
        to=[destination],
    )
    message.attach_alternative(html_body, "text/html")
    sent = message.send(fail_silently=False)
    if sent != 1:
        raise RuntimeError("OTP email could not be delivered")
