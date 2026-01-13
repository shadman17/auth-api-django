from django.contrib.auth.models import User
from django.utils import timezone
from django.conf import settings
from django.db import transaction

from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework import status, permissions

from rest_framework_simplejwt.tokens import RefreshToken
from django_ratelimit.decorators import ratelimit
from django.utils.decorators import method_decorator

from .models import EmailVerificationToken, LoginOTP
from .serializers import (
    RegisterSerializer,
    VerifyEmailSerializer,
    LoginSerializer,
    VerifyOTPSerializer,
    ResendOTPSerializer,
    LogoutSerializer,
    DetailSerializer,
    TokenPairSerializer,
)
from .services import (
    generate_token,
    generate_otp_code,
    hash_otp,
    otp_expires_at,
    verify_token_expires_at,
    can_resend,
)
from .tasks import send_verification_email, send_login_otp_email
from .throttles import (
    RegisterThrottle,
    OTPLoginThrottle,
    OTPVerifyThrottle,
    OTPResendThrottle,
)
from django.contrib.auth import authenticate

from drf_spectacular.utils import (
    extend_schema,
    OpenApiExample,
    OpenApiResponse,
)
from drf_spectacular.types import OpenApiTypes


@extend_schema(
    tags=["Auth"],
    request=RegisterSerializer,
    responses={
        201: DetailSerializer,
        400: OpenApiResponse(description="User already exists / validation error"),
        429: OpenApiResponse(description="Rate limit exceeded"),
    },
    examples=[
        OpenApiExample(
            "Register request",
            value={"email": "user@example.com", "password": "StrongPass123"},
            request_only=True,
        ),
        OpenApiExample(
            "Register response",
            value={
                "detail": "Registered. Please verify your email to activate your account."
            },
            response_only=True,
        ),
    ],
    description="Register a user. Creates an inactive user and sends a verification email asynchronously.",
)
class RegisterView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [RegisterThrottle]

    @method_decorator(ratelimit(key="ip", rate="5/m", block=True))
    def post(self, request):
        ser = RegisterSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        email = ser.validated_data["email"].lower().strip()
        password = ser.validated_data["password"]

        if User.objects.filter(username=email).exists():
            return Response(
                {"detail": "User already exists."}, status=status.HTTP_400_BAD_REQUEST
            )

        with transaction.atomic():
            user = User.objects.create_user(
                username=email,
                email=email,
                password=password,
                is_active=False,  # IMPORTANT: locked until verification
            )

            token = generate_token()
            EmailVerificationToken.objects.create(
                user=user,
                token=token,
                expires_at=verify_token_expires_at(),
            )

        send_verification_email.delay(email, token)

        return Response(
            {
                "detail": "Registered. Please verify your email to activate your account."
            },
            status=status.HTTP_201_CREATED,
        )


@extend_schema(
    tags=["Auth"],
    request=VerifyEmailSerializer,
    responses={
        200: DetailSerializer,
        400: OpenApiResponse(description="Invalid/expired/used token"),
    },
    examples=[
        OpenApiExample(
            "Verify email request",
            value={"token": "email_verification_token"},
            request_only=True,
        ),
        OpenApiExample(
            "Verify email response",
            value={"detail": "Email verified. You can now login."},
            response_only=True,
        ),
    ],
    description="Verify email using token. Activates the user account.",
)
class VerifyEmailView(APIView):
    permission_classes = [permissions.AllowAny]

    def post(self, request):
        ser = VerifyEmailSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        token = ser.validated_data["token"].strip()
        obj = (
            EmailVerificationToken.objects.select_related("user")
            .filter(token=token)
            .first()
        )

        if not obj:
            return Response(
                {"detail": "Invalid token."}, status=status.HTTP_400_BAD_REQUEST
            )
        if obj.is_used:
            return Response(
                {"detail": "Token already used."}, status=status.HTTP_400_BAD_REQUEST
            )
        if obj.is_expired:
            return Response(
                {"detail": "Token expired."}, status=status.HTTP_400_BAD_REQUEST
            )

        obj.used_at = timezone.now()
        obj.save(update_fields=["used_at"])

        user = obj.user
        user.is_active = True
        user.save(update_fields=["is_active"])

        return Response(
            {"detail": "Email verified. You can now login."}, status=status.HTTP_200_OK
        )


@extend_schema(
    tags=["Auth"],
    request=LoginSerializer,
    responses={
        200: DetailSerializer,
        400: OpenApiResponse(description="Invalid credentials"),
        403: OpenApiResponse(description="Email not verified"),
        429: OpenApiResponse(description="Rate limit exceeded"),
    },
    examples=[
        OpenApiExample(
            "Login request",
            value={"email": "user@example.com", "password": "StrongPass123"},
            request_only=True,
        ),
        OpenApiExample(
            "Login response",
            value={"detail": "OTP sent to email. Verify OTP to complete login."},
            response_only=True,
        ),
    ],
    description="Login step 1: validates password and sends OTP to email asynchronously.",
)
class LoginView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [OTPLoginThrottle]

    @method_decorator(ratelimit(key="ip", rate="5/m", block=True))
    def post(self, request):
        ser = LoginSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        email = ser.validated_data["email"].lower().strip()
        password = ser.validated_data["password"]

        user = User.objects.filter(username=email).first()
        if not user:
            return Response(
                {"detail": "Invalid credentials."}, status=status.HTTP_400_BAD_REQUEST
            )

        if not user.is_active:
            return Response(
                {"detail": "Email not verified. Please verify first."},
                status=status.HTTP_403_FORBIDDEN,
            )

        user_auth = authenticate(username=email, password=password)
        if not user_auth:
            return Response(
                {"detail": "Invalid credentials."}, status=status.HTTP_400_BAD_REQUEST
            )

        # Create new OTP each login request; delete old unverified OTPs to reduce confusion
        LoginOTP.objects.filter(user=user, verified_at__isnull=True).delete()

        otp = generate_otp_code(6)
        otp_hash = hash_otp(otp, salt=str(user.id))

        otp_obj = LoginOTP.objects.create(
            user=user,
            otp_hash=otp_hash,
            expires_at=otp_expires_at(),
            last_sent_at=timezone.now(),
        )

        send_login_otp_email.delay(user.email, otp)

        return Response(
            {"detail": "OTP sent to email. Verify OTP to complete login."},
            status=status.HTTP_200_OK,
        )


@extend_schema(
    tags=["Auth"],
    request=VerifyOTPSerializer,
    responses={
        200: TokenPairSerializer,
        400: OpenApiResponse(description="Invalid OTP / expired OTP / no pending OTP"),
        429: OpenApiResponse(description="Rate limit exceeded"),
    },
    examples=[
        OpenApiExample(
            "Verify OTP request",
            value={"email": "user@example.com", "otp": "123456"},
            request_only=True,
        ),
        OpenApiExample(
            "Verify OTP response",
            value={"access": "jwt_access_token", "refresh": "jwt_refresh_token"},
            response_only=True,
        ),
    ],
    description="Login step 2: verifies OTP and returns JWT access & refresh tokens.",
)
class VerifyOTPView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [OTPVerifyThrottle]

    @method_decorator(ratelimit(key="ip", rate="10/m", block=True))
    def post(self, request):
        ser = VerifyOTPSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        email = ser.validated_data["email"].lower().strip()
        otp = ser.validated_data["otp"].strip()

        user = User.objects.filter(username=email).first()
        if not user or not user.is_active:
            return Response(
                {"detail": "Invalid request."}, status=status.HTTP_400_BAD_REQUEST
            )

        otp_obj = (
            LoginOTP.objects.filter(user=user, verified_at__isnull=True)
            .order_by("-created_at")
            .first()
        )
        if not otp_obj:
            return Response(
                {"detail": "No pending OTP. Please login again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if otp_obj.is_expired:
            return Response(
                {"detail": "OTP expired. Please login again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        # Basic attempt tracking (optional)
        otp_obj.attempts += 1
        otp_obj.save(update_fields=["attempts"])

        expected = otp_obj.otp_hash
        got = hash_otp(otp, salt=str(user.id))
        if got != expected:
            return Response(
                {"detail": "Invalid OTP."}, status=status.HTTP_400_BAD_REQUEST
            )

        otp_obj.verified_at = timezone.now()
        otp_obj.save(update_fields=["verified_at"])

        refresh = RefreshToken.for_user(user)
        return Response(
            {"access": str(refresh.access_token), "refresh": str(refresh)},
            status=status.HTTP_200_OK,
        )


@extend_schema(
    tags=["Auth"],
    request=ResendOTPSerializer,
    responses={
        200: DetailSerializer,
        400: OpenApiResponse(description="No pending OTP / invalid request"),
        429: OpenApiResponse(description="Cooldown not passed or rate limit exceeded"),
    },
    examples=[
        OpenApiExample(
            "Resend OTP request",
            value={"email": "user@example.com"},
            request_only=True,
        ),
        OpenApiExample(
            "Resend OTP response",
            value={"detail": "OTP resent."},
            response_only=True,
        ),
        OpenApiExample(
            "Resend cooldown response",
            value={"detail": "Please wait 60 seconds before resending."},
            response_only=True,
        ),
    ],
    description="Resend OTP if cooldown (e.g., 60 seconds) has passed.",
)
class ResendOTPView(APIView):
    permission_classes = [permissions.AllowAny]
    throttle_classes = [OTPResendThrottle]

    @method_decorator(ratelimit(key="ip", rate="3/m", block=True))
    def post(self, request):
        ser = ResendOTPSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        email = ser.validated_data["email"].lower().strip()
        user = User.objects.filter(username=email).first()

        if not user or not user.is_active:
            return Response(
                {"detail": "Invalid request."}, status=status.HTTP_400_BAD_REQUEST
            )

        otp_obj = (
            LoginOTP.objects.filter(user=user, verified_at__isnull=True)
            .order_by("-created_at")
            .first()
        )
        if not otp_obj:
            return Response(
                {"detail": "No pending OTP. Please login again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if otp_obj.is_expired:
            return Response(
                {"detail": "OTP expired. Please login again."},
                status=status.HTTP_400_BAD_REQUEST,
            )

        if not can_resend(otp_obj.last_sent_at):
            return Response(
                {
                    "detail": f"Please wait {settings.OTP_RESEND_COOLDOWN_SECONDS} seconds before resending."
                },
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )

        otp = generate_otp_code(6)
        otp_obj.otp_hash = hash_otp(otp, salt=str(user.id))
        otp_obj.expires_at = otp_expires_at()
        otp_obj.last_sent_at = timezone.now()
        otp_obj.attempts = 0
        otp_obj.save(
            update_fields=["otp_hash", "expires_at", "last_sent_at", "attempts"]
        )

        send_login_otp_email.delay(user.email, otp)

        return Response({"detail": "OTP resent."}, status=status.HTTP_200_OK)


@extend_schema(
    tags=["Auth"],
    request=LogoutSerializer,
    responses={
        200: DetailSerializer,
        400: OpenApiResponse(description="Invalid refresh token"),
        401: OpenApiResponse(description="Not authenticated"),
    },
    examples=[
        OpenApiExample(
            "Logout request",
            value={"refresh": "jwt_refresh_token"},
            request_only=True,
        ),
        OpenApiExample(
            "Logout response",
            value={"detail": "Logged out."},
            response_only=True,
        ),
    ],
    description="Logout by blacklisting the refresh token (SimpleJWT blacklist). Requires Authorization header.",
)
class LogoutView(APIView):
    permission_classes = [permissions.IsAuthenticated]

    def post(self, request):
        ser = LogoutSerializer(data=request.data)
        ser.is_valid(raise_exception=True)

        refresh_token = ser.validated_data["refresh"]
        try:
            token = RefreshToken(refresh_token)
            token.blacklist()
        except Exception:
            return Response(
                {"detail": "Invalid refresh token."}, status=status.HTTP_400_BAD_REQUEST
            )

        return Response({"detail": "Logged out."}, status=status.HTTP_200_OK)
