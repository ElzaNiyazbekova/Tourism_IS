"""
Tests: register, login, two-factor (MFA) login for every role, lockout, role permission classes.
Owner: Dastan (Testing) / Amina A. (security)      Run:  python manage.py test accounts
"""
from unittest import mock

import pyotp
from django.core.cache import cache
from django.test import TestCase, override_settings

from accounts.models import Role, User
from core.testing import PASSWORD, client_for, make_user


def login_with_mfa(client, user, password=PASSWORD):
    """Both login steps. Returns (step1 response, step2 response)."""
    step1 = client.post("/api/auth/login", {"email": user.email, "password": password}, format="json")
    user.refresh_from_db()
    code = pyotp.TOTP(user.mfa_secret).now()
    step2 = client.post("/api/auth/mfa/verify", {"mfa_token": step1.data["mfa_token"], "code": code}, format="json")
    return step1, step2


def mfa_user(**kw):
    u = make_user(**kw)
    u.mfa_enabled, u.mfa_secret = True, pyotp.random_base32()
    u.save(update_fields=["mfa_enabled", "mfa_secret"])
    return u


class AuthTests(TestCase):
    def test_R1_register_creates_tourist_and_hashes_password(self):
        r = client_for().post("/api/auth/register", {"email": "New@Example.com", "password": "Better#Pass99",
                                                     "full_name": "New User"}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        u = User.objects.get(email="new@example.com")
        self.assertEqual(u.role.name, "tourist")
        self.assertNotIn("Better#Pass99", u.password)                    # only a hash is stored
        self.assertTrue(u.password.startswith("pbkdf2_"))
        self.assertNotIn("access", r.data)                               # no JWT before the second factor
        self.assertTrue(r.data["mfa_setup_required"])
        self.assertEqual(r.data["secret"], u.mfa_secret)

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

    def test_L1_login_ok_and_wrong_password(self):
        mfa_user(email="a@example.com")
        c = client_for()
        ok = login_with_mfa(c, User.objects.get(email="a@example.com"))[1]
        self.assertEqual(ok.status_code, 200)
        self.assertEqual(ok.data["user"]["role"], "tourist")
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

    def test_L3_token_gives_access_to_me(self):
        u = mfa_user(email="me@example.com", full_name="Me Myself")
        c = client_for()
        tokens = login_with_mfa(c, u)[1].data
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {tokens['access']}")
        self.assertEqual(c.get("/api/me").data["full_name"], "Me Myself")
        self.assertEqual(client_for().get("/api/me").status_code, 401)
        patched = c.patch("/api/me", {"preferred_language": "kk"}, format="json")
        self.assertEqual(patched.data["preferred_language"], "kk")


class MfaTests(TestCase):
    def setUp(self):
        cache.clear()

    def test_M1_password_alone_never_gives_tokens_for_any_role(self):
        for role in Role.NAMES:
            u = mfa_user(role=role)
            r = client_for().post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json")
            self.assertEqual(r.status_code, 200, role)
            self.assertTrue(r.data["mfa_required"], role)
            self.assertNotIn("access", r.data, role)
            self.assertNotIn("refresh", r.data, role)

    def test_M2_two_steps_issue_tokens_for_every_role(self):
        for role in Role.NAMES:
            u = mfa_user(role=role)
            cache.clear()
            _, ok = login_with_mfa(client_for(), u)
            self.assertEqual(ok.status_code, 200, role)
            self.assertEqual(ok.data["user"]["role"], role)
            self.assertIn("access", ok.data)

    def test_M3_wrong_code_rejected_and_counts_towards_lockout(self):
        u = mfa_user()
        c = client_for()
        token = c.post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json").data["mfa_token"]
        codes = [c.post("/api/auth/mfa/verify", {"mfa_token": token, "code": "000000"}, format="json").status_code for _ in range(5)]
        self.assertEqual(codes, [401, 401, 401, 401, 423])
        u.refresh_from_db()
        self.assertTrue(u.is_locked)
        right = pyotp.TOTP(u.mfa_secret).now()                     # even the right code is refused while locked
        self.assertEqual(c.post("/api/auth/mfa/verify", {"mfa_token": token, "code": right}, format="json").status_code, 423)

    def test_M4_invalid_forged_or_expired_ticket(self):
        u = mfa_user()
        code = pyotp.TOTP(u.mfa_secret).now()
        for bad in ("", "garbage", "abc:def:ghi"):
            r = client_for().post("/api/auth/mfa/verify", {"mfa_token": bad, "code": code}, format="json")
            self.assertEqual((r.status_code, r.data["code"]), (401, "mfa_token_invalid"), bad)
        token = client_for().post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json").data["mfa_token"]
        with mock.patch("accounts.mfa.settings.MFA_TICKET_MINUTES", -1):      # ticket is already "older" than the limit
            r = client_for().post("/api/auth/mfa/verify", {"mfa_token": token, "code": code}, format="json")
        self.assertEqual(r.data["code"], "mfa_token_invalid")

    def test_M5_a_code_works_only_once(self):
        u = mfa_user()
        c = client_for()
        token = c.post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json").data["mfa_token"]
        code = pyotp.TOTP(u.mfa_secret).now()
        self.assertEqual(c.post("/api/auth/mfa/verify", {"mfa_token": token, "code": code}, format="json").status_code, 200)
        again = c.post("/api/auth/mfa/verify", {"mfa_token": token, "code": code}, format="json")
        self.assertEqual((again.status_code, again.data["code"]), (401, "mfa_invalid_code"))

    def test_M6_first_login_without_mfa_must_enrol_then_it_is_switched_on(self):
        u = make_user(role="manager")                                # mfa_enabled = False
        c = client_for()
        step1 = c.post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json")
        self.assertTrue(step1.data["mfa_setup_required"])
        self.assertNotIn("access", step1.data)
        self.assertTrue(step1.data["otpauth_uri"].startswith("otpauth://totp/"))
        self.assertTrue(step1.data["qr_svg"].startswith("data:image/svg+xml;base64,"))
        secret = step1.data["secret"]
        again = c.post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json")
        self.assertEqual(again.data["secret"], secret)               # reload before confirming keeps the same QR code
        wrong = c.post("/api/auth/mfa/verify", {"mfa_token": step1.data["mfa_token"], "code": "123456"}, format="json")
        self.assertEqual(wrong.status_code, 401)
        u.refresh_from_db()
        self.assertFalse(u.mfa_enabled)                              # not enabled until a real code is confirmed
        ok = c.post("/api/auth/mfa/verify", {"mfa_token": step1.data["mfa_token"], "code": pyotp.TOTP(secret).now()}, format="json")
        self.assertEqual(ok.status_code, 200)
        u.refresh_from_db()
        self.assertTrue(u.mfa_enabled)
        self.assertTrue(ok.data["user"]["mfa_enabled"])

    def test_M7_ticket_is_not_a_jwt(self):
        u = mfa_user()
        c = client_for()
        token = c.post("/api/auth/login", {"email": u.email, "password": PASSWORD}, format="json").data["mfa_token"]
        c.credentials(HTTP_AUTHORIZATION=f"Bearer {token}")
        self.assertEqual(c.get("/api/me").status_code, 401)

    def test_M8_secret_never_leaks_through_me(self):
        u = mfa_user()
        _, ok = login_with_mfa(client_for(), u)
        c = client_for(); c.credentials(HTTP_AUTHORIZATION=f"Bearer {ok.data['access']}")
        self.assertNotIn(u.mfa_secret, c.get("/api/me").content.decode())
        self.assertNotIn("mfa_secret", ok.data["user"])

    @override_settings(MFA_SHARED_SECRET="JBSWY3DPEHPK3PXP")
    def test_M9_shared_secret_mode_every_new_user_gets_the_same_key(self):
        a, b = make_user(role="tourist"), make_user(role="manager")
        self.assertEqual((a.mfa_secret, b.mfa_secret), ("JBSWY3DPEHPK3PXP", "JBSWY3DPEHPK3PXP"))
        self.assertTrue(a.mfa_enabled and b.mfa_enabled)
        reg = client_for().post("/api/auth/register", {"email": "shared@example.com", "password": "Better#Pass99", "full_name": "S"}, format="json")
        self.assertTrue(reg.data["mfa_required"])                    # already set up: only the 6-digit code is asked
        u = User.objects.get(email="shared@example.com")
        self.assertEqual(u.mfa_secret, "JBSWY3DPEHPK3PXP")
        ok = client_for().post("/api/auth/mfa/verify", {"mfa_token": reg.data["mfa_token"], "code": pyotp.TOTP("JBSWY3DPEHPK3PXP").now()}, format="json")
        self.assertEqual(ok.status_code, 200)

    def test_M9_shared_key_mode_new_users_need_no_qr_and_share_one_key(self):
        shared = "JBSWY3DPEHPK3PXP"
        with self.settings(MFA_SHARED_SECRET=shared):
            r = client_for().post("/api/auth/register", {"email": "shared@example.com", "password": "Better#Pass99", "full_name": "S"}, format="json")
            self.assertEqual(r.status_code, 201)
            self.assertTrue(r.data["mfa_required"])
            self.assertNotIn("secret", r.data)                       # no QR / secret shown
            self.assertNotIn("access", r.data)                       # still no login without the code
            ok = client_for().post("/api/auth/mfa/verify", {"mfa_token": r.data["mfa_token"], "code": pyotp.TOTP(shared).now()}, format="json")
            self.assertEqual(ok.status_code, 200)
            other = make_user(role="guide")                          # an account created any other way (own secret or none)
            cache.clear()
            _, ok2 = login_with_mfa(client_for(), other)
            self.assertEqual(ok2.status_code, 200)
            self.assertEqual(User.objects.get(pk=other.pk).mfa_secret, shared)
