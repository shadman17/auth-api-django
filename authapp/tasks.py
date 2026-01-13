from celery import shared_task
from django.core.mail import send_mail
from django.conf import settings
from django.utils import timezone
from .models import LoginOTP, EmailVerificationToken


@shared_task
def send_verification_email(to_email: str, token: str):
    subject = "Verify your email"
    verify_url = f"http://localhost:8000/api/auth/verify-email/"  # adjust for prod
    body = (
        f"Use this token to verify your email:\n\n{token}\n\nPOST it to: {verify_url}"
    )
    send_mail(
        subject, body, settings.DEFAULT_FROM_EMAIL, [to_email], fail_silently=False
    )


@shared_task
def send_login_otp_email(to_email: str, otp: str):
    subject = "Your Login OTP"
    body = (
        f"Your OTP is: {otp}\nIt expires in {settings.OTP_TTL_SECONDS//60} minute(s)."
    )
    send_mail(
        subject, body, settings.DEFAULT_FROM_EMAIL, [to_email], fail_silently=False
    )


@shared_task
def cleanup_expired_otps():
    now = timezone.now()
    LoginOTP.objects.filter(expires_at__lte=now).delete()
    EmailVerificationToken.objects.filter(
        expires_at__lte=now, used_at__isnull=True
    ).delete()
