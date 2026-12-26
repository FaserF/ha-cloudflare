"""Diagnostics support for Cloudflare Advanced."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .const import CONF_API_KEY, CONF_API_TOKEN, CONF_EMAIL

TO_REDACT = {
    CONF_API_TOKEN,
    CONF_API_KEY,
    CONF_EMAIL,
    "email",
    "api_token",
    "api_key",
    "token",
    "secret",
    "client_secret",
    "password",
    "authorization",
    "ip",
    "public_ip",
}
ISSUE_KEYS_TO_REDACT = TO_REDACT | {"zone", "zone_name", "domain", "record", "entry_title"}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    """Return diagnostics for a config entry."""
    coordinator = entry.runtime_data

    # Gather raw coordinator data safely
    coordinator_data = getattr(coordinator, "data", None) or {}

    return {
        "entry": async_redact_data(entry.as_dict(), TO_REDACT),
        "data": async_redact_data(coordinator_data, TO_REDACT),
    }
