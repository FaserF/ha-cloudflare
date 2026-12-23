"""Constants for the Cloudflare Advanced integration."""

from homeassistant.const import Platform

DOMAIN = "cloudflare"
LEGACY_DOMAIN = "cloudflare_advanced"

CONF_API_TOKEN = "api_token"
CONF_EMAIL = "email"
CONF_API_KEY = "api_key"
CONF_ZONE = "zone"
CONF_ZONES = "zones"
CONF_UPDATE_INTERVAL = "update_interval"
CONF_ENABLE_DDNS = "enable_ddns"
CONF_RECORDS = "records"

API_URL = "https://api.cloudflare.com/client/v4"
GRAPHQL_URL = "https://api.cloudflare.com/client/v4/graphql"

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.SWITCH,
    Platform.SELECT,
    Platform.BUTTON,
    Platform.UPDATE,
]
