# 🔐 Django Auth API (Email Verification + OTP 2FA)

A **plug-and-play authentication backend** built with **Django REST Framework**.  
Includes **email verification**, **email-based OTP (2FA)**, **JWT authentication**, **rate limiting**, **Swagger docs**, and a fully **Dockerized setup** using **PostgreSQL, Redis, and Celery**.

---

## ✨ Features

- Email & password registration
- Email verification before login
- Login with OTP (2-step verification)
- Resend OTP with cooldown
- JWT authentication (access + refresh)
- Logout with token blacklisting
- Rate limiting on auth APIs
- Async email sending (Celery + Redis)
- Swagger / OpenAPI documentation
- Docker-based setup (no local Python install required)

---

## 🖥️ System Requirements

You only need:

- **Docker Desktop** (includes Docker Compose)
  - Windows / macOS / Linux  
  👉 https://www.docker.com/products/docker-desktop/

---

## 🚀 Quick Start (Recommended)

### 1️⃣ Clone the repository

```bash
git clone https://github.com/shadman17/auth-api-django.git
```

### 2️⃣ Create .env file
Create a file named .env in the project root.

```bash
DEBUG=1
SECRET_KEY=change-this-secret

# PostgreSQL
DB_ENGINE=django.db.backends.postgresql
DB_NAME=authdb
DB_USER=authuser
DB_PASSWORD=authpass
DB_HOST=db
DB_PORT=5432

# Email (SMTP)
EMAIL_BACKEND=django.core.mail.backends.smtp.EmailBackend
EMAIL_HOST=smtp.gmail.com
EMAIL_PORT=587
EMAIL_USE_TLS=1
EMAIL_HOST_USER=your_email@gmail.com
EMAIL_HOST_PASSWORD=your_app_password
DEFAULT_FROM_EMAIL=your_email@gmail.com

# Redis / Celery
REDIS_URL=redis://redis:6379/0
CELERY_BROKER_URL=redis://redis:6379/0
CELERY_RESULT_BACKEND=redis://redis:6379/0

# OTP
OTP_TTL_SECONDS=300
OTP_RESEND_COOLDOWN_SECONDS=60

# JWT
JWT_ACCESS_MINUTES=15
JWT_REFRESH_DAYS=7

```

📌 For Gmail: use an App Password, not your real password.

### 3️⃣ Start the application

```bash
docker compose up --build
```

### 4️⃣ Run database migrations
Open a new terminal and run the commands!
```bash
docker compose exec web python manage.py makemigrations
docker compose exec web python manage.py migrate
docker compose exec web python manage.py createsuperuser
```

### 🌐 Access the Application
Swagger UI	http://localhost:8000/api/docs/

### Authentication Flow
Register -> Email Verification -> Login (password) -> OTP Email -> Resend OTP if necessary -> Verify OTP -> JWT Access Granted

### 🛡️ Security Notes
- OTP required for every login
- Email must be verified before login
- Rate limiting enabled
- Refresh tokens are blacklisted on logout

### 🧹 Background Tasks
- Expired OTP cleanup
- Unused email token cleanup
- Runs automatically via Celery Beat

