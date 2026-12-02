"""
Switch on / reset two-factor login (TOTP) from the command line.   Owner: Amina A.

  python manage.py mfa_setup --all                          # every user gets MFA; secret = DEMO_MFA_SECRET (demo data only!)
  python manage.py mfa_setup manager@example.com --show-code
  python manage.py mfa_setup tourist1@example.com --random --show-uri   # own random secret + otpauth:// link for a phone
  python manage.py mfa_setup guide3@example.com --reset     # lost phone: next login shows a fresh QR code to scan again

The shared demo secret is only meant for the seeded demo accounts so a lecturer / tester can log in with one authenticator entry.
Real accounts enrol themselves on first login (secret generated per user, shown once as a QR code).
"""
import os

import pyotp
from django.conf import settings
from django.core.management.base import BaseCommand, CommandError

from accounts import mfa
from accounts.models import User

DEMO_SECRET = settings.MFA_SHARED_SECRET or os.environ.get("DEMO_MFA_SECRET", "JBSWY3DPEHPK3PXP")      # documented in Runner.md; demo accounts only


def enrol_demo(users=None, secret=DEMO_SECRET):
    """Enable MFA with one shared secret for the given users (all users when None). Returns how many were changed."""
    qs = User.objects.all() if users is None else users
    return qs.update(mfa_enabled=True, mfa_secret=secret)


class Command(BaseCommand):
    help = "Enable, reset or inspect TOTP two-factor login for users."

    def add_arguments(self, parser):
        parser.add_argument("emails", nargs="*", help="user e-mails (omit when using --all)")
        parser.add_argument("--all", action="store_true", help="every user in the database")
        parser.add_argument("--random", action="store_true", help="generate a different random secret per user instead of the demo secret")
        parser.add_argument("--reset", action="store_true", help="disable MFA and clear the secret; the user enrols again at next login")
        parser.add_argument("--show-code", action="store_true", help="print the current 6-digit code (testing without a phone)")
        parser.add_argument("--show-uri", action="store_true", help="print the otpauth:// link (paste into a QR generator / authenticator app)")

    def handle(self, *args, emails, all, random, reset, show_code, show_uri, **opts):
        if bool(emails) == bool(all):
            raise CommandError("Give one or more e-mails, or --all (not both).")
        users = User.objects.select_related("role").order_by("id") if all else User.objects.select_related("role").filter(email__in=[e.lower() for e in emails])
        found = {u.email for u in users}
        missing = [e for e in emails if e.lower() not in found]
        if missing:
            raise CommandError(f"No such user: {', '.join(missing)}")

        for user in users:
            if reset:
                user.mfa_enabled, user.mfa_secret = False, ""
            else:
                user.mfa_enabled = True
                user.mfa_secret = mfa.new_secret() if random else DEMO_SECRET
            user.save(update_fields=["mfa_enabled", "mfa_secret"])

            line = f"{user.email:<28} {user.role.name:<8} MFA {'ON ' if user.mfa_enabled else 'OFF'}"
            if user.mfa_secret and show_code:
                line += f"  code now: {pyotp.TOTP(user.mfa_secret).now()}"
            if user.mfa_secret and (random or show_uri) and not reset:
                line += f"  secret: {user.mfa_secret}"
            self.stdout.write(line)
            if user.mfa_secret and show_uri:
                self.stdout.write(f"    {mfa.otpauth_uri(user, user.mfa_secret)}")
        self.stdout.write(self.style.SUCCESS(f"Done: {len(users)} user(s)."))
