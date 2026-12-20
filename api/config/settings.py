import os
from datetime import time

from django.core.exceptions import ImproperlyConfigured

# DEMO=1: demo values fill in missing secrets, and load_demo adds sample data.
DEMO = os.environ.get("DEMO") == "1"


def _secret(name, demo_value):
    """Never a silent default: the demo values are in a public repo."""
    value = os.environ.get(name, "")
    if value:
        return value

    if not DEMO:
        raise ImproperlyConfigured(
            f"{name} is not set. Put it in .env, or run the demo: DEMO=1 docker compose up"
        )

    return demo_value


SECRET_KEY = _secret("DJANGO_SECRET_KEY", "demo-only-secret-key")
DEBUG = os.environ.get("DJANGO_DEBUG") == "1"

# "api" is the name Next.js uses when it forwards /api.
ALLOWED_HOSTS = ["localhost", "127.0.0.1", "api"]

# Addresses the manager may log in from. Next.js forwards the request under
# another host name, so Django cannot guess them.
CSRF_TRUSTED_ORIGINS = os.environ.get(
    "WEB_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
).split(",")

INSTALLED_APPS = [
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "rest_framework",
    "tips",
    "team",
    "payouts",
    "accounts",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": "pourboire",
        "USER": "pourboire",
        "PASSWORD": _secret("DB_PASSWORD", "pourboire"),
        "HOST": os.environ.get("DB_HOST", "localhost"),
        "PORT": os.environ.get("DB_PORT", "5433"),
    }
}

PSP_URL = os.environ.get("PSP_URL", "http://127.0.0.1:8001")
PSP_WEBHOOK_SECRET = _secret("PSP_WEBHOOK_SECRET", "demo-only-webhook-secret")

# Encrypts IBANs. Lost or changed, they can no longer be read.
ENCRYPTION_KEY = _secret("ENCRYPTION_KEY", "demo-only-encryption-key")

# The manager account's, on first start only.
MANAGER_PASSWORD = _secret("MANAGER_PASSWORD", "pourboire")

# Locked by default. config/tests.py lists the public routes.
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework.authentication.SessionAuthentication"],
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PARSER_CLASSES": ["rest_framework.parsers.JSONParser"],
}

# Tips are shared per shift: 05:00 to this time, then until 05:00. Must be before
# midnight. Empty: no shifts, the whole day is shared at once.
_evening_start = os.environ.get("EVENING_START", "17:00")
EVENING_START = time.fromisoformat(_evening_start) if _evening_start else None

TIME_ZONE = "Europe/Paris"
USE_TZ = True
