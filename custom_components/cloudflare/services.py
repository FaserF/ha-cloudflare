"""Services for Cloudflare Advanced integration."""

from __future__ import annotations

import logging

import aiohttp

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant.core import HomeAssistant, ServiceCall
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import config_validation as cv

from .const import DOMAIN
from .coordinator import CloudflareAdvancedCoordinator
from .exceptions import CloudflareError
from .ssl_cert import (
    DEFAULT_CERT_PATH,
    DEFAULT_KEY_PATH,
    async_migrate_openssl_addon,
    generate_self_signed_cert_sync,
)

_LOGGER = logging.getLogger(__name__)

SERVICE_PURGE_CACHE = "purge_cache"
SERVICE_UPDATE_DNS_RECORD = "update_dns_record"
SERVICE_CREATE_DNS_RECORD = "create_dns_record"
SERVICE_UPDATE_RECORDS = "update_records"
SERVICE_GENERATE_SSL_CERT = "generate_ssl_certificate"
SERVICE_MIGRATE_OPENSSL_ADDON = "migrate_openssl_addon"

GENERATE_SSL_CERT_SCHEMA = vol.Schema(
    {
        vol.Required("website_name"): cv.string,
        vol.Optional("key_bits", default=4096): vol.All(
            int, vol.Range(min=2048, max=4096)
        ),
        vol.Optional("valid_days", default=10000): vol.All(
            int, vol.Range(min=1, max=36500)
        ),
        vol.Optional("key_path", default=DEFAULT_KEY_PATH): cv.string,
        vol.Optional("cert_path", default=DEFAULT_CERT_PATH): cv.string,
    }
)

PURGE_CACHE_SCHEMA = vol.Schema(
    {
        vol.Required("zone_id"): cv.string,
        vol.Optional("purge_everything", default=True): cv.boolean,
        vol.Optional("files"): vol.All(cv.ensure_list, [cv.string]),
    }
)

UPDATE_DNS_RECORD_SCHEMA = vol.Schema(
    {
        vol.Required("zone_id"): cv.string,
        vol.Required("record_id"): cv.string,
        vol.Required("name"): cv.string,
        vol.Required("type"): cv.string,
        vol.Required("content"): cv.string,
        vol.Optional("proxied", default=True): cv.boolean,
        vol.Optional("ttl", default=1): cv.positive_int,
    }
)

CREATE_DNS_RECORD_SCHEMA = vol.Schema(
    {
        vol.Required("zone_id"): cv.string,
        vol.Required("name"): cv.string,
        vol.Required("type"): cv.string,
        vol.Required("content"): cv.string,
        vol.Optional("proxied", default=True): cv.boolean,
        vol.Optional("ttl", default=1): cv.positive_int,
    }
)


def _get_coordinators(hass: HomeAssistant) -> list[CloudflareAdvancedCoordinator]:
    """Return all active Cloudflare coordinators from loaded config entries."""
    return [
        entry.runtime_data
        for entry in hass.config_entries.async_entries(DOMAIN)
        if getattr(entry, "runtime_data", None) is not None
    ]


def _get_coordinator_for_zone(
    hass: HomeAssistant, zone_id: str
) -> CloudflareAdvancedCoordinator:
    """Resolve the coordinator owning the given zone_id."""
    for coordinator in _get_coordinators(hass):
        if zone_id in (coordinator.data or {}).get("zones", {}):
            return coordinator
    raise HomeAssistantError(
        f"Zone {zone_id} not found in any configured Cloudflare account"
    )


def async_setup_services(hass: HomeAssistant) -> None:
    """Set up services."""

    async def async_handle_purge_cache(call: ServiceCall) -> None:
        """Handle purge cache service."""
        zone_id = call.data["zone_id"]
        purge_everything = call.data["purge_everything"]
        files = call.data.get("files")
        coordinator = _get_coordinator_for_zone(hass, zone_id)

        try:
            await coordinator.client.purge_cache(zone_id, purge_everything, files)
            _LOGGER.info("Successfully purged Cloudflare cache for zone %s", zone_id)
        except (CloudflareError, aiohttp.ClientError) as ex:
            raise HomeAssistantError(
                f"Failed to purge Cloudflare cache for zone {zone_id}: {ex}"
            ) from ex

    async def async_handle_update_dns_record(call: ServiceCall) -> None:
        """Handle update DNS record service."""
        zone_id = call.data["zone_id"]
        record_id = call.data["record_id"]
        coordinator = _get_coordinator_for_zone(hass, zone_id)

        record_data = {
            "name": call.data["name"],
            "type": call.data["type"],
            "content": call.data["content"],
            "proxied": call.data["proxied"],
            "ttl": call.data["ttl"],
        }

        try:
            await coordinator.client.update_dns_record(zone_id, record_id, record_data)
            _LOGGER.info(
                "Successfully updated Cloudflare DNS record %s in zone %s",
                record_id,
                zone_id,
            )
            await coordinator.async_request_refresh()
        except (CloudflareError, aiohttp.ClientError) as ex:
            raise HomeAssistantError(
                f"Failed to update Cloudflare DNS record {record_id} in zone {zone_id}: {ex}"
            ) from ex

    async def async_handle_create_dns_record(call: ServiceCall) -> None:
        """Handle create DNS record service."""
        zone_id = call.data["zone_id"]
        coordinator = _get_coordinator_for_zone(hass, zone_id)

        record_data = {
            "name": call.data["name"],
            "type": call.data["type"],
            "content": call.data["content"],
            "proxied": call.data["proxied"],
            "ttl": call.data["ttl"],
        }

        try:
            await coordinator.client.create_dns_record(zone_id, record_data)
            _LOGGER.info(
                "Successfully created Cloudflare DNS record %s in zone %s",
                call.data["name"],
                zone_id,
            )
            await coordinator.async_request_refresh()
        except (CloudflareError, aiohttp.ClientError) as ex:
            raise HomeAssistantError(
                f"Failed to create Cloudflare DNS record {call.data['name']} in zone {zone_id}: {ex}"
            ) from ex

    async def async_handle_update_records(call: ServiceCall) -> None:
        """Handle update records service (trigger DDNS)."""
        _LOGGER.info("Triggering Cloudflare DDNS update")
        for coordinator in _get_coordinators(hass):
            await coordinator.async_request_refresh()

    hass.services.async_register(
        DOMAIN, SERVICE_PURGE_CACHE, async_handle_purge_cache, schema=PURGE_CACHE_SCHEMA
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_UPDATE_DNS_RECORD,
        async_handle_update_dns_record,
        schema=UPDATE_DNS_RECORD_SCHEMA,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_UPDATE_RECORDS,
        async_handle_update_records,
    )

    async def async_handle_generate_ssl_cert(call: ServiceCall) -> None:
        """Generate a self-signed SSL certificate natively using cryptography."""
        res = await hass.async_add_executor_job(
            generate_self_signed_cert_sync,
            call.data["website_name"],
            call.data["key_path"],
            call.data["cert_path"],
            call.data["key_bits"],
            call.data["valid_days"],
        )
        _LOGGER.info(
            "Generated self-signed SSL certificate for %s at %s",
            res["common_name"],
            res["cert_path"],
        )

    async def async_handle_migrate_openssl(call: ServiceCall) -> None:
        """Migrate legacy openssl add-on config and stop it."""
        await async_migrate_openssl_addon(hass, stop_addon=True)

    hass.services.async_register(
        DOMAIN,
        SERVICE_CREATE_DNS_RECORD,
        async_handle_create_dns_record,
        schema=CREATE_DNS_RECORD_SCHEMA,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_GENERATE_SSL_CERT,
        async_handle_generate_ssl_cert,
        schema=GENERATE_SSL_CERT_SCHEMA,
    )

    hass.services.async_register(
        DOMAIN,
        SERVICE_MIGRATE_OPENSSL_ADDON,
        async_handle_migrate_openssl,
    )


def async_unload_services(hass: HomeAssistant) -> None:
    """Unload services."""
    hass.services.async_remove(DOMAIN, SERVICE_PURGE_CACHE)
    hass.services.async_remove(DOMAIN, SERVICE_UPDATE_DNS_RECORD)
    hass.services.async_remove(DOMAIN, SERVICE_CREATE_DNS_RECORD)
    hass.services.async_remove(DOMAIN, SERVICE_UPDATE_RECORDS)
    hass.services.async_remove(DOMAIN, SERVICE_GENERATE_SSL_CERT)
    hass.services.async_remove(DOMAIN, SERVICE_MIGRATE_OPENSSL_ADDON)
