from rest_framework.throttling import AnonRateThrottle


class LoginThrottle(AnonRateThrottle):
    scope = "auth_login"


class VerifyOtpThrottle(AnonRateThrottle):
    scope = "auth_verify"


class ResendOtpThrottle(AnonRateThrottle):
    scope = "auth_resend"
