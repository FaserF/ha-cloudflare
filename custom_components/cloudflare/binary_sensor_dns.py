"""DNS security (DMARC, DKIM, SPF) binary sensors for Cloudflare Advanced."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import BinarySensorEntity
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CloudflareAdvancedCoordinator


def _zone_device_info(
    coordinator: CloudflareAdvancedCoordinator, zone_id: str, zone_name: str
) -> DeviceInfo:
    """Build DeviceInfo for a Cloudflare zone."""
    zone_data = coordinator.data.get("zones", {}).get(zone_id, {})
    account_id = zone_data.get("info", {}).get("account", {}).get("id")
    config_url = "https://dash.cloudflare.com"
    if account_id:
        config_url = f"https://dash.cloudflare.com/{account_id}/{zone_name}"

    return DeviceInfo(
        identifiers={(DOMAIN, zone_id)},
        name=zone_name,
        model="Cloudflare Zone Management",
        manufacturer="Cloudflare",
        configuration_url=config_url,
    )


class CloudflareZoneDmarcBinarySensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], BinarySensorEntity
):
    """Binary sensor to check if DMARC is configured/valid for a zone."""

    _attr_entity_registry_enabled_default = False
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        zone_id: str,
        zone_name: str,
    ) -> None:
        """Initialize the DMARC sensor."""
        super().__init__(coordinator)
        self._zone_id = zone_id
        self._zone_name = zone_name
        self._attr_unique_id = f"dmarc_valid_{self._zone_id}"
        self._attr_translation_key = "dmarc_valid"

    @property
    def is_on(self) -> bool:
        """Return true if DMARC is configured."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        for record in zone_data.get("dns_records", []):
            if record.get("type") == "TXT":
                name = record.get("name", "")
                content = record.get("content", "")
                if name.startswith("_dmarc") and content.strip().startswith("v=DMARC1"):
                    return True
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return DMARC record attributes."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        for record in zone_data.get("dns_records", []):
            if record.get("type") == "TXT":
                name = record.get("name", "")
                content = record.get("content", "")
                if name.startswith("_dmarc") and content.strip().startswith("v=DMARC1"):
                    return {
                        "record_name": name,
                        "record_value": content,
                    }
        return {}

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for the zone."""
        return _zone_device_info(self.coordinator, self._zone_id, self._zone_name)


class CloudflareZoneDkimBinarySensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], BinarySensorEntity
):
    """Binary sensor to check if DKIM is configured/valid for a zone."""

    _attr_entity_registry_enabled_default = False
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        zone_id: str,
        zone_name: str,
    ) -> None:
        """Initialize the DKIM sensor."""
        super().__init__(coordinator)
        self._zone_id = zone_id
        self._zone_name = zone_name
        self._attr_unique_id = f"dkim_valid_{self._zone_id}"
        self._attr_translation_key = "dkim_valid"

    @property
    def is_on(self) -> bool:
        """Return true if DKIM is configured."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        for record in zone_data.get("dns_records", []):
            if record.get("type") == "TXT" and "_domainkey" in record.get("name", ""):
                return True
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return DKIM record attributes."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        dkim_records = [
            {
                "record_name": record.get("name", ""),
                "record_value": record.get("content", ""),
            }
            for record in zone_data.get("dns_records", [])
            if record.get("type") == "TXT" and "_domainkey" in record.get("name", "")
        ]
        if dkim_records:
            return {
                "records": dkim_records,
                "total_dkim_keys": len(dkim_records),
            }
        return {}

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for the zone."""
        return _zone_device_info(self.coordinator, self._zone_id, self._zone_name)


class CloudflareZoneSpfBinarySensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], BinarySensorEntity
):
    """Binary sensor to check if SPF is configured/valid for a zone."""

    _attr_entity_registry_enabled_default = False
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        zone_id: str,
        zone_name: str,
    ) -> None:
        """Initialize the SPF sensor."""
        super().__init__(coordinator)
        self._zone_id = zone_id
        self._zone_name = zone_name
        self._attr_unique_id = f"spf_valid_{self._zone_id}"
        self._attr_translation_key = "spf_valid"

    @property
    def is_on(self) -> bool:
        """Return true if SPF is configured."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        for record in zone_data.get("dns_records", []):
            if record.get("type") == "TXT":
                if record.get("content", "").strip().startswith("v=spf1"):
                    return True
        return False

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return SPF record attributes."""
        zone_data = self.coordinator.data.get("zones", {}).get(self._zone_id, {})
        for record in zone_data.get("dns_records", []):
            if record.get("type") == "TXT":
                content = record.get("content", "")
                if content.strip().startswith("v=spf1"):
                    return {
                        "record_name": record.get("name", ""),
                        "record_value": content,
                    }
        return {}

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for the zone."""
        return _zone_device_info(self.coordinator, self._zone_id, self._zone_name)
