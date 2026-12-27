"""The Cloudflare Advanced integration."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING

import aiohttp
from homeassistant.config_entries import SOURCE_IMPORT, ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import CloudflareApiClient
from .const import (
    CONF_API_KEY,
    CONF_API_TOKEN,
    CONF_EMAIL,
    CONF_ENABLE_DDNS,
    CONF_RECORDS,
    CONF_ZONE,
    CONF_ZONES,
    DOMAIN,
    LEGACY_DOMAIN,
    PLATFORMS,
)
from .coordinator import CloudflareAdvancedCoordinator
from .exceptions import CloudflareError
from .frontend import async_setup_frontend
from .pii_migration import async_sanitize_entry_and_registry
from .repairs import (
    async_clear_entry_repairs,
    async_create_legacy_domain_repair,
    async_create_migration_auth_repair,
)
from .services import async_setup_services, async_unload_services

if TYPE_CHECKING:
    type CloudflareConfigEntry = ConfigEntry[CloudflareAdvancedCoordinator]
else:
    type CloudflareConfigEntry = ConfigEntry

_LOGGER = logging.getLogger(__name__)
_MARKETPLACE_CHECKED_KEY = f"{DOMAIN}_marketplace_checked"


async def async_ensure_marketplace_repo(
    hass: HomeAssistant, repo_full_name: str = "FaserF/ha-cloudflare"
) -> bool:
    """Ensure the repository is registered in Home Assistant Marketplace (fka HACS)."""
    for domain in ("marketplace", "hacs"):
        manager = hass.data.get(domain)
        if manager is None:
            continue
        repos = getattr(manager, "repositories", None)
        if isinstance(repos, dict):
            for repo_obj in repos.values():
                full_name = (
                    getattr(getattr(repo_obj, "data", None), "full_name", "") or ""
                )
                if full_name.lower() == repo_full_name.lower():
                    return True
        register_fn = getattr(manager, "async_register_repository", None)
        if callable(register_fn):
            try:
                await register_fn(repo_full_name, "integration")
                return True
            except Exception as err:  # noqa: BLE001
                _LOGGER.debug(
                    "Could not register %s in %s: %s",
                    repo_full_name,
                    domain,
                    err,
                )
    return False


async def _async_migrate_legacy_domain_entries(hass: HomeAssistant) -> None:
    """Migrate any orphaned cloudflare_advanced entries into the cloudflare domain."""
    legacy_entries = hass.config_entries.async_entries(LEGACY_DOMAIN)
    if not legacy_entries:
        return

    existing_unique_ids = {
        entry.unique_id
        for entry in hass.config_entries.async_entries(DOMAIN)
        if entry.unique_id is not None
    }

    for legacy_entry in legacy_entries:
        if (
            legacy_entry.unique_id is not None
            and legacy_entry.unique_id in existing_unique_ids
        ):
            _LOGGER.info(
                "Removing duplicate legacy %s config entry %s (already migrated)",
                LEGACY_DOMAIN,
                legacy_entry.entry_id,
            )
            await hass.config_entries.async_remove(legacy_entry.entry_id)
            continue

        _LOGGER.info(
            "Migrating legacy %s config entry '%s' (%s) to %s",
            LEGACY_DOMAIN,
            legacy_entry.title,
            legacy_entry.entry_id,
            DOMAIN,
        )
        result = await hass.config_entries.flow.async_init(
            DOMAIN,
            context={"source": SOURCE_IMPORT},
            data={
                "legacy_entry_id": legacy_entry.entry_id,
                "title": legacy_entry.title,
                "unique_id": legacy_entry.unique_id,
                "data": dict(legacy_entry.data),
                "options": dict(legacy_entry.options),
            },
        )
        if result.get("type") == "create_entry":
            created_entry = result.get("result")
            if created_entry is not None:
                async_create_legacy_domain_repair(hass, created_entry.entry_id)
            await hass.config_entries.async_remove(legacy_entry.entry_id)


async def async_migrate_entry(
    hass: HomeAssistant, config_entry: CloudflareConfigEntry
) -> bool:
    """Migrate a Core Cloudflare (v1) or legacy config entry to v2."""
    if config_entry.version > 2:
        return False

    if config_entry.version == 1:
        data = dict(config_entry.data)

        # Core Home Assistant `cloudflare` schema uses `zone` (name) + `records` (names)
        if CONF_ZONE in data and CONF_ZONES not in data:
            zone_name = str(data[CONF_ZONE])
            api_token = data.get(CONF_API_TOKEN)
            email = data.get(CONF_EMAIL)
            api_key = data.get(CONF_API_KEY)
            record_names = list(data.get(CONF_RECORDS, []))

            session = async_get_clientsession(hass)
            client = CloudflareApiClient(
                session, api_token=api_token, email=email, api_key=api_key
            )

            try:
                zones = await client.get_zones()
                matched_zone = next(
                    (
                        z
                        for z in zones
                        if z.get("name", "").lower() == zone_name.lower()
                    ),
                    None,
                )
                if matched_zone is None:
                    _LOGGER.error(
                        "Failed to migrate Core Cloudflare entry '%s': zone '%s' not found",
                        config_entry.title,
                        zone_name,
                    )
                    async_create_migration_auth_repair(
                        hass,
                        config_entry.entry_id,
                        zone_name,
                        f"Zone '{zone_name}' not found on account",
                    )
                    return False

                zone_id = matched_zone["id"]
                record_ids: list[str] = []
                if record_names:
                    dns_records = await client.get_dns_records(zone_id)
                    wanted = {name.lower() for name in record_names}
                    record_ids = [
                        rec["id"]
                        for rec in dns_records
                        if rec.get("type") == "A"
                        and rec.get("name", "").lower() in wanted
                    ]
            except (CloudflareError, aiohttp.ClientError) as ex:
                _LOGGER.warning(
                    "Temporary error migrating Core Cloudflare entry '%s': %s",
                    config_entry.title,
                    ex,
                )
                return False

            migrated_data: dict[str, object] = {
                CONF_ZONES: [zone_id],
                CONF_ENABLE_DDNS: bool(record_ids),
            }
            if api_token:
                migrated_data[CONF_API_TOKEN] = api_token
            else:
                if email:
                    migrated_data[CONF_EMAIL] = email
                if api_key:
                    migrated_data[CONF_API_KEY] = api_key
            if record_ids:
                migrated_data[CONF_RECORDS] = record_ids

            hass.config_entries.async_update_entry(
                config_entry,
                data=migrated_data,
                version=2,
            )
            _LOGGER.info(
                "Migrated Core Cloudflare entry '%s' (zone %s -> %s)",
                config_entry.title,
                zone_name,
                zone_id,
            )
        else:
            hass.config_entries.async_update_entry(
                config_entry,
                data=data,
                version=2,
            )

    return True


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Set up Cloudflare Advanced integration services."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: CloudflareConfigEntry) -> bool:
    """Set up Cloudflare Advanced from a config entry."""
    await async_sanitize_entry_and_registry(
        hass,
        entry,
        "Cloudflare Advanced",
        pii_pattern=r"(?i)^cloudflare\s*\(.+\)$|[a-z0-9._%+-]+@[a-z0-9.-]+\.[a-z]{2,}|\b(?:[a-z0-9-]+\.)+(?:de|com|net|org|eu|io|test)\b",
    )
    if not hass.services.has_service(DOMAIN, "purge_cache"):
        async_setup_services(hass)

    await _async_migrate_legacy_domain_entries(hass)

    import asyncio

    coordinator = CloudflareAdvancedCoordinator(hass, entry)
    try:
        await asyncio.wait_for(
            coordinator.async_config_entry_first_refresh(), timeout=3.0
        )
    except Exception as err:  # noqa: BLE001
        _LOGGER.info(
            "Cloudflare initial refresh deferred (%s); continuing startup with background refresh",
            err,
        )
    if coordinator.data is None:
        coordinator.data = {}
    entry.runtime_data = coordinator

    from .backup_service import async_register_backup_service

    async_register_backup_service(hass)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)

    if not coordinator.data:

        async def _async_deferred_refresh() -> None:
            from homeassistant.const import EVENT_HOMEASSISTANT_STARTED

            if not hass.is_running:
                started = asyncio.Event()
                unsub = hass.bus.async_listen_once(
                    EVENT_HOMEASSISTANT_STARTED, lambda _ev: started.set()
                )
                try:
                    await asyncio.wait_for(started.wait(), timeout=120)
                except TimeoutError:
                    unsub()
                jitter = 1.0 + (hash(entry.entry_id) % 140) / 10.0
                await asyncio.sleep(jitter)
            await coordinator.async_refresh()

        entry.async_create_background_task(
            hass,
            _async_deferred_refresh(),
            f"{DOMAIN}_deferred_refresh_{entry.entry_id}",
        )

    if not hass.data.get(_MARKETPLACE_CHECKED_KEY):
        hass.data[_MARKETPLACE_CHECKED_KEY] = True
        entry.async_create_background_task(
            hass, async_ensure_marketplace_repo(hass), f"{DOMAIN}_marketplace_check"
        )

    entry.async_on_unload(entry.add_update_listener(async_reload_entry))

    show_sidebar = bool(entry.options.get("show_in_sidebar", False))
    entry.async_on_unload(
        await async_setup_frontend(hass, show_in_sidebar=show_sidebar)
    )
    return True


async def async_reload_entry(hass: HomeAssistant, entry: CloudflareConfigEntry) -> None:
    """Reload config entry."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: CloudflareConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)

    if unload_ok:
        async_clear_entry_repairs(hass, entry.entry_id)
        remaining = [
            e
            for e in hass.config_entries.async_entries(DOMAIN)
            if e.entry_id != entry.entry_id
        ]
        if not remaining:
            async_unload_services(hass)

    return unload_ok
