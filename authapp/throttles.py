from rest_framework.throttling import AnonRateThrottle


class BurstAnonThrottle(AnonRateThrottle):
    scope = "burst_anon"


class SustainedAnonThrottle(AnonRateThrottle):
    scope = "sustained_anon"


class RegisterThrottle(AnonRateThrottle):
    scope = "register"


class OTPLoginThrottle(AnonRateThrottle):
    scope = "otp_login"


class OTPVerifyThrottle(AnonRateThrottle):
    scope = "otp_verify"


class OTPResendThrottle(AnonRateThrottle):
    scope = "otp_resend"
