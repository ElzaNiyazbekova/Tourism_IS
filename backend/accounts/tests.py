"""
Tests: register, login, lockout, role permission classes.
Owner: Dastan (Testing) / Amina A. (security)      Run:  python manage.py test accounts
"""
from datetime import timedelta
from unittest.mock import patch

from django.core import mail
from django.core.cache import cache
from django.contrib.auth.hashers import check_password
from django.test import TestCase, override_settings
from django.utils import timezone

from accounts.models import MfaChallenge, User
from core.testing import PASSWORD, client_for, make_user


class AuthTests(TestCase):
    def setUp(self):
        cache.clear()

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_R1_register_creates_tourist_and_hashes_password(self):
        r = client_for().post("/api/auth/register", {"email": "New@Example.com", "password": "Better#Pass99",
                                                     "full_name": "New User"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        u = User.objects.get(email="new@example.com")
        self.assertEqual(u.role.name, "tourist")
        self.assertNotIn("Better#Pass99", u.password)                    # only a hash is stored
        self.assertTrue(u.password.startswith("pbkdf2_"))
        self.assertIn("challenge_id", r.data)
        self.assertNotIn("access", r.data)
        self.assertNotIn("refresh", r.data)

    def test_R2_password_rules(self):
        for pw, code in (("12345678", "password_entirely_numeric"), ("short1", "password_too_short"),
                         ("password", "password_too_common")):
            r = client_for().post("/api/auth/register", {"email": f"{pw}@example.com", "password": pw, "full_name": "X"}, format="json")
            self.assertEqual(r.status_code, 400, pw)
            codes = [e["message_key"] for e in r.data["field_errors"]["password"]]
            self.assertIn(f"errors.field.{code}", codes, (pw, codes))

    def test_R3_duplicate_email_rejected(self):
        make_user(email="dup@example.com")
        r = client_for().post("/api/auth/register", {"email": "DUP@example.com", "password": "Better#Pass99", "full_name": "X"}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertEqual(r.data["field_errors"]["email"][0]["message_key"], "errors.field.unique")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_L1_login_ok_and_wrong_password(self):
        make_user(email="a@example.com")
        c = client_for()
        ok = c.post("/api/auth/login", {"email": "a@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(ok.status_code, 200)
        self.assertIn("challenge_id", ok.data)
        bad = c.post("/api/auth/login", {"email": "a@example.com", "password": "nope"}, format="json")
        self.assertEqual((bad.status_code, bad.data["code"]), (401, "invalid_credentials"))
        unknown = c.post("/api/auth/login", {"email": "ghost@example.com", "password": "nope"}, format="json")
        self.assertEqual((unknown.status_code, unknown.data["code"]), (401, "invalid_credentials"))   # same answer

    def test_L2_lockout_after_five_failures(self):
        u = make_user(email="lock@example.com")
        c = client_for()
        codes = [c.post("/api/auth/login", {"email": u.email, "password": "bad"}, format="json").status_code for _ in range(5)]
        self.assertEqual(codes, [401, 401, 401, 401, 423])
        u.refresh_from_db()
        self.assertTrue(u.is_locked)
        self.assertEqual(c.post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json").status_code, 423)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_L3_token_gives_access_to_me(self):
        u = make_user(email="me@example.com", full_name="Me Myself")
        c = client_for()
        challenge = c.post("/api/auth/login", {"email": "me@example.com", "password": PASSWORD}, format="json").data
        otp_challenge = MfaChallenge.objects.get(challenge_id=challenge["challenge_id"])
        otp = "123456"
        from django.contrib.auth.hashers import make_password
        otp_challenge.otp_hash = make_password(otp)
        otp_challenge.save(update_fields=["otp_hash"])
        tokens = c.post("/api/auth/verify-otp", {"challenge_id": challenge["challenge_id"], "otp": otp}, format="json").data
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(c.get("/api/me").data["full_name"], "Me Myself")
        self.assertEqual(client_for().get("/api/me").status_code, 401)
        patched = c.patch("/api/me", {"preferred_language": "kk"}, format="json")
        self.assertEqual(patched.data["preferred_language"], "kk")

    def set_otp(self, challenge, otp="123456"):
        from django.contrib.auth.hashers import make_password
        challenge.otp_hash = make_password(otp)
        challenge.save(update_fields=["otp_hash"])
        return otp

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M1_email_delivery_and_successful_verification(self):
        make_user(email="mfa@example.com")
        c = client_for()
        login = c.post("/api/auth/login", {"email": "mfa@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(login.status_code, 200)
        self.assertEqual(len(mail.outbox), 1)
        challenge = MfaChallenge.objects.get(challenge_id=login.data["challenge_id"])
        otp = self.set_otp(challenge)
        verify = c.post("/api/auth/verify-otp", {"challenge_id": login.data["challenge_id"], "otp": otp}, format="json")
        self.assertEqual(verify.status_code, 200)
        self.assertIn("access", verify.data)
        challenge.refresh_from_db()
        self.assertIsNotNone(challenge.consumed_at)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M2_incorrect_expired_reuse_and_attempt_limit(self):
        make_user(email="mfa2@example.com")
        c = client_for()
        login = c.post("/api/auth/login", {"email": "mfa2@example.com", "password": PASSWORD}, format="json")
        challenge = MfaChallenge.objects.get(challenge_id=login.data["challenge_id"])
        self.set_otp(challenge, "123456")
        bad = c.post("/api/auth/verify-otp", {"challenge_id": login.data["challenge_id"], "otp": "654321"}, format="json")
        self.assertEqual(bad.status_code, 401)
        challenge.refresh_from_db()
        self.assertEqual(challenge.verification_attempts, 1)

        challenge.expires_at = timezone.now() - timedelta(seconds=1)
        challenge.save(update_fields=["expires_at"])
        expired = c.post("/api/auth/verify-otp", {"challenge_id": login.data["challenge_id"], "otp": "123456"}, format="json")
        self.assertEqual(expired.status_code, 400)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M3_max_attempts_and_otp_reuse_prevention(self):
        make_user(email="mfa3@example.com")
        c = client_for()
        login = c.post("/api/auth/login", {"email": "mfa3@example.com", "password": PASSWORD}, format="json")
        cid = login.data["challenge_id"]
        challenge = MfaChallenge.objects.get(challenge_id=cid)
        otp = self.set_otp(challenge)
        success = c.post("/api/auth/verify-otp", {"challenge_id": cid, "otp": otp}, format="json")
        self.assertEqual(success.status_code, 200)
        reuse = c.post("/api/auth/verify-otp", {"challenge_id": cid, "otp": otp}, format="json")
        self.assertEqual(reuse.status_code, 400)

        make_user(email="mfa4@example.com")
        c2 = client_for()
        login2 = c2.post("/api/auth/login", {"email": "mfa4@example.com", "password": PASSWORD}, format="json")
        cid2 = login2.data["challenge_id"]
        for _ in range(5):
            response = c2.post("/api/auth/verify-otp", {"challenge_id": cid2, "otp": "999999"}, format="json")
        self.assertIn(response.status_code, (401, 429))

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M4_resend_cooldown_max_and_previous_otp_invalidation(self):
        make_user(email="mfa5@example.com")
        c = client_for()
        login = c.post("/api/auth/login", {"email": "mfa5@example.com", "password": PASSWORD}, format="json")
        cid = login.data["challenge_id"]
        challenge = MfaChallenge.objects.get(challenge_id=cid)
        old_hash = challenge.otp_hash
        cooldown = c.post("/api/auth/resend-otp", {"challenge_id": cid}, format="json")
        self.assertEqual(cooldown.status_code, 429)

        challenge.last_resend_at = timezone.now() - timedelta(seconds=61)
        challenge.save(update_fields=["last_resend_at"])
        resend = c.post("/api/auth/resend-otp", {"challenge_id": cid}, format="json")
        self.assertEqual(resend.status_code, 200)
        challenge.refresh_from_db()
        self.assertNotEqual(challenge.otp_hash, old_hash)

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M4b_maximum_resend_requests(self):
        make_user(email="resendlimit@example.com")
        c = client_for()
        login = c.post("/api/auth/login", {"email": "resendlimit@example.com", "password": PASSWORD}, format="json")
        cid = login.data["challenge_id"]
        challenge = MfaChallenge.objects.get(challenge_id=cid)
        challenge.resend_count = 5
        challenge.last_resend_at = timezone.now() - timedelta(seconds=61)
        challenge.save(update_fields=["resend_count", "last_resend_at"])
        response = c.post("/api/auth/resend-otp", {"challenge_id": cid}, format="json")
        self.assertEqual(response.status_code, 429)

    @patch("accounts.views.send_otp_email", side_effect=RuntimeError("SMTP unavailable"))
    def test_M5_smtp_delivery_failure_creates_no_usable_challenge(self, mock_send):
        make_user(email="smtp@example.com")
        c = client_for()
        login = c.post("/api/auth/login", {"email": "smtp@example.com", "password": PASSWORD}, format="json")
        self.assertEqual(login.status_code, 502)
        self.assertNotIn("challenge_id", login.data)
        self.assertFalse(MfaChallenge.objects.filter(user__email="smtp@example.com").exists())

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M6_admin_login_uses_username_and_mfa_email(self):
        admin = make_user(role="admin", email="primary-admin@example.com", username="admin",
                          mfa_email="tourism.is.admins@gmail.com")
        c = client_for()
        login = c.post("/api/auth/login", {"username": "admin", "password": PASSWORD}, format="json")
        self.assertEqual(login.status_code, 200)
        self.assertNotIn("access", login.data)
        self.assertEqual(len(mail.outbox), 1)
        self.assertEqual(mail.outbox[0].to, ["tourism.is.admins@gmail.com"])

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M7_staff_account_without_mfa_email_is_blocked(self):
        make_user(role="manager", email="manager-nomfa@example.com", username="manager1")
        c = client_for()
        login = c.post("/api/auth/login", {"username": "manager1", "password": PASSWORD}, format="json")
        self.assertEqual(login.status_code, 400)
        self.assertEqual(login.data["code"], "mfa_email_not_configured")

    @override_settings(EMAIL_BACKEND="django.core.mail.backends.locmem.EmailBackend")
    def test_M8_staff_account_uses_separate_mfa_email(self):
        make_user(role="manager", email="manager-login@example.com", username="manager2",
                  mfa_email="manager.personal@example.com")
        c = client_for()
        login = c.post("/api/auth/login", {"username": "manager2", "password": PASSWORD}, format="json")
        self.assertEqual(login.status_code, 200)
        self.assertEqual(mail.outbox[0].to, ["manager.personal@example.com"])
