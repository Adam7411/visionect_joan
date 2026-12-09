from datetime import timedelta

DOMAIN = "visionect_joan"

# Credentials / API keys
CONF_API_KEY = "api_key"
CONF_API_SECRET = "api_secret"

# Opcje (Options Flow / UI configuration)
CONF_VIEWS = "views"
CONF_VIEW_NAME = "view_name"
CONF_VIEW_URL = "view_url"
CONF_MAIN_MENU_URL = "main_menu_url"
# Optional HTTP GET probe before session restart (e.g. AppDaemon dashboard) after host reboot.
CONF_RECOVERY_PROBE_URL = "recovery_probe_url"
CONF_OLLAMA_ENABLED = "ollama_enabled"
CONF_OLLAMA_URL = "ollama_url"
CONF_OLLAMA_API_KEY = "ollama_api_key"
CONF_OLLAMA_MODEL = "ollama_model"
CONF_OLLAMA_INTERVAL_MIN = "ollama_interval_min"
CONF_CLEANUP_MAX_AGE = "cleanup_max_age_hours"
CONF_CLEANUP_INTERVAL = "cleanup_interval_hours"
CONF_TABLET_LANGUAGE = "tablet_language"
# Secret query param for /api/visionect_joan/recovery (Joan / VSS Default URL fallback page).
CONF_RECOVERY_PAGE_TOKEN = "recovery_page_token"
# When true on recovery_page options save, also PUT Default URL into VSS /api/config
CONF_APPLY_DEFAULT_URL_TO_VSS = "apply_default_url_to_vss"
# When true on recovery_page options save, also PUT Default URL into VSS /api/config
CONF_APPLY_DEFAULT_URL_TO_VSS = "apply_default_url_to_vss"

TABLET_CONTENT_LANGS = frozenset({"pl", "en", "de", "fr", "es", "nl", "cs"})


def resolve_tablet_content_lang(option: str | None, hass_lang: str | None) -> str:
    """Map ``tablet_language`` to a code used for Joan HTML copy (``html_i18n``)."""
    o = str(option or "auto").lower().split("-", 1)[0]
    if o != "auto" and o in TABLET_CONTENT_LANGS:
        return o
    if o != "auto":
        return "en"
    hl = (hass_lang or "en").lower()
    for prefix in ("pl", "de", "fr", "es", "nl", "cs"):
        if hl.startswith(prefix):
            return prefix
    return "en"


# Battery guards (General Settings): low threshold %, toggles for tablet screen / HA notifications
CONF_BATTERY_LOW_THRESHOLD_PCT = "battery_low_threshold_pct"
CONF_BATTERY_TABLET_ALERT_ENABLED = "battery_tablet_alert_enabled"
CONF_BATTERY_HA_LOW_NOTIFICATION_ENABLED = "battery_ha_low_notification_enabled"
CONF_BATTERY_HA_FULL_NOTIFICATION_ENABLED = "battery_ha_full_notification_enabled"
CONF_BATTERY_GUARD_INTERVAL_SEC = "battery_guard_interval_sec"

# HA persistent notifications when VSS Status.ErrorCode is non-zero
CONF_ERROR_CODE_HA_NOTIFICATION_ENABLED = "error_code_ha_notification_enabled"

# HA notification when tablet stays offline longer than threshold
CONF_OFFLINE_HA_NOTIFICATION_ENABLED = "offline_ha_notification_enabled"
CONF_OFFLINE_THRESHOLD_HOURS = "offline_threshold_hours"

# HA notification when VSS reports orphan / session problem (automatic poll)
CONF_HEALTH_HA_NOTIFICATION_ENABLED = "health_ha_notification_enabled"

# VSS global Sleep Manager (Settings → Global → Features). When on, tablets sleep
# until ScheduledWakeup and cannot be woken remotely — bad for Always Online homes.
CONF_AUTO_DISABLE_SLEEP_MANAGER = "auto_disable_sleep_manager"
# Repair / alert when Sleep Manager is on without Cyclic Sleep Schedule.
# Users who intentionally use VSS Sleep Manager can turn this off.
CONF_WARN_SLEEP_MANAGER = "warn_sleep_manager"

OFFLINE_THRESHOLD_HOUR_CHOICES = (1, 4, 24)

# Limit długości Data URI dla HTML
URL_LENGTH_LIMIT = 4096
# Wygenerowany HTML Joana trzymamy w /config, poza www.
# Katalog www jest serwowany jako /local/ bez logowania i Spook go zgłasza.
CACHE_STORAGE_DIR = "visionect_joan_cache"
# Stary publiczny folder. Sprzątanie go usuwa, żeby /local/visionect_cache/ nie wracał.
CACHE_DIR_NAME = "visionect_cache"
CACHE_HTTP_PREFIX = "/api/visionect_joan/cache/"

# Nazwa eventu dla wyników komend usług
EVENT_COMMAND_RESULT = f"{DOMAIN}_command_result"

UNKNOWN_STRINGS = {
    "unknown", "nieznany", "none", "", "n/a", "na", "unknown_value", "unavailable"
}

VSS_ERROR_CODE_OK_STATE = "ok"


def vss_error_code_is_nonzero(code_raw: str | int | None) -> bool:
    """True when VSS Status.ErrorCode indicates an active device error."""
    if code_raw is None:
        return False
    t = str(code_raw).strip().lower()
    if not t or t in UNKNOWN_STRINGS or t in ("0", "0x0", "0x00", "00"):
        return False
    if t.startswith("0x") and len(t) > 2:
        try:
            return int(t, 16) != 0
        except ValueError:
            return True
    try:
        return int(t, 10) != 0
    except ValueError:
        return True


def vss_error_code_sensor_state(code_raw: str | int | None) -> str | None:
    """Map VSS ErrorCode to a HA-friendly sensor state (ok / code / unknown)."""
    if code_raw is None:
        return None
    raw = str(code_raw).strip()
    if not raw or raw.lower() in UNKNOWN_STRINGS:
        return None
    if not vss_error_code_is_nonzero(raw):
        return VSS_ERROR_CODE_OK_STATE
    return raw


def vss_error_code_normalize(code_raw: str | int | None) -> int | None:
    """Parse VSS ErrorCode (decimal or 0x hex) to an integer for lookup tables."""
    if code_raw is None:
        return None
    t = str(code_raw).strip().lower()
    if not t or t in UNKNOWN_STRINGS:
        return None
    if t.startswith("0x"):
        try:
            return int(t, 16)
        except ValueError:
            return None
    try:
        return int(t, 10)
    except ValueError:
        return None

DISPLAY_ROTATIONS = {
    "0": "Portrait",
    "1": "Landscape, 90°",
    "2": "Portrait, 180°",
    "3": "Landscape, 270°",
}

DITHERING_OPTIONS = ["none", "bayer", "floyd-steinberg"]
ENCODING_OPTIONS = ["1", "4"]

ROTATION_OPTIONS = ["Portrait", "Landscape, 90°", "Portrait, 180°", "Landscape, 270°"]
ROTATION_TO_API = {
    "Portrait": "0",
    "Landscape, 90°": "1",
    "Portrait, 180°": "2",
    "Landscape, 270°": "3",
}

SLEEP_PERIODIC_OPTIONS = ["Periodic", "Disabled"]
SLEEP_PERIODIC_TO_API = {
    "Periodic": "true",
    "Disabled": "false",
}

# Harmonogram uśpienia: 0 = zawsze online (opcjonalny sen tylko przy >0 min).
SLEEP_SCHEDULE_OPTION_ALWAYS_ONLINE = "0 min (always online)"
SLEEP_SCHEDULE_OPTIONS = [
    SLEEP_SCHEDULE_OPTION_ALWAYS_ONLINE,
    "1 min",
    "2 min",
    "3 min",
    "5 min",
    "10 min",
    "15 min",
    "30 min",
    "60 min",
    "90 min",
    "120 min",
    "180 min",
]
SLEEP_SCHEDULE_TO_API = {
    SLEEP_SCHEDULE_OPTION_ALWAYS_ONLINE: "0",
    # Legacy label from older builds (Push Mode) — still maps to 0 / always online.
    "0 min (push mode)": "0",
    "1 min": "1",
    "2 min": "2",
    "3 min": "3",
    "5 min": "5",
    "10 min": "10",
    "15 min": "15",
    "30 min": "30",
    "60 min": "60",
    "90 min": "90",
    "120 min": "120",
    "180 min": "180",
}

PUSH_MODE_OPTIONS = ["Enabled", "Disabled"]
PUSH_MODE_TO_API = {
    "Enabled": "true",
    "Disabled": "false",
}

ATTR_PREDEFINED_URL = "predefined_url"

# Statusy
IP_UNKNOWN = "unknown"
STATE_ONLINE = "online"
STATE_OFFLINE = "offline"
STATE_SLEEPING = "sleeping"

# VSS GUI/API: State bywa online|offline oraz sleeping|charging (ładowanie ≠ rozłączenie).
VSS_CONNECTED_STATES = frozenset({"1", "online", "2", "sleeping", "charging"})


def is_vss_device_connected(state: object | None) -> bool:
    """True when VSS State means the tablet still has a live link (not offline)."""
    if state is None:
        return False
    return str(state).strip().lower() in VSS_CONNECTED_STATES

MODEL_JOAN6 = "Joan 6"

SCAN_INTERVAL = timedelta(minutes=15)
POLL_INTERVAL_ECO = timedelta(minutes=20)
POLL_INTERVAL_NORMAL = timedelta(minutes=15)
POLL_INTERVAL_ALERT = timedelta(minutes=5)
# Eco: 20 min poll × 12 ticks ≈ session fetch co ~4 h (was 6 ≈ 2 h).
SESSION_REFRESH_EVERY_TICKS_ECO = 12
SESSION_REFRESH_EVERY_TICKS_NORMAL = 4
SESSION_REFRESH_EVERY_TICKS_ALERT = 2
# TCLV heartbeat seconds by adaptive refresh profile (resolved by name, not hardcoded ID).
HEARTBEAT_INTERVAL_BY_PROFILE = {
    "eco": "60",
    "normal": "30",
    "alert": "10",
}
BATTERY_VOLTAGE_DIVIDER = 1000

# Endpointy API Visionect (kolekcje z / na końcu; szczegóły {uuid} bez — zgodnie z VSS na LAN)
API_PING = "/api/user/"
API_DEVICES = "/api/device/"
API_DEVICE_DETAIL = "/api/device/{uuid}"
API_SESSION = "/api/session/"
API_SESSION_DETAIL = "/api/session/{uuid}"
API_REBOOT = "/api/device/{uuid}/reboot"
API_RESTART_SESSION = "/api/session/{uuid}/restart"
API_CLEAR_WEB_CACHE = "/api/session/webkit-clear-cache"
API_REBOOT_BATCH = "/api/device/reboot"
API_RESTART_SESSION_BATCH = "/api/session/restart"
API_ORPHANS = "/api/orphans"
API_TCLV_LIST = "/api/devicetclv/{uuid}"
API_TCLV_PARAM = "/api/cmd/Param/{uuid}"
API_SCREENSHOT = "/api/live/device/{uuid}/cached.png"
API_DEVICE_STATUS = "/api/devicestatus/{uuid}"  # Historyczne statusy urządzenia
API_BACKEND_IMAGE = "/backend/{uuid}"  # HTTP Backend - push obrazu (bez trailing slash)
TCLV_SLEEP_MODE_ID = 52

# Usługi
SERVICE_FORCE_REFRESH = "force_refresh"
SERVICE_CLEAR_DISPLAY = "clear_display"
SERVICE_RELOAD_URL = "reload_url"
SERVICE_SLEEP_DEVICE = "sleep_device"
SERVICE_WAKE_DEVICE = "wake_device"
SERVICE_SEND_QR_CODE = "send_qr_code"
SERVICE_SEND_KEYPAD = "send_keypad"
SERVICE_SEND_BUTTON_PANEL = "send_button_panel"

SUPPORTED_IMAGE_FORMATS = ["png", "jpg", "jpeg", "gif", "svg", "webp"]

NETWORK_RETRY_DELAY = 60
MAX_RETRY_ATTEMPTS = 3

ATTR_CALENDAR_ENTITY = "calendar_entity"
ATTR_DURATION_DAYS = "duration_days"
ATTR_DISPLAY_STYLE = "display_style"
ATTR_SCREEN_SIZE = "screen_size"
SCREEN_SIZE_OPTIONS = ["joan6", "joan13"]