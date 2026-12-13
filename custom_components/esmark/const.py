"""Constants for the Esmark integration."""

DOMAIN = "esmark"
MANUFACTURER = "Esmark"

# API endpoints
AUTH_API_URL = "https://auth.svc.esmark.dk"
LOGIN_OWNER_API_URL = "https://login-owner.svc.esmark.dk"
LOGIN_PAGE_URL = "https://ejerlogin.esmark.dk/login/"

# Default polling interval (30 minutes)
DEFAULT_SCAN_INTERVAL = 30 * 60  # seconds

# Timeout for API requests (seconds)
API_REQUEST_TIMEOUT = 30

# Config flow schema keys
CONF_EMAIL = "email"
CONF_PASSWORD = "password"

# Reservation status values
# Note: These are observed from the API but may need refinement
RESERVATION_STATUS_CONFIRMED = 4  # Observed with Invoice
RESERVATION_STATUS_QUOTE = 3      # Observed with Quote type

# Blocking group names
BLOCKING_GROUP_OWNER = "Ejerspærring"

# Attributes for calendar events
EVENT_TYPE_BOOKING = "Booking"
EVENT_TYPE_OWNER_BLOCKING = "Owner blocking"
