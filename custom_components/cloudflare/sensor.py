"""Sensor platform for Cloudflare Advanced."""

from __future__ import annotations

from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfInformation
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .ai_sensors import CloudflareAIGatewaySensor, CloudflareMCPPortalSensor
from .const import DOMAIN
from .coordinator import CloudflareAdvancedCoordinator


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up the sensor platform."""
    coordinator: CloudflareAdvancedCoordinator = entry.runtime_data
    entities: list[SensorEntity] = []

    # Add Zone Analytics Sensors
    for zone_id, zone_data in coordinator.data.get("zones", {}).items():
        zone_name = zone_data["info"]["name"]
        entities.append(
            CloudflareAnalyticsSensor(coordinator, zone_id, zone_name, "requests")
        )
        entities.append(
            CloudflareAnalyticsSensor(coordinator, zone_id, zone_name, "bytes")
        )
        entities.append(
            CloudflareAnalyticsSensor(coordinator, zone_id, zone_name, "threats")
        )
        entities.append(
            CloudflareAnalyticsSensor(coordinator, zone_id, zone_name, "uniques")
        )
        entities.append(CloudflareFirewallEventSensor(coordinator, zone_id, zone_name))
        if zone_data.get("cert_packs"):
            entities.append(
                CloudflareCertificateSensor(coordinator, zone_id, zone_name)
            )
        entities.append(CloudflareCacheRatioSensor(coordinator, zone_id, zone_name))
        entities.append(
            CloudflareTopThreatCountrySensor(coordinator, zone_id, zone_name)
        )

    # Add Worker Sensors
    for worker in coordinator.data.get("workers", []):
        entities.append(CloudflareWorkerSensor(coordinator, worker))

    # Add Turnstile Widgets Sensors
    for widget in coordinator.data.get("turnstile_widgets", []):
        entities.append(CloudflareTurnstileSensor(coordinator, widget))

    # Add Cloudflare Pages Sensors (one device per project, multiple sensors)
    for project in coordinator.data.get("pages_projects", []):
        project_name = project["name"]
        entities.extend(
            [
                CloudflarePagesStatusSensor(coordinator, project_name),
                CloudflarePagesLastDeployedSensor(coordinator, project_name),
                CloudflarePagesBranchSensor(coordinator, project_name),
                CloudflarePagesUrlSensor(coordinator, project_name),
                CloudflarePagesDeploymentStageSensor(coordinator, project_name),
                CloudflarePagesEnvironmentSensor(coordinator, project_name),
                CloudflarePagesTriggerTypeSensor(coordinator, project_name),
                CloudflarePagesCommitHashSensor(coordinator, project_name),
            ]
        )

    # Add Registrar Domain Sensors
    for domain in coordinator.data.get("registrar_domains", []):
        entities.append(CloudflareRegistrarDomainSensor(coordinator, domain))

    # Add Images Sensors
    images_stats = coordinator.data.get("images_stats", {})
    if images_stats:
        entities.append(CloudflareImagesSensor(coordinator, "current"))
        entities.append(CloudflareImagesSensor(coordinator, "allowed"))

    # Add Account Level / API Limit Sensors
    entities.append(CloudflareRatelimitSensor(coordinator, "remaining"))
    entities.append(CloudflareRatelimitSensor(coordinator, "reset"))

    # Add Tunnel Sensors (Enum status sensor)
    for tunnel in coordinator.data.get("tunnels", []):
        entities.append(CloudflareTunnelSensor(coordinator, tunnel))

    # Add AI Gateway & Zero Trust MCP Portal Sensors
    for gw in coordinator.data.get("ai_gateways", []):
        entities.append(CloudflareAIGatewaySensor(coordinator, gw))
    for portal in coordinator.data.get("mcp_portals", []):
        entities.append(CloudflareMCPPortalSensor(coordinator, portal))

    async_add_entities(entities)


class CloudflareAnalyticsSensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], SensorEntity
):
    """Sensor for Cloudflare Analytics."""

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        zone_id: str,
        zone_name: str,
        sensor_type: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._zone_id = zone_id
        self._zone_name = zone_name
        self._sensor_type = sensor_type
        self._attr_unique_id = f"{zone_id}_analytics_{sensor_type}"

        self._attr_translation_key = sensor_type
        self._attr_has_entity_name = True

        # Disable rarely used analytics by default
        if sensor_type in ["threats", "uniques"]:
            self._attr_entity_registry_enabled_default = False

        icons = {
            "requests": "mdi:chart-bar",
            "bytes": "mdi:download-network",
            "threats": "mdi:shield-alert",
            "uniques": "mdi:account-multiple",
        }
        self._attr_icon = icons.get(sensor_type)

        if sensor_type == "bytes":
            self._attr_device_class = SensorDeviceClass.DATA_SIZE
            self._attr_native_unit_of_measurement = UnitOfInformation.GIGABYTES
            self._attr_state_class = SensorStateClass.MEASUREMENT
        elif sensor_type in ["requests", "threats", "uniques"]:
            self._attr_native_unit_of_measurement = "Count"
            self._attr_state_class = SensorStateClass.MEASUREMENT

    @property
    def native_value(self) -> Any:
        """Return the state of the sensor."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        analytics = zone_data.get("analytics", {})

        if self._sensor_type == "bytes":
            # Convert bytes to Gigabytes for readable display
            bytes_val = analytics.get("bytes", 0)
            return round(bytes_val / (1024**3), 2)

        return analytics.get(self._sensor_type, 0)

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for the zone."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        account_id = zone_data.get("info", {}).get("account", {}).get("id")
        config_url = "https://dash.cloudflare.com"
        if account_id:
            config_url = f"https://dash.cloudflare.com/{account_id}/{self._zone_name}"

        return DeviceInfo(
            identifiers={(DOMAIN, self._zone_id)},
            name=f"Cloudflare Zone ({self._zone_id[:6]})",
            model="Cloudflare Zone Management",
            manufacturer="Cloudflare",
            configuration_url=config_url,
        )


class CloudflareWorkerSensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], SensorEntity
):
    """Sensor for Cloudflare Worker Deployment status."""

    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:cog-transfer"

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        worker: dict[str, Any],
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._worker_id = worker["id"]
        self._attr_unique_id = f"worker_{self._worker_id}_deployment"
        self._attr_translation_key = "worker_deployment"
        self._attr_has_entity_name = True
        self._attr_native_unit_of_measurement = "Status"

    @property
    def native_value(self) -> Any:
        """Return status."""
        for w in self.coordinator.data.get("workers", []):
            if w["id"] == self._worker_id:
                return "Active"
        return "Unknown"

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for Account level."""
        config_url = "https://dash.cloudflare.com"
        zones = self.coordinator.data.get("zones", {})
        if zones:
            first_zone = next(iter(zones.values()))
            account_id = first_zone.get("info", {}).get("account", {}).get("id")
            if account_id:
                config_url = f"https://dash.cloudflare.com/{account_id}"

        return DeviceInfo(
            identifiers={
                (
                    DOMAIN,
                    f"cloudflare_account_{(self.coordinator.data or {}).get('account_id') or self.coordinator.config_entry.entry_id}",
                )
            },
            name="Cloudflare Account Resources",
            manufacturer="Cloudflare",
            configuration_url=config_url,
        )


class CloudflareTurnstileSensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], SensorEntity
):
    """Sensor for Cloudflare Turnstile widgets."""

    _attr_entity_registry_enabled_default = False
    _attr_icon = "mdi:shield-check"

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        widget: dict[str, Any],
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._widget_id = widget["sitekey"]
        self._widget_name = widget.get("name", self._widget_id)
        self._attr_unique_id = f"turnstile_{self._widget_id}"
        self._attr_name = f"Turnstile {self._widget_name}"

    @property
    def native_value(self) -> Any:
        """Return the mode."""
        for w in self.coordinator.data.get("turnstile_widgets", []):
            if w["sitekey"] == self._widget_id:
                return w.get("mode", "unknown")
        return None

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for Account level."""
        return DeviceInfo(
            identifiers={
                (
                    DOMAIN,
                    f"cloudflare_account_{(self.coordinator.data or {}).get('account_id') or self.coordinator.config_entry.entry_id}",
                )
            },
            name="Cloudflare Account Resources",
            manufacturer="Cloudflare",
            configuration_url="https://dash.cloudflare.com",
        )


class CloudflareFirewallEventSensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], SensorEntity
):
    _unrecorded_attributes = frozenset({"client_ip", "source", "user_agent", "path", "events"})
    """Sensor for Cloudflare Firewall/Security events."""

    _attr_icon = "mdi:shield-lock"

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        zone_id: str,
        zone_name: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._zone_id = zone_id
        self._zone_name = zone_name
        self._attr_unique_id = f"{zone_id}_firewall_events"
        self._attr_translation_key = "firewall_events"
        self._attr_has_entity_name = True

    @property
    def native_value(self) -> Any:
        """Return the most recent action blocked."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        events = zone_data.get("firewall_events", [])
        if events:
            return events[0].get("action", "none")
        return "No recent events"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return details about the attack."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        events = zone_data.get("firewall_events", [])
        if events:
            ev = events[0]
            return {
                "ip": ev.get("ip"),
                "country": ev.get("country"),
                "rule_id": ev.get("rule_id"),
                "datetime": ev.get("datetime"),
            }
        return {}

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for the zone."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        account_id = zone_data.get("info", {}).get("account", {}).get("id")
        config_url = "https://dash.cloudflare.com"
        if account_id:
            config_url = f"https://dash.cloudflare.com/{account_id}/{self._zone_name}"

        return DeviceInfo(
            identifiers={(DOMAIN, self._zone_id)},
            name=f"Cloudflare Zone ({self._zone_id[:6]})",
            model="Cloudflare Zone Management",
            manufacturer="Cloudflare",
            configuration_url=config_url,
        )


from .sensor_pages import (  # noqa: E402,F401
    CloudflareCacheRatioSensor,
    CloudflareCertificateSensor,
    CloudflareImagesSensor,
    CloudflarePagesBaseSensor,
    CloudflarePagesBranchSensor,
    CloudflarePagesCommitHashSensor,
    CloudflarePagesDeploymentStageSensor,
    CloudflarePagesEnvironmentSensor,
    CloudflarePagesLastDeployedSensor,
    CloudflarePagesStatusSensor,
    CloudflarePagesTriggerTypeSensor,
    CloudflarePagesUrlSensor,
    CloudflareRatelimitSensor,
    CloudflareRegistrarDomainSensor,
    CloudflareTopThreatCountrySensor,
    CloudflareTunnelSensor,
)
