"""
Django settings for Tourism IS.
Owner: Amina A. (Architecture & Security)

Every secret comes from environment variables (.env). There are NO default passwords:
if a secret is missing or still says "change-me", the server refuses to start.
"""
import os
from datetime import timedelta
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent


def _load_env_file(path: Path) -> None:
    """Tiny .env reader so local runs work without extra packages (Docker passes env itself)."""
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(BASE_DIR.parent / ".env")
_load_env_file(BASE_DIR / ".env")


def env(name: str, default: str | None = None, secret: bool = False) -> str:
    value = os.environ.get(name, default)
    if value is None or (secret and (value == "" or value.startswith("change-me"))):
        raise RuntimeError(
            f"Environment variable {name} is missing or still a placeholder. "
            "Copy .env.example to .env (run scripts/init_env.sh) and set real values."
        )
    return value


def env_bool(name: str, default: bool = False) -> bool:
    return os.environ.get(name, str(default)).lower() in ("1", "true", "yes", "on")


SECRET_KEY = env("DJANGO_SECRET_KEY", secret=True)
DEBUG = env_bool("DJANGO_DEBUG", False)
ALLOWED_HOSTS = [h.strip() for h in env("DJANGO_ALLOWED_HOSTS", "localhost,127.0.0.1,backend").split(",") if h.strip()]
RENDER_HOST = os.environ.get("RENDER_EXTERNAL_HOSTNAME", "")      # set automatically by Render, e.g. tourism-is.onrender.com
if RENDER_HOST:
    ALLOWED_HOSTS.append(RENDER_HOST)

INSTALLED_APPS = [
    "django.contrib.auth",          # needed for password hashing/validators; the default admin UI is NOT installed
    "django.contrib.contenttypes",
    "django.contrib.staticfiles",
    "rest_framework",
    "corsheaders",
    "drf_spectacular",
    "drf_spectacular_sidecar",      # Swagger UI served from our own files (works offline)
    "core",
    "accounts",
    "catalog",
    "bookings",
    "flexbook",                     # FlexBook add-on: cancel/undo, seat handover, tamper-evident audit
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",   # serves the Angular build in offline mode (Phase 5)
    "corsheaders.middleware.CorsMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",     # API uses JWT in a header, so cookies are not trusted anyway
]

ROOT_URLCONF = "config.urls"
WSGI_APPLICATION = "config.wsgi.application"
# No project templates (API only). The engine is configured only because drf-spectacular renders the
# Swagger UI page (/api/docs/) from its own packaged template.
TEMPLATES = [{"BACKEND": "django.template.backends.django.DjangoTemplates", "DIRS": [BASE_DIR / "templates"], "APP_DIRS": True,
              "OPTIONS": {"context_processors": []}}]

AUTH_USER_MODEL = "accounts.User"

# ---- database: PostgreSQL by default, SQLite for the offline demo ----------
DB_ENGINE = env("DB_ENGINE", "postgres").lower()
DATABASE_URL = os.environ.get("DATABASE_URL", "")    # hosting (Neon / Render): postgresql://user:pass@host/db?sslmode=require
if DATABASE_URL:
    from urllib.parse import parse_qsl, unquote, urlsplit
    _u = urlsplit(DATABASE_URL)
    if _u.scheme not in ("postgres", "postgresql"):
        raise RuntimeError("DATABASE_URL must start with postgresql://")
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": unquote(_u.path.lstrip("/")),
        "USER": unquote(_u.username or ""),
        "PASSWORD": unquote(_u.password or ""),
        "HOST": _u.hostname or "",
        "PORT": str(_u.port or 5432),
        "OPTIONS": {k: v for k, v in parse_qsl(_u.query) if k in ("sslmode", "options")} or {"sslmode": "require"},
        "CONN_MAX_AGE": 60,
        "CONN_HEALTH_CHECKS": True,
    }}
elif DB_ENGINE == "sqlite":
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.sqlite3",
        "NAME": env("SQLITE_PATH", str(BASE_DIR / "demo.sqlite3")),
    }}
else:
    DATABASES = {"default": {
        "ENGINE": "django.db.backends.postgresql",
        "NAME": env("POSTGRES_DB", "tourism"),
        "USER": env("POSTGRES_USER", "tourism"),
        "PASSWORD": env("POSTGRES_PASSWORD", secret=True),
        "HOST": env("POSTGRES_HOST", "db"),
        "PORT": env("POSTGRES_PORT", "5432"),
    }}
DEFAULT_AUTO_FIELD = "django.db.models.AutoField"   # integer keys everywhere

# ---- passwords (functionality 1): min 8, not common, not numeric-only -------
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 8}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
LOGIN_MAX_FAILURES = 5          # lockout after 5 wrong passwords ...
LOGIN_LOCK_MINUTES = 15         # ... for 15 minutes
# ---- REST framework ---------------------------------------------------------
REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": ["rest_framework_simplejwt.authentication.JWTAuthentication"],
    # Secure by default: an endpoint is closed unless it explicitly says AllowAny / a role.
    "DEFAULT_PERMISSION_CLASSES": ["rest_framework.permissions.IsAuthenticated"],
    "DEFAULT_RENDERER_CLASSES": ["rest_framework.renderers.JSONRenderer"],
    "DEFAULT_PAGINATION_CLASS": "rest_framework.pagination.PageNumberPagination",
    "PAGE_SIZE": 12,
    "EXCEPTION_HANDLER": "core.exceptions.api_exception_handler",
    "DEFAULT_SCHEMA_CLASS": "drf_spectacular.openapi.AutoSchema",
    "DEFAULT_THROTTLE_CLASSES": ["rest_framework.throttling.AnonRateThrottle"],
    "DEFAULT_THROTTLE_RATES": {
        "anon": env("DRF_ANON_THROTTLE_RATE", "30/min"),
        "auth_login": env("MFA_LOGIN_THROTTLE_RATE", "10/min"),
        "auth_verify": env("MFA_VERIFY_THROTTLE_RATE", "20/min"),
        "auth_resend": env("MFA_RESEND_THROTTLE_RATE", "10/min"),
    },
}
SIMPLE_JWT = {
    "ACCESS_TOKEN_LIFETIME": timedelta(minutes=30),
    "REFRESH_TOKEN_LIFETIME": timedelta(days=1),
    "AUTH_HEADER_TYPES": ("Bearer",),
    "UPDATE_LAST_LOGIN": False,     # our User has no last_login column
}
SPECTACULAR_SETTINGS = {
    "TITLE": "Tourism IS API",
    "DESCRIPTION": "Tour packages, guides, slots and bookings. Errors: {code, message_key, message, field_errors}.",
    "VERSION": "0.1.0",
    "SERVE_INCLUDE_SCHEMA": False,
    "SWAGGER_UI_DIST": "SIDECAR",
    "SWAGGER_UI_FAVICON_HREF": "SIDECAR",
    "REDOC_DIST": "SIDECAR",
}

# ---- CORS / CSRF ------------------------------------------------------------
CORS_ALLOWED_ORIGINS = [o.strip() for o in env("CORS_ALLOWED_ORIGINS", "http://localhost:4200").split(",") if o.strip()]
if RENDER_HOST:
    CORS_ALLOWED_ORIGINS.append(f"https://{RENDER_HOST}")
CSRF_TRUSTED_ORIGINS = CORS_ALLOWED_ORIGINS

# ---- behind the hosting's HTTPS proxy ---------------------------------------
if not DEBUG:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SESSION_COOKIE_SECURE = CSRF_COOKIE_SECURE = True
    SECURE_CONTENT_TYPE_NOSNIFF = True
    SECURE_REFERRER_POLICY = "same-origin"

# ---- i18n / time ------------------------------------------------------------
LANGUAGE_CODE = "en"
SUPPORTED_LANGUAGES = ("en", "ru", "kk")
TIME_ZONE = "Asia/Almaty"
USE_TZ = True

# ---- static files (Angular build is copied here in offline mode) -----------
STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Production: the Angular build (index.html + js/css) is served by Django itself, so the whole site is one URL.
FRONTEND_DIST = os.environ.get("FRONTEND_DIST", "")
if FRONTEND_DIST:
    WHITENOISE_ROOT = FRONTEND_DIST          # /main-XXXX.js, /i18n/ru.json ... straight from the build folder
MEDIA_STORAGE = env("MEDIA_STORAGE", "disk").lower()      # "db" on hosting whose disk is wiped on restart
STORAGES = {
    "default": {"BACKEND": "core.storage.DatabaseStorage" if MEDIA_STORAGE == "db"
                else "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "whitenoise.storage.CompressedStaticFilesStorage"},
}

# ---- uploaded files (tour photos) ------------------------------------------
# Never served as /media/ - photos go out through GET /api/photos/<id>, so the dev proxy and Docker need nothing extra.
MEDIA_ROOT = env("MEDIA_ROOT", str(BASE_DIR / "media"))
TOUR_PHOTO_MAX_BYTES = 5 * 1024 * 1024     # 5 MB per photo
TOUR_PHOTO_MAX_PER_TOUR = 10

# ---- business rules (kept here so they are easy to explain) -----------------
PENDING_BOOKING_HOURS = 48      # rule 7: unpaid Pending bookings expire after 48 h
CANCEL_MIN_DAYS_BEFORE = 3      # tourist may cancel up to 3 days before start
CANCEL_UNDO_MINUTES = 10        # FlexBook: "I changed my mind" window after cancelling
HANDOVER_OFFER_HOURS = 24       # FlexBook: how long a seat-handover offer stays open

# Email delivery for MFA. Local development can use console output; production uses SMTP env vars.
EMAIL_BACKEND = env("EMAIL_BACKEND", "django.core.mail.backends.console.EmailBackend")
EMAIL_HOST = env("EMAIL_HOST", "")
EMAIL_PORT = int(env("EMAIL_PORT", "587") or "587")
EMAIL_USE_TLS = env_bool("EMAIL_USE_TLS", True)
EMAIL_USE_SSL = env_bool("EMAIL_USE_SSL", False)
EMAIL_HOST_USER = env("EMAIL_HOST_USER", "")
EMAIL_HOST_PASSWORD = env("EMAIL_HOST_PASSWORD", "")
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", f"Tourism Project <{EMAIL_HOST_USER}>" if EMAIL_HOST_USER else "Tourism Project <noreply@localhost>")

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "handlers": {"console": {"class": "logging.StreamHandler"}},
    "root": {"handlers": ["console"], "level": "INFO"},
}
