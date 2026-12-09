"""Application configuration and environment variable loaders for CivicFix AI.

Reads settings from ``backend/.env`` and provides typed accessors for database,
CORS, vision authenticity, OpenAI Content Provenance, Gemini, and Sightengine
configuration. Acts as the single configuration boundary for the backend API.
"""

# --- Section: Imports and Environment Loading ---
import os
from pathlib import Path

from dotenv import load_dotenv

# Load settings from backend/.env, wherever the command is run from.
BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")


# --- Section: Core Environment Helpers ---
def require_env(name: str) -> str:
    """Return an environment variable, or stop with a clear error if it's missing.

    Args:
        name: Name of the required environment variable.

    Returns:
        Non-empty string value of the environment variable.

    Raises:
        RuntimeError: If the environment variable is unset or empty.
    """
    value = os.getenv(name)
    if not value:
        raise RuntimeError(f"Missing required environment variable: {name}")
    return value


# --- Section: Constants ---
# The Vite dev server's address, in both spellings a browser may use.
DEFAULT_CORS_ORIGINS = "http://localhost:5173,http://127.0.0.1:5173"
# Matches localhost, loopback, and RFC-1918 private LAN IPv4 addresses with optional port.
DEFAULT_DEV_CORS_ORIGIN_REGEX = (
    r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|"
    r"172\.(1[6-9]|2\d|3[01])\.\d+\.\d+)(:\d+)?$"
)

# Bounded upload limits for authenticity verification (defaults match 15 MB / 50 MP).
DEFAULT_VISION_MAX_UPLOAD_BYTES = 15 * 1024 * 1024
MAX_ALLOWED_VISION_UPLOAD_BYTES = 50 * 1024 * 1024
DEFAULT_VISION_MAX_PIXELS = 50_000_000


# --- Section: Application & CORS Configuration ---
def app_env() -> str:
    """Return the normalized application environment name.

    Returns:
        Lowercase environment string (e.g., ``'development'`` or ``'production'``).
    """
    return (os.getenv("APP_ENV") or "development").strip().lower()


def cors_origins() -> list[str]:
    """Return websites allowed to call the API from a browser.

    Returns:
        List of normalized origin URLs parsed from ``CORS_ORIGINS``.
    """
    raw = os.getenv("CORS_ORIGINS") or DEFAULT_CORS_ORIGINS
    return [origin.strip().rstrip("/") for origin in raw.split(",") if origin.strip()]


def cors_origin_regex() -> str | None:
    """Return optional regex for dynamic dev/LAN origins.

    Disabled by default when ``APP_ENV`` is ``'production'`` unless explicitly
    overridden by ``CORS_ORIGIN_REGEX`` or ``CORS_ALLOW_LAN``.

    Returns:
        Regex pattern string, or ``None`` if dynamic origin matching is disabled.
    """
    explicit = (os.getenv("CORS_ORIGIN_REGEX") or "").strip()
    if explicit:
        return explicit

    allow_lan_raw = os.getenv("CORS_ALLOW_LAN")
    if allow_lan_raw is not None and allow_lan_raw.strip() != "":
        return DEFAULT_DEV_CORS_ORIGIN_REGEX if _bool_env("CORS_ALLOW_LAN", False) else None

    if app_env() == "production":
        return None
    return DEFAULT_DEV_CORS_ORIGIN_REGEX


# --- Section: Parsing Helpers ---
def _positive_int_env(name: str, default: int, max_value: int) -> int:
    """Parse a positive integer environment variable within an upper bound.

    Args:
        name: Environment variable name.
        default: Fallback value when the variable is unset or empty.
        max_value: Maximum allowed integer value (inclusive).

    Returns:
        Validated positive integer within ``[1, max_value]``.

    Raises:
        RuntimeError: If the value is non-numeric or outside ``[1, max_value]``.
    """
    raw = os.getenv(name)
    if not raw:
        return default
    try:
        value = int(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be an integer.") from exc
    if value <= 0 or value > max_value:
        raise RuntimeError(
            f"Environment variable {name} must be between 1 and {max_value}."
        )
    return value


# --- Section: Vision Authenticity Configuration ---
def vision_max_upload_bytes() -> int:
    """Return maximum raw upload size accepted by the vision authenticity endpoints.

    Returns:
        Maximum upload size in bytes (bounded by ``MAX_ALLOWED_VISION_UPLOAD_BYTES``).
    """
    return _positive_int_env(
        "VISION_MAX_UPLOAD_BYTES",
        DEFAULT_VISION_MAX_UPLOAD_BYTES,
        MAX_ALLOWED_VISION_UPLOAD_BYTES,
    )


def vision_max_pixels() -> int:
    """Return maximum total pixel count (width * height) decoded by vision endpoints.

    Returns:
        Maximum allowed pixel count (up to 200,000,000 pixels).
    """
    return _positive_int_env(
        "VISION_MAX_PIXELS",
        DEFAULT_VISION_MAX_PIXELS,
        200_000_000,
    )


def _bool_env(name: str, default: bool) -> bool:
    """Parse a boolean environment variable from common truthy/falsy strings.

    Args:
        name: Environment variable name.
        default: Fallback value when the variable is unset or blank.

    Returns:
        Parsed boolean value.

    Raises:
        RuntimeError: If the variable contains an unrecognized boolean token.
    """
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return default
    normalized = raw.strip().lower()
    if normalized in {"1", "true", "yes", "on"}:
        return True
    if normalized in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(f"Environment variable {name} must be a boolean.")


def vision_model_type() -> str:
    """Return the configured image authenticity engine type.

    Returns:
        Model identifier string (currently only ``'dda'`` is supported).

    Raises:
        RuntimeError: If ``VISION_MODEL`` is set to an unsupported engine.
    """
    raw = (os.getenv("VISION_MODEL") or "dda").strip().lower()
    if raw != "dda":
        raise RuntimeError(
            f"Unsupported VISION_MODEL={raw!r}. Only 'dda' is supported."
        )
    return raw


def vision_checkpoint_path() -> str | None:
    """Return explicit path to the verified DDA checkpoint file, if configured.

    Returns:
        Filesystem path string, or ``None`` when unset.
    """
    raw = (os.getenv("VISION_DDA_CHECKPOINT_PATH") or "").strip()
    return raw or None


def vision_allow_hf_cache_lookup() -> bool:
    """Return whether local-only Hugging Face cache lookup is enabled.

    Returns:
        ``True`` if local HF cache lookup is permitted when default cache is absent.
    """
    return _bool_env("VISION_ALLOW_HF_CACHE_LOOKUP", True)


def vision_device() -> str:
    """Return requested inference device for vision authenticity models.

    Returns:
        One of ``'auto'``, ``'cuda'``, ``'mps'``, or ``'cpu'``.

    Raises:
        RuntimeError: If ``VISION_DEVICE`` is not one of the allowed devices.
    """
    raw = (os.getenv("VISION_DEVICE") or "auto").strip().lower()
    if raw not in {"auto", "cuda", "mps", "cpu"}:
        raise RuntimeError(
            "Environment variable VISION_DEVICE must be one of: auto, cuda, mps, cpu."
        )
    return raw


def vision_preload_model() -> bool:
    """Return whether FastAPI startup lifespan preloads the authenticity classifier.

    Returns:
        ``True`` to preload the model at startup, ``False`` for lazy loading.
    """
    return _bool_env("VISION_PRELOAD_MODEL", False)


def _threshold_env(name: str) -> float | None:
    """Parse an optional probability threshold in ``(0.5, 1.0]``.

    Args:
        name: Environment variable name.

    Returns:
        Float threshold in ``(0.5, 1.0]``, or ``None`` if unset.

    Raises:
        RuntimeError: If the value is non-numeric or outside ``(0.5, 1.0]``.
    """
    raw = os.getenv(name)
    if raw is None or raw.strip() == "":
        return None
    try:
        value = float(raw)
    except ValueError as exc:
        raise RuntimeError(f"Environment variable {name} must be a float.") from exc
    if not (0.5 < value <= 1.0):
        raise RuntimeError(
            f"Environment variable {name} must be in (0.5, 1.0]."
        )
    return value


DEFAULT_OPERATIONAL_AI_THRESHOLD = 0.70
DEFAULT_OPERATIONAL_REAL_THRESHOLD = 0.70


def vision_thresholds() -> tuple[float | None, float | None]:
    """Return optional calibrated thresholds ``(ai_threshold, real_threshold)``.

    Returns:
        Tuple of ``(ai_threshold, real_threshold)``, or ``(None, None)`` in
        uncalibrated mode.

    Raises:
        RuntimeError: If only one of the two thresholds is configured, preventing
            partial calibration from silently misclassifying images.
    """
    ai_threshold = _threshold_env("VISION_AI_THRESHOLD")
    real_threshold = _threshold_env("VISION_REAL_THRESHOLD")
    if (ai_threshold is None) != (real_threshold is None):
        raise RuntimeError(
            "Both VISION_AI_THRESHOLD and VISION_REAL_THRESHOLD must be set together."
        )
    return ai_threshold, real_threshold


def vision_operational_thresholds() -> tuple[float, float]:
    """Return operational DDA thresholds ``(ai_threshold, real_threshold)``.

    Kept strictly separate from empirical calibration (`vision_thresholds()`).
    Defaults to ``(0.70, 0.70)`` when unset.
    """
    ai_threshold = _threshold_env("VISION_OPERATIONAL_AI_THRESHOLD")
    real_threshold = _threshold_env("VISION_OPERATIONAL_REAL_THRESHOLD")
    return (
        ai_threshold if ai_threshold is not None else DEFAULT_OPERATIONAL_AI_THRESHOLD,
        real_threshold if real_threshold is not None else DEFAULT_OPERATIONAL_REAL_THRESHOLD,
    )


# --- Section: OpenAI Content Provenance Configuration ---
DEFAULT_OPENAI_PROVENANCE_ENDPOINT = "https://api.openai.com/v1/content_provenance_checks"
DEFAULT_OPENAI_PROVENANCE_TIMEOUT_SECONDS = 15.0


def openai_api_key() -> str | None:
    """Return optional OpenAI API key for official Content Provenance checks.

    Returns:
        API key string, or ``None`` if unset.
    """
    raw = (os.getenv("OPENAI_API_KEY") or "").strip()
    return raw or None


def openai_provenance_endpoint() -> str:
    """Return endpoint URL for OpenAI Content Provenance checks.

    Returns:
        Configured endpoint URL or ``DEFAULT_OPENAI_PROVENANCE_ENDPOINT``.
    """
    raw = (os.getenv("OPENAI_PROVENANCE_ENDPOINT") or "").strip()
    return raw or DEFAULT_OPENAI_PROVENANCE_ENDPOINT


def openai_provenance_timeout_seconds() -> float:
    """Return timeout in seconds for external OpenAI Content Provenance requests.

    Returns:
        Positive timeout in seconds, falling back to
        ``DEFAULT_OPENAI_PROVENANCE_TIMEOUT_SECONDS`` on invalid values.
    """
    raw = os.getenv("OPENAI_PROVENANCE_TIMEOUT_SECONDS")
    if not raw:
        return DEFAULT_OPENAI_PROVENANCE_TIMEOUT_SECONDS
    try:
        val = float(raw)
        if val <= 0:
            raise ValueError()
        return val
    except ValueError:
        return DEFAULT_OPENAI_PROVENANCE_TIMEOUT_SECONDS


# --- Section: Google Gemini Analyzer Configuration ---
def gemini_api_key() -> str | None:
    """Return optional Google Gemini API key used by report text triage.

    Returns:
        API key string, or ``None`` if unset.
    """
    raw = (os.getenv("GEMINI_API_KEY") or "").strip()
    return raw or None


def gemini_vision_model() -> str:
    """Return legacy Gemini visual assessment model identifier.

    Returns:
        Model name string, defaulting to ``'gemini-2.5-flash'``.
    """
    return (os.getenv("GEMINI_VISION_MODEL") or "gemini-2.5-flash").strip()


def gemini_vision_timeout_seconds() -> float:
    """Return legacy Gemini visual assessment timeout in seconds.

    Returns:
        Fixed timeout of ``15.0`` seconds.
    """
    return 15.0


# --- Section: Sightengine AI Image Detection Configuration ---
DEFAULT_SIGHTENGINE_ENDPOINT = "https://api.sightengine.com/1.0/check.json"
DEFAULT_SIGHTENGINE_TIMEOUT_SECONDS = 15.0


def sightengine_api_user() -> str | None:
    """Return optional Sightengine API user ID for AI image detection.

    Returns:
        API user ID string, or ``None`` if unset.
    """
    raw = (os.getenv("SIGHTENGINE_API_USER") or "").strip()
    return raw or None


def sightengine_api_secret() -> str | None:
    """Return optional Sightengine API secret for AI image detection.

    Returns:
        API secret string, or ``None`` if unset.
    """
    raw = (os.getenv("SIGHTENGINE_API_SECRET") or "").strip()
    return raw or None


def sightengine_endpoint() -> str:
    """Return endpoint URL for the Sightengine image check API.

    Returns:
        Configured endpoint URL or ``DEFAULT_SIGHTENGINE_ENDPOINT``.
    """
    raw = (os.getenv("SIGHTENGINE_ENDPOINT") or "").strip()
    return raw or DEFAULT_SIGHTENGINE_ENDPOINT


def sightengine_timeout_seconds() -> float:
    """Return timeout in seconds for external Sightengine API requests.

    Returns:
        Positive timeout in seconds, falling back to
        ``DEFAULT_SIGHTENGINE_TIMEOUT_SECONDS`` on invalid values.
    """
    raw = os.getenv("SIGHTENGINE_TIMEOUT_SECONDS")
    if not raw:
        return DEFAULT_SIGHTENGINE_TIMEOUT_SECONDS
    try:
        val = float(raw)
        if val <= 0:
            raise ValueError()
        return val
    except ValueError:
        return DEFAULT_SIGHTENGINE_TIMEOUT_SECONDS


# --- Section: GPS Verification & Geofencing Configuration ---
DEFAULT_GEOFENCE_MAX_RADIUS_KM = 2.0
DEFAULT_GPS_MAX_ACCURACY_METERS = 50.0
DEFAULT_GPS_MAX_AGE_SECONDS = 120
DEFAULT_LOCATION_TOKEN_TTL_SECONDS = 600


def geofence_max_radius_km() -> float:
    """Maximum allowed distance (in km) from verified GPS position to complaint pin."""
    raw = os.getenv("GEOFENCE_MAX_RADIUS_KM")
    if not raw:
        return DEFAULT_GEOFENCE_MAX_RADIUS_KM
    try:
        val = float(raw)
        return val if val > 0 else DEFAULT_GEOFENCE_MAX_RADIUS_KM
    except ValueError:
        return DEFAULT_GEOFENCE_MAX_RADIUS_KM


def gps_max_accuracy_meters() -> float:
    """Maximum acceptable GPS accuracy radius in metres (default 50 m)."""
    raw = os.getenv("GPS_MAX_ACCURACY_METERS")
    if not raw:
        return DEFAULT_GPS_MAX_ACCURACY_METERS
    try:
        val = float(raw)
        return val if val > 0 else DEFAULT_GPS_MAX_ACCURACY_METERS
    except ValueError:
        return DEFAULT_GPS_MAX_ACCURACY_METERS


def gps_max_age_seconds() -> int:
    """Maximum age in seconds of a GPS fix at verification time (default 120 s)."""
    raw = os.getenv("GPS_MAX_AGE_SECONDS")
    if not raw:
        return DEFAULT_GPS_MAX_AGE_SECONDS
    try:
        val = int(raw)
        return val if val > 0 else DEFAULT_GPS_MAX_AGE_SECONDS
    except ValueError:
        return DEFAULT_GPS_MAX_AGE_SECONDS


def location_token_ttl_seconds() -> int:
    """Lifetime in seconds of a signed location verification token (default 600 s)."""
    raw = os.getenv("LOCATION_TOKEN_TTL_SECONDS")
    if not raw:
        return DEFAULT_LOCATION_TOKEN_TTL_SECONDS
    try:
        val = int(raw)
        return val if val > 0 else DEFAULT_LOCATION_TOKEN_TTL_SECONDS
    except ValueError:
        return DEFAULT_LOCATION_TOKEN_TTL_SECONDS


def require_gps_verification() -> bool:
    """Whether complaint creation/coordinate updates require a verified GPS token."""
    return _bool_env("REQUIRE_GPS_VERIFICATION", True)


# ---------------------------------------------------------------------------
# Auth, Email OTP, SMTP, Google OAuth & Admin Provisioning
# ---------------------------------------------------------------------------

def google_client_id() -> str:
    """Google OAuth 2.0 Web Client ID for ID token verification."""
    return (os.getenv("GOOGLE_CLIENT_ID") or "").strip()


def google_client_secret() -> str:
    """Google OAuth 2.0 Web Client Secret for authorization code exchange."""
    return (os.getenv("GOOGLE_CLIENT_SECRET") or "").strip()


def google_redirect_uri() -> str:
    """Google OAuth 2.0 callback URL registered in Google Cloud Console."""
    return (os.getenv("GOOGLE_REDIRECT_URI") or "").strip()


def frontend_base_url() -> str:
    """Primary frontend origin for OAuth post-login redirects."""
    raw = (os.getenv("FRONTEND_URL") or "").strip().rstrip("/")
    if raw:
        return raw
    origins = cors_origins()
    for origin in origins:
        if origin.startswith("http://localhost") or origin.startswith("https://"):
            return origin.rstrip("/")
    return "http://localhost:5173"


def smtp_host() -> str:
    return (os.getenv("SMTP_HOST") or "").strip()


def smtp_port() -> int:
    raw = (os.getenv("SMTP_PORT") or "").strip()
    if not raw:
        return 587
    try:
        return int(raw)
    except ValueError:
        return 587


def smtp_user() -> str:
    return (os.getenv("SMTP_USER") or "").strip()


def smtp_password() -> str:
    return os.getenv("SMTP_PASSWORD") or ""


def smtp_from() -> str:
    return (os.getenv("SMTP_FROM") or os.getenv("SMTP_USER") or "noreply@civicfix.local").strip()


def smtp_use_tls() -> bool:
    return _bool_env("SMTP_USE_TLS", True)


def smtp_use_ssl() -> bool:
    return _bool_env("SMTP_USE_SSL", False)


def resend_api_key() -> str:
    """Resend API key for transactional OTP email delivery."""
    return (os.getenv("RESEND_API_KEY") or "").strip()


def resend_from() -> str:
    """Verified sender address for Resend (falls back to SMTP_FROM)."""
    return (
        os.getenv("RESEND_FROM")
        or os.getenv("EMAIL_FROM")
        or os.getenv("SMTP_FROM")
        or ""
    ).strip()


def _int_env(name: str, default: int, minimum: int = 1) -> int:
    raw = (os.getenv(name) or "").strip()
    if not raw:
        return default
    try:
        val = int(raw)
        return val if val >= minimum else default
    except ValueError:
        return default


def otp_ttl_seconds() -> int:
    """OTP validity window in seconds (default 300 = 5 minutes)."""
    return _int_env("OTP_TTL_SECONDS", 300)


def otp_resend_cooldown_seconds() -> int:
    """Minimum seconds between OTP sends for the same email & purpose (default 45s)."""
    return _int_env("OTP_RESEND_COOLDOWN_SECONDS", 45)


def otp_max_attempts() -> int:
    """Maximum verification attempts per OTP before invalidation (default 5)."""
    return _int_env("OTP_MAX_ATTEMPTS", 5)


def otp_max_requests_per_window() -> int:
    """Maximum OTP generation requests per email in the rate window (default 5)."""
    return _int_env("OTP_MAX_REQUESTS_PER_WINDOW", 5)


def otp_rate_window_seconds() -> int:
    """Rate-limit window in seconds for OTP generation (default 900 = 15 minutes)."""
    return _int_env("OTP_RATE_WINDOW_SECONDS", 900)


def admin_seed_email() -> str:
    return (os.getenv("ADMIN_EMAIL") or "").strip().lower()


def admin_seed_password() -> str:
    return os.getenv("ADMIN_PASSWORD") or ""


def admin_seed_name() -> str:
    return (os.getenv("ADMIN_NAME") or "CivicFix Admin").strip() or "CivicFix Admin"


PILOT_LGD_CODES: tuple[str, ...] = ("248404", "248403", "276386", "248325")


def pilot_mode_enabled() -> bool:
    """When enabled, restrict automated GPS routing to the four pilot LGD municipalities."""
    return _bool_env("PILOT_MODE_ENABLED", False)


def pilot_allowed_lgd_codes() -> set[str]:
    """Return allowed LGD codes for pilot routing (Banur, Rajpura, Chandigarh, Mohali)."""
    raw = (os.getenv("PILOT_ALLOWED_LGD_CODES") or "").strip()
    if raw:
        return {c.strip() for c in raw.split(",") if c.strip()}
    return set(PILOT_LGD_CODES)


def demo_boundaries_enabled() -> bool:
    """Safeguard: synthetic demo boundaries are disabled by default and never active in production."""
    if app_env() == "production":
        return False
    return _bool_env("DEMO_BOUNDARIES_ENABLED", False)


def require_mapped_jurisdiction() -> bool:
    """Require complaint coordinates to fall inside a unique eligible mapped jurisdiction."""
    return _bool_env("REQUIRE_MAPPED_JURISDICTION", True)



