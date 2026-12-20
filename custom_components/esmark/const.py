"""Constants for the Esmark integration."""

DOMAIN = "esmark"
MANUFACTURER = "Esmark"

# API endpoints
AUTH_API_URL = "https://auth.svc.esmark.dk"
LOGIN_OWNER_API_URL = "https://login-owner.svc.esmark.dk"
LOGIN_PAGE_URL = "https://ejerlogin.esmark.dk/login/"

# X-AUTH-TOKEN keys extracted from login page configuration
# These are static application keys (not user-specific) embedded in the frontend
# Note: Different endpoints may require different keys from window.__NUXT__.config
AUTH_X_AUTH_TOKEN_KEY = "auth.key"  # For auth.svc.esmark.dk endpoints (login)
LOGIN_OWNER_X_AUTH_TOKEN_KEY = "loginOwner.publicKey"  # For login-owner.svc.esmark.dk endpoints

# Default polling interval (30 minutes)
DEFAULT_SCAN_INTERVAL = 30 * 60  # seconds

# Timeout for API requests (seconds)
API_REQUEST_TIMEOUT = 30

# Config flow schema keys
CONF_EMAIL = "email"
CONF_PASSWORD = "password"
CONF_LODGING_IDS = "lodging_ids"

# Reservation status values
RESERVATION_STATUS_CONFIRMED = 4  # Confirmed booking (Invoice)
RESERVATION_STATUS_OPTION = 2     # Option (not yet confirmed)

# Blocking group names
BLOCKING_GROUP_OWNER = "Ejerspærring"

# Calendar event types - stored as keys, translated via entity_component._
# Use the translation key, not the display name
EVENT_TYPE_BOOKING = "booking"              # Confirmed guest booking
EVENT_TYPE_OPTION = "option"                # Non-confirmed guest booking (option)
EVENT_TYPE_OWNER_BLOCKING = "owner_blocking"  # Owner's calendar block
