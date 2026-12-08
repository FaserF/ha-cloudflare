"""Repair issue helpers for the Cloudflare Advanced integration."""

from __future__ import annotations

from homeassistant.core import HomeAssistant
from homeassistant.helpers import issue_registry as ir

from .const import DOMAIN


def _migration_auth_issue_id(entry_id: str) -> str:
    """Return the repair issue ID for Core Cloudflare migration auth failures."""
    return f"migration_auth_failed_{entry_id}"


def _legacy_domain_issue_id(entry_id: str) -> str:
    """Return the repair issue ID for legacy cloudflare_advanced migration."""
    return f"legacy_domain_migrated_{entry_id}"


def async_create_migration_auth_repair(
    hass: HomeAssistant,
    entry_id: str,
    zone_name: str,
    error: str,
) -> None:
    """Create a repair issue when migrating a Core Cloudflare entry fails auth."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        _migration_auth_issue_id(entry_id),
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.ERROR,
        translation_key="migration_auth_failed",
        translation_placeholders={
            "zone": zone_name,
            "error": error,
        },
    )


def async_create_legacy_domain_repair(hass: HomeAssistant, entry_id: str) -> None:
    """Create an informational repair issue when migrating from cloudflare_advanced."""
    ir.async_create_issue(
        hass,
        DOMAIN,
        _legacy_domain_issue_id(entry_id),
        is_fixable=False,
        is_persistent=False,
        severity=ir.IssueSeverity.WARNING,
        translation_key="legacy_domain_migrated",
    )


def async_clear_entry_repairs(hass: HomeAssistant, entry_id: str) -> None:
    """Remove all repair issues associated with a config entry."""
    ir.async_delete_issue(hass, DOMAIN, _migration_auth_issue_id(entry_id))
    ir.async_delete_issue(hass, DOMAIN, _legacy_domain_issue_id(entry_id))
