"""Extracted sensor classes (pages) for sensor."""

from __future__ import annotations

import logging
from datetime import datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
)
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import CloudflareAdvancedCoordinator


class CloudflarePagesBaseSensor(
    CoordinatorEntity[CloudflareAdvancedCoordinator], SensorEntity
):
    """Base sensor for a Cloudflare Pages project sensor."""

    _attr_has_entity_name = True
    _attr_entity_registry_enabled_default = False

    def __init__(
        self,
        coordinator: CloudflareAdvancedCoordinator,
        project_name: str,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self._project_name = project_name

    def _get_project(self) -> dict[str, Any] | None:
        if not self.coordinator.data:
            return None
        for project in self.coordinator.data.get("pages_projects", []):
            if project["name"] == self._project_name:
                return project
        return None

    def _get_latest_deployment(self) -> dict[str, Any] | None:
        project = self._get_project()
        if project:
            return project.get("latest_deployment") or None
        return None

    def _get_account_id(self) -> str | None:
        zones = self.coordinator.data.get("zones", {})
        if zones:
            first_zone = next(iter(zones.values()))
            return first_zone.get("info", {}).get("account", {}).get("id")
        return None

    @property
    def available(self) -> bool:
        """Return False when project no longer exists in coordinator data."""
        return super().available and self._get_project() is not None

    @property
    def device_info(self) -> DeviceInfo:
        """Device info for this Pages project."""
        account_id = self._get_account_id()
        config_url = (
            f"https://dash.cloudflare.com/{account_id}/pages/view/{self._project_name}"
            if account_id
            else "https://dash.cloudflare.com"
        )
        return DeviceInfo(
            identifiers={(DOMAIN, f"pages_{self._project_name}")},
            name=self._project_name,
            model="Cloudflare Pages",
            manufacturer="Cloudflare",
            configuration_url=config_url,
        )


class CloudflarePagesStatusSensor(CloudflarePagesBaseSensor):
    """Sensor for Pages deployment status."""

    _attr_entity_registry_enabled_default = True
    _attr_icon = "mdi:cloud-check"

    def __init__(
        self, coordinator: CloudflareAdvancedCoordinator, project_name: str
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, project_name)
        self._attr_unique_id = f"pages_{project_name}_status"
        self._attr_translation_key = "pages_status"

    @property
    def native_value(self) -> str | None:
        """Return deployment status from latest stage."""
        deployment = self._get_latest_deployment()
        if deployment is None:
            return None
        latest_stage = deployment.get("latest_stage", {})
        return latest_stage.get("status") if latest_stage else None


class CloudflarePagesLastDeployedSensor(CloudflarePagesBaseSensor):
    """Sensor for Pages last deployment timestamp."""

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_entity_registry_enabled_default = True
    _attr_icon = "mdi:clock-check"

    def __init__(
        self, coordinator: CloudflareAdvancedCoordinator, project_name: str
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, project_name)
        self._attr_unique_id = f"pages_{project_name}_last_deployed"
        self._attr_translation_key = "pages_last_deployed"

    @property
    def native_value(self) -> Any | None:
        """Return when the latest deployment was created."""
        deployment = self._get_latest_deployment()
        if deployment is None:
            return None
        created_at = deployment.get("created_on")
        if created_at:
            try:
                return datetime.fromisoformat(created_at.replace("Z", "+00:00"))
            except ValueError as exc:
                logging.getLogger(__name__).debug(
                    "Invalid deployment timestamp %r: %s", created_at, exc
                )
        return None


class CloudflarePagesBranchSensor(CloudflarePagesBaseSensor):
    """Sensor for Pages deployment branch."""

    _attr_entity_registry_enabled_default = True
    _attr_icon = "mdi:source-branch"

    def __init__(
        self, coordinator: CloudflareAdvancedCoordinator, project_name: str
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, project_name)
        self._attr_unique_id = f"pages_{project_name}_branch"
        self._attr_translation_key = "pages_branch"

    @property
    def native_value(self) -> str | None:
        """Return branch that triggered latest deployment."""
        deployment = self._get_latest_deployment()
        if deployment is None:
            return None
        return (
            deployment.get("deployment_trigger", {}).get("metadata", {}).get("branch")
        )


class CloudflarePagesUrlSensor(CloudflarePagesBaseSensor):
    """Sensor for Pages deployment URL."""

    _attr_entity_registry_enabled_default = True
    _attr_icon = "mdi:link"

    def __init__(
        self, coordinator: CloudflareAdvancedCoordinator, project_name: str
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator, project_name)
        self._attr_unique_id = f"pages_{project_name}_url"
        self._attr_translation_key = "pages_url"

    @property
    def native_value(self) -> str | None:
        """Return deployment subdomain (first segment of pages.dev URL)."""
        deployment = self._get_latest_deployment()
        if deployment is None:
            return None
        url = deployment.get("url", "")
        host = url.removeprefix("https://").removeprefix("http://")
        return host.split(".")[0] if host else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return full deployment URL."""
        deployment = self._get_latest_deployment()
        if deployment is None:
            return {}
        url = deployment.get("url")
        return {"url": url} if url else {}


from .sensor_pages_extra import (  # noqa: E402,F401
    CloudflareCacheRatioSensor,
    CloudflareCertificateSensor,
    CloudflareImagesSensor,
    CloudflarePagesCommitHashSensor,
    CloudflarePagesDeploymentStageSensor,
    CloudflarePagesEnvironmentSensor,
    CloudflarePagesTriggerTypeSensor,
    CloudflareRatelimitSensor,
    CloudflareRegistrarDomainSensor,
    CloudflareTopThreatCountrySensor,
    CloudflareTunnelSensor,
)
