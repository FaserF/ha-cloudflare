"""Sensors for Cloudflare AI Gateway and Zero Trust MCP Server Portals."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import SensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CloudflareAdvancedCoordinator


class CloudflareAIGatewaySensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], SensorEntity
):
    """Sensor representing a Cloudflare AI Gateway."""

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        gateway: dict[str, Any],
    ) -> None:
        """Initialize the AI Gateway sensor."""
        super().__init__(coordinator)
        self._gateway_id = str(gateway.get("id") or gateway.get("slug") or "")
        self._attr_name = f"Cloudflare AI Gateway: {self._gateway_id}"
        self._attr_unique_id = f"ai_gateway_{self._gateway_id}"
        self._attr_icon = "mdi:robot-outline"

    def _current(self) -> dict[str, Any] | None:
        for gw in (self.coordinator.data or {}).get("ai_gateways", []):
            if str(gw.get("id") or gw.get("slug") or "") == self._gateway_id:
                return gw
        return None

    @property
    def native_value(self) -> str | None:
        """Return active/disabled status of the AI Gateway."""
        gw = self._current()
        if gw is None:
            return None
        if gw.get("rate_limiting_interval") or gw.get("collect_logs") is not None:
            return "active"
        return "configured"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return AI Gateway configuration metadata."""
        gw = self._current() or {}
        return {
            "gateway_id": self._gateway_id,
            "collect_logs": gw.get("collect_logs"),
            "cache_ttl": gw.get("cache_ttl"),
            "cache_invalidate_on_update": gw.get("cache_invalidate_on_update"),
            "rate_limiting_interval": gw.get("rate_limiting_interval"),
            "rate_limiting_limit": gw.get("rate_limiting_limit"),
            "rate_limiting_technique": gw.get("rate_limiting_technique"),
            "authentication": gw.get("authentication"),
        }

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for Cloudflare AI Gateway."""
        account_id = (self.coordinator.data or {}).get("account_id")
        config_url = (
            f"https://dash.cloudflare.com/{account_id}/ai/ai-gateway"
            if account_id
            else "https://dash.cloudflare.com"
        )
        return DeviceInfo(
            identifiers={(DOMAIN, f"ai_gateway_{self._gateway_id}")},
            name=f"Cloudflare AI Gateway: {self._gateway_id}",
            manufacturer="Cloudflare AI Gateway",
            configuration_url=config_url,
        )


class CloudflareMCPPortalSensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], SensorEntity
):
    """Sensor representing a Cloudflare Zero Trust MCP Server Portal."""

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        portal: dict[str, Any],
    ) -> None:
        """Initialize the MCP Portal sensor."""
        super().__init__(coordinator)
        self._portal_id = str(portal.get("id") or "")
        name = str(portal.get("name") or self._portal_id)
        self._portal_name = name
        self._attr_name = f"Cloudflare MCP Portal: {name}"
        self._attr_unique_id = f"mcp_portal_{self._portal_id}"
        self._attr_icon = "mdi:server-network"

    def _current(self) -> dict[str, Any] | None:
        for portal in (self.coordinator.data or {}).get("mcp_portals", []):
            if str(portal.get("id") or "") == self._portal_id:
                return portal
        return None

    @property
    def native_value(self) -> str | None:
        """Return the MCP Portal readiness/sync state."""
        portal = self._current()
        if portal is None:
            return None
        return str(portal.get("status") or portal.get("sync_status") or "configured")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return MCP Portal metadata."""
        portal = self._current() or {}
        return {
            "portal_id": self._portal_id,
            "hostname": portal.get("hostname"),
            "description": portal.get("description"),
            "last_synced": portal.get("last_synced") or portal.get("modified_at"),
            "servers_count": len(portal.get("servers", []))
            if isinstance(portal.get("servers"), list)
            else None,
        }

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for Zero Trust MCP Portal."""
        account_id = (self.coordinator.data or {}).get("account_id")
        config_url = (
            f"https://one.dash.cloudflare.com/{account_id}/access/ai-controls"
            if account_id
            else "https://one.dash.cloudflare.com"
        )
        return DeviceInfo(
            identifiers={(DOMAIN, f"mcp_portal_{self._portal_id}")},
            name=f"Cloudflare MCP Portal: {self._portal_name}",
            manufacturer="Cloudflare Zero Trust",
            configuration_url=config_url,
        )
