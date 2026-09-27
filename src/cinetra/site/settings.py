import os
import secrets
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parents[3]
DATA_DIR = Path(os.getenv("CINETRA_DATA_DIR", BASE_DIR / "data")).resolve()
DATA_DIR.mkdir(parents=True, exist_ok=True, mode=0o700)
secret_file = DATA_DIR / "django-secret"
if not os.getenv("DJANGO_SECRET_KEY") and not secret_file.exists():
    try:
        fd = os.open(secret_file, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
        with os.fdopen(fd, "w") as f:
            f.write(secrets.token_urlsafe(64))
    except FileExistsError:
        pass
SECRET_KEY = os.getenv("DJANGO_SECRET_KEY") or secret_file.read_text()
DEBUG = os.getenv("CINETRA_DEBUG", "0") == "1"
# Trust this studio's endpoint, never every other customer's Lightning subdomain.
cloudspace_host = os.getenv("LIGHTNING_CLOUDSPACE_HOST", "")
PUBLIC_HOST = (
    f"{os.getenv('PORT', '8080')}-{cloudspace_host}" if cloudspace_host else ""
)
default_hosts = ["localhost", "127.0.0.1"] + ([PUBLIC_HOST] if PUBLIC_HOST else [])
ALLOWED_HOSTS = os.getenv("CINETRA_ALLOWED_HOSTS", ",".join(default_hosts)).split(",")
CSRF_TRUSTED_ORIGINS = [
    origin
    for origin in os.getenv(
        "CINETRA_TRUSTED_ORIGINS", f"https://{PUBLIC_HOST}" if PUBLIC_HOST else ""
    ).split(",")
    if origin
]
ROOT_URLCONF = "cinetra.site.urls"
WSGI_APPLICATION = "cinetra.site.wsgi.application"
INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "cinetra.site.apps.SiteConfig",
]
MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]
TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
            ]
        },
    }
]
DATABASES = {
    "default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": DATA_DIR / "cinetra.sqlite3",
        "OPTIONS": {"timeout": 30},
    }
}
AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {
        "NAME": "django.contrib.auth.password_validation.MinimumLengthValidator",
        "OPTIONS": {"min_length": 10},
    },
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
STATIC_URL = "/static/"
STATIC_ROOT = DATA_DIR / "static"
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage"
    },
}
LOGIN_URL = "/signin/"
LOGIN_REDIRECT_URL = "/studio/"
LOGOUT_REDIRECT_URL = "/"
DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"
USE_TZ = True
TIME_ZONE = "UTC"
SESSION_COOKIE_HTTPONLY = True
SESSION_COOKIE_SAMESITE = "Lax"
SESSION_COOKIE_AGE = 60 * 60 * 24 * 7
# Set CINETRA_HTTPS=1 when serving behind the Lightning HTTPS port proxy.
SESSION_COOKIE_SECURE = os.getenv("CINETRA_HTTPS", "0") == "1"
CSRF_COOKIE_SECURE = SESSION_COOKIE_SECURE
SECURE_CONTENT_TYPE_NOSNIFF = True
SECURE_REFERRER_POLICY = "same-origin"
X_FRAME_OPTIONS = "DENY"
DATA_UPLOAD_MAX_MEMORY_SIZE = 128 * 1024
WEB_DAILY_LIMIT = int(os.getenv("CINETRA_DAILY_LIMIT", "20"))
WEB_PLANNING_DAILY_LIMIT = int(os.getenv("CINETRA_PLANNING_DAILY_LIMIT", "20"))
WEB_PLANNING_REQUEST_LIMIT = int(os.getenv("CINETRA_PLANNING_REQUEST_LIMIT", "80"))
WEB_TUTOR_DAILY_LIMIT = int(os.getenv("CINETRA_TUTOR_DAILY_LIMIT", "30"))
