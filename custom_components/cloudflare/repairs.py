"""Repair issue helpers for the Cloudflare Advanced integration."""

from __future__ import annotations

from typing import Any

from homeassistant.components.repairs import RepairsFlow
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


class ConfirmRepairFlow(RepairsFlow):
    """Confirm restarting Home Assistant after an integration update."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Handle the first step of a fix flow."""
        return await self.async_step_confirm(user_input)

    async def async_step_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> Any:
        """Confirm restarting Home Assistant."""
        if user_input is not None:
            await self.hass.services.async_call("homeassistant", "restart")
            return self.async_create_entry(title="", data={})
        return self.async_show_form(step_id="confirm")


async def async_create_fix_flow(
    hass: HomeAssistant,
    issue_id: str,
    data: dict[str, str | int | float | None] | None,
) -> RepairsFlow:
    """Create flow to fix restart_required_* issues."""
    del hass, data
    if issue_id.startswith("restart_required_"):
        return ConfirmRepairFlow()
    return ConfirmRepairFlow()
