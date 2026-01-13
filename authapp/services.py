import secrets
import hashlib
from django.utils import timezone
from django.conf import settings


def generate_token(nbytes: int = 32) -> str:
    return secrets.token_urlsafe(nbytes)


def generate_otp_code(length: int = 6) -> str:
    # numeric OTP
    return str(secrets.randbelow(10**length)).zfill(length)


def hash_otp(otp: str, salt: str) -> str:
    # stable hashing: sha256(salt + otp)
    raw = f"{salt}:{otp}".encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def otp_expires_at():
    return timezone.now() + timezone.timedelta(seconds=settings.OTP_TTL_SECONDS)


def verify_token_expires_at():
    return timezone.now() + timezone.timedelta(
        seconds=settings.EMAIL_VERIFY_TOKEN_TTL_SECONDS
    )


def can_resend(last_sent_at):
    cooldown = timezone.timedelta(seconds=settings.OTP_RESEND_COOLDOWN_SECONDS)
    return timezone.now() >= (last_sent_at + cooldown)
