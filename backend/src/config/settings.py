import os
import sys
from pathlib import Path

import dj_database_url
from django.core.exceptions import ImproperlyConfigured
from dotenv import load_dotenv

from config import sentry

load_dotenv()

BASE_DIR = Path(__file__).resolve().parent.parent

SECRET_KEY = os.environ.get("SECRET_KEY", "")
if not SECRET_KEY:
    raise ImproperlyConfigured(
        "SECRET_KEY environment variable is not set. "
        "Generate one and add it to the environment (.env locally)."
    )

DEBUG = os.environ.get("DEBUG", "False") == "True"

# D43 observability: error reports go to Sentry only when SENTRY_DSN is set
# (config/sentry.py). Init stays at the top so startup and import errors are
# captured too.
sentry.init()


def _env_list(name: str, default: str) -> list[str]:
    """Split a comma-separated env var, stripping whitespace around entries.

    'a.com, b.com' must not yield ' b.com' — an entry that never matches and
    fails silently as a 400 Bad Host / blocked CORS origin.
    """
    return [
        item.strip()
        for item in os.environ.get(name, default).split(",")
        if item.strip()
    ]


ALLOWED_HOSTS = _env_list("ALLOWED_HOSTS", "localhost,127.0.0.1")

DATABASES = {
    "default": dj_database_url.config(
        env="DATABASE_URL", default="sqlite:///tmp/build.db"
    )
}

# Raw database URL for the vector-store engine (needs the full connection
# string verbatim, unlike Django's parsed DATABASES above).
DATABASE_URL = os.environ.get("DATABASE_URL", "")

# Which vector-store adapter this process binds: "production" (pgvector via
# LangChain) or "dummy" (in-memory, for tests). core.vector_store reads this
# once when its provider container is first built; tests select adapters with
# override_settings — never environment mutation.
VECTOR_ADAPTER = os.environ.get("VECTOR_ADAPTER", "production")

# Sign-in (users.tokens): this backend issues its own tokens. Access tokens
# are short-lived JWTs; refresh tokens rotate on every use.
AUTH_SIGNING_KEY = os.environ.get(
    "AUTH_SIGNING_KEY", ""
)  # default: derived from SECRET_KEY
AUTH_ACCESS_TOKEN_SECONDS = int(os.environ.get("AUTH_ACCESS_TOKEN_SECONDS", "900"))
AUTH_REFRESH_TOKEN_DAYS = int(os.environ.get("AUTH_REFRESH_TOKEN_DAYS", "60"))
AUTH_REFRESH_REUSE_GRACE_SECONDS = int(
    os.environ.get("AUTH_REFRESH_REUSE_GRACE_SECONDS", "30")
)
# Provider keys. Read through settings (not os.environ) so tests can
# override_settings them; core.llm skips a provider whose key is empty.
GROQ_API_KEY = os.environ.get("GROQ_API_KEY", "")
GOOGLE_API_KEY = os.environ.get("GOOGLE_API_KEY", "")
# Groq deprecates models periodically — never hardcode the id at call sites.
GROQ_MODEL = os.environ.get("GROQ_MODEL", "openai/gpt-oss-120b")
# Gemini fallbacks. Google retires model ids too (2.5-flash-lite was closed to
# new keys by Dec 2026), so the chain ends on a self-updating "-latest" alias.
GEMINI_MODEL = os.environ.get("GEMINI_MODEL", "gemini-2.5-flash")
GEMINI_FAST_MODEL = os.environ.get("GEMINI_FAST_MODEL", "gemini-flash-lite-latest")
# Keep ETL below the free-tier 100 requests/min so chat questions retain headroom.
EMBED_CHUNKS_PER_MINUTE = int(os.environ.get("EMBED_CHUNKS_PER_MINUTE", "60"))
# Leave part of the assumed 1,000/day free-tier limit for chat question embeddings.
EMBED_DAILY_CHUNK_BUDGET = int(os.environ.get("EMBED_DAILY_CHUNK_BUDGET", "800"))
# Bound the embed stage so the hourly scheduler job finishes within its hour.
EMBED_PASS_SECONDS = int(os.environ.get("EMBED_PASS_SECONDS", "1200"))
# How long one sync run may keep starting to read scanned documents.
OCR_PASS_SECONDS = int(os.environ.get("OCR_PASS_SECONDS", "600"))
# Provider fallback chains (core.llm.build_llm): each call tries these
# "provider:model" entries in order. A rejected key, rate limit, outage or
# timeout moves the call to the next entry and cools the failed one down.
# Groq's free plan gives each model its own 100 requests a day (Dec 2026), so its
# other models are real fallbacks.
LLM_CHAIN = os.environ.get(
    "LLM_CHAIN",
    f"groq:{GROQ_MODEL},gemini:{GEMINI_MODEL},groq:qwen/qwen3.8-27b,"
    f"gemini:{GEMINI_FAST_MODEL},groq:openai/gpt-oss-20b",
)
# Small jobs before an answer: sorting the question and rewriting a follow-up. Not
# with GROQ_MODEL, whose requests are for answers. One model is enough: the regex
# planner takes over from it, and Qwen's JSON was broken 2 times in 14 (Dec 2026).
LLM_ROUTER_CHAIN = os.environ.get("LLM_ROUTER_CHAIN", "groq:openai/gpt-oss-20b")
# Summaries, made in the hourly run. They can wait, so they never use up the free
# requests of a model that answers: a third of Groq's went to them (Dec 2026).
LLM_BACKGROUND_CHAIN = os.environ.get(
    "LLM_BACKGROUND_CHAIN", f"gemini:{GEMINI_FAST_MODEL}"
)
LLM_TIMEOUT_SECONDS = float(os.environ.get("LLM_TIMEOUT_SECONDS", "30"))
LLM_COOLDOWN_SECONDS = int(os.environ.get("LLM_COOLDOWN_SECONDS", "60"))
LLM_AUTH_COOLDOWN_SECONDS = int(os.environ.get("LLM_AUTH_COOLDOWN_SECONDS", "600"))
# Answer-generation knobs (D35): cost-relevant, ops-tunable. The router and
# summarizer keep their own module constants — those are classification and
# summary-shaping details, not deployment policy.
ANSWER_TEMPERATURE = float(os.environ.get("ANSWER_TEMPERATURE", "0.2"))
ANSWER_MAX_TOKENS = int(os.environ.get("ANSWER_MAX_TOKENS", "2048"))
# D21/D22 router mode: "llm" classifies questions via one structured-output
# Groq call (falling back to the regex planner on any failure); "regex" never
# calls the LLM. The test runner pins regex so CI makes zero external calls.
ROUTER_MODE = os.environ.get("ROUTER_MODE", "llm")
if "test" in sys.argv:
    ROUTER_MODE = "regex"

REST_FRAMEWORK = {
    "DEFAULT_AUTHENTICATION_CLASSES": [
        "users.authentication.AccessTokenAuthentication",
    ],
    "DEFAULT_PERMISSION_CLASSES": [
        "rest_framework.permissions.IsAuthenticated",
    ],
    "DEFAULT_THROTTLE_CLASSES": [
        "rest_framework.throttling.AnonRateThrottle",
        "rest_framework.throttling.UserRateThrottle",
    ],
    "DEFAULT_THROTTLE_RATES": {
        "anon": os.environ.get("THROTTLE_ANON", "60/min"),
        "user": os.environ.get("THROTTLE_USER", "120/min"),
        # Sign-in endpoints, per client IP. Code sends are also capped per
        # address in the database (users.codes.MAX_SENDS_PER_HOUR).
        "auth": os.environ.get("THROTTLE_AUTH", "20/min"),
        "auth_guest": os.environ.get("THROTTLE_AUTH_GUEST", "30/hour"),
        # The chat endpoint's per-tier LLM limits are DB-backed counters
        # (D36, chat.services.rate_limits) — LocMem throttles are per-process
        # and reset on dyno restart, so they must not gate paid LLM calls.
    },
    "EXCEPTION_HANDLER": "config.exceptions.readable_exception_handler",
    # Per-IP throttles must key on the address Heroku's router appended last
    # to X-Forwarded-For; with None, DRF keys on the whole header, which
    # clients can vary at will to dodge every per-IP limit.
    "NUM_PROXIES": int(os.environ["NUM_PROXIES"])
    if os.environ.get("NUM_PROXIES")
    else (1 if os.environ.get("DYNO") else None),
}

# Answers per fixed UTC window (D36; chat.services.rate_limits). Guests are
# also capped per client network, since anyone can start a new guest; keep
# that cap generous, because whole offices and mobile carriers share one
# address, and accounts are never network-capped.
ANSWER_LIMITS = {
    "guest": {
        "per_day": int(os.environ.get("GUEST_DAILY_ANSWERS", "10")),
        "per_minute": 6,
    },
    "account": {
        "per_day": int(os.environ.get("ACCOUNT_DAILY_ANSWERS", "50")),
        "per_minute": 10,
    },
    "guest_ip": {"per_day": int(os.environ.get("GUEST_NETWORK_DAILY_ANSWERS", "100"))},
}

# The throttle cache (LocMem) outlives per-test database resets, and the
# D36 DB counters would likewise make suites that send many messages per
# minute order-dependent. Effectively disable both under test — the
# rate-limit tests override ANSWER_LIMITS explicitly.
if "test" in sys.argv:
    REST_FRAMEWORK["DEFAULT_THROTTLE_RATES"] = {
        "anon": "10000/min",
        "user": "10000/min",
        "auth": "10000/min",
        "auth_guest": "10000/min",
    }
    ANSWER_LIMITS = {}

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "adrf",
    "rest_framework",
    "corsheaders",
    "users",
    "documents",
    "chat",
    "alerts",
]

MIDDLEWARE = [
    "corsheaders.middleware.CorsMiddleware",
    # Lists and texts shrink to a third or less. A streamed answer still arrives
    # word by word: each piece is sent on as soon as it is compressed.
    "django.middleware.gzip.GZipMiddleware",
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
]

ROOT_URLCONF = "config.urls"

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
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

AUTH_PASSWORD_VALIDATORS = [
    {
        "NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"
    },
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator"},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]

LANGUAGE_CODE = "en-us"
TIME_ZONE = "UTC"
USE_I18N = True
USE_TZ = True

STATIC_URL = "static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
# Django ≥5.1 removed support for the legacy STATICFILES_STORAGE setting —
# on Django 6 it is silently ignored, which left WhiteNoise's compressed
# manifest storage unused in production. STORAGES is the supported form.
STORAGES = {
    "default": {
        "BACKEND": "django.core.files.storage.FileSystemStorage",
    },
    "staticfiles": {
        "BACKEND": "whitenoise.storage.CompressedManifestStaticFilesStorage",
    },
}

CORS_ALLOWED_ORIGINS = _env_list(
    "CORS_ALLOWED_ORIGINS", "http://localhost:3000,http://127.0.0.1:3000"
)

CORS_ALLOW_CREDENTIALS = True

# Sync endpoint secret for protected manual ETL triggers.
SYNC_SECRET = os.environ.get("SYNC_SECRET", "")

# Transport security. The app runs behind a TLS-terminating proxy (Heroku), so
# trust its forwarded-proto header and force HTTPS for everything — the Bearer
# API is header-authenticated, but /admin/ uses session cookies. Skipped under
# the test runner (CI runs DEBUG=False), where the test client speaks http.
if not DEBUG and "test" not in sys.argv:
    SECURE_PROXY_SSL_HEADER = ("HTTP_X_FORWARDED_PROTO", "https")
    SECURE_SSL_REDIRECT = True
    SESSION_COOKIE_SECURE = True
    CSRF_COOKIE_SECURE = True
    SECURE_HSTS_SECONDS = int(os.environ.get("SECURE_HSTS_SECONDS", "3600"))
    SECURE_HSTS_INCLUDE_SUBDOMAINS = False
    SECURE_CONTENT_TYPE_NOSNIFF = True

CSRF_TRUSTED_ORIGINS = _env_list("CSRF_TRUSTED_ORIGINS", "")

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Email (alerts #78): Resend SMTP. Credentials come only from the environment
# (Heroku config vars in production). Backend selection: console in dev and
# tests, real SMTP in production — overridable via EMAIL_BACKEND either way,
# so CI can never open a connection.
if "test" in sys.argv:
    EMAIL_BACKEND = "django.core.mail.backends.console.EmailBackend"
else:
    EMAIL_BACKEND = os.environ.get(
        "EMAIL_BACKEND",
        (
            "django.core.mail.backends.console.EmailBackend"
            if DEBUG
            else "django.core.mail.backends.smtp.EmailBackend"
        ),
    )
EMAIL_HOST = os.environ.get("EMAIL_HOST", "smtp.resend.com")
EMAIL_PORT = int(os.environ.get("EMAIL_PORT", "465"))
EMAIL_HOST_USER = os.environ.get("EMAIL_HOST_USER", "resend")
# Heroku stores the Resend key as EMAIL_HOST_PASSWORD (Django's own name).
# Until Dec 2026 only the aliases were read, so SMTP never logged in and every
# alert email failed with "530 authentication required".
EMAIL_HOST_PASSWORD = (
    os.environ.get("EMAIL_HOST_PASSWORD")
    or os.environ.get("EMAIL_PASSWORD")
    or os.environ.get("RESEND_API_KEY", "")
)
EMAIL_USE_SSL = os.environ.get("EMAIL_USE_SSL", "True") == "True"
DEFAULT_FROM_EMAIL = os.environ.get(
    "DEFAULT_FROM_EMAIL", "Birr AI <noreply@birrai.tech>"
)

# Absolute site origin used to build links inside alert emails (#78/#79).
SITE_URL = os.environ.get("SITE_URL", "https://birrai.tech").rstrip("/")
# Unsubscribe endpoints are served by Django, not the separately hosted SPA.
BACKEND_URL = os.environ.get(
    "BACKEND_URL",
    (
        "http://localhost:8000"
        if DEBUG
        else "https://birr-ai-api-eu-98896651617d.herokuapp.com"
    ),
).rstrip("/")

# Configure logging to stdout for 12-factor compatibility
LOG_LEVEL = "DEBUG" if DEBUG else "INFO"

LOGGING = {
    "version": 1,
    "disable_existing_loggers": False,
    "formatters": {
        "default": {
            "format": "%(asctime)s %(levelname)s %(name)s: %(message)s",
        }
    },
    "handlers": {
        "console": {
            "class": "logging.StreamHandler",
            "stream": sys.stdout,
            "formatter": "default",
        }
    },
    "root": {"handlers": ["console"], "level": LOG_LEVEL},
    "loggers": {
        "django": {"handlers": ["console"], "level": LOG_LEVEL, "propagate": False},
    },
}

# Production configuration validation
if not DEBUG and "collectstatic" not in sys.argv:
    from django.core.exceptions import ImproperlyConfigured

    required_vars = [
        "GROQ_API_KEY",
        "GOOGLE_API_KEY",
        "DATABASE_URL",
        # Embeddings model is resolved lazily in core.embeddings.get_embeddings;
        # validate it here so a missing value fails at startup rather than as a
        # mid-request 503 during chat or ETL.
        "EMBEDDINGS_MODEL",
    ]
    missing = [var for var in required_vars if not os.environ.get(var)]
    if EMAIL_BACKEND.endswith("smtp.EmailBackend") and not EMAIL_HOST_PASSWORD:
        # Without it Django skips SMTP login and every email is refused.
        missing.append("EMAIL_HOST_PASSWORD")
    if missing:
        raise ImproperlyConfigured(
            f"Missing required production configuration: {', '.join(missing)}"
        )
