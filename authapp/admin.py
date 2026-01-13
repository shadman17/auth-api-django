from django.contrib import admin
from .models import LoginOTP, EmailVerificationToken

admin.site.register(LoginOTP)
admin.site.register(EmailVerificationToken)
