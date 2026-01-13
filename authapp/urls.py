from django.urls import path
from .views import (
    RegisterView,
    VerifyEmailView,
    LoginView,
    VerifyOTPView,
    ResendOTPView,
    LogoutView,
)

urlpatterns = [
    path("register/", RegisterView.as_view()),
    path("verify-email/", VerifyEmailView.as_view()),
    path("login/", LoginView.as_view()),
    path("verify-otp/", VerifyOTPView.as_view()),
    path("resend-otp/", ResendOTPView.as_view()),
    path("logout/", LogoutView.as_view()),
]
