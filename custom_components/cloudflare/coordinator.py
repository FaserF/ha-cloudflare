"""Data update coordinator for Cloudflare Advanced."""

from __future__ import annotations

import asyncio
import ipaddress
import logging
from datetime import timedelta
from typing import Any

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import (
    DataUpdateCoordinator,
    UpdateFailed,
)

try:
    from homeassistant.helpers.update_coordinator import (
        UpdateFailedUnreachable,  # type: ignore[attr-defined]
    )
except ImportError:
    UpdateFailedUnreachable = UpdateFailed  # type: ignore[misc,assignment,no-redef]

from .api import CloudflareApiClient
from .const import (
    CONF_API_KEY,
    CONF_API_TOKEN,
    CONF_EMAIL,
    CONF_ENABLE_DDNS,
    CONF_RECORDS,
    CONF_UPDATE_INTERVAL,
    CONF_ZONES,
    DOMAIN,
)
from .exceptions import CloudflareError

_LOGGER = logging.getLogger(__name__)


class CloudflareAdvancedCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Class to manage fetching Cloudflare data."""

    config_entry: ConfigEntry

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        """Initialize the coordinator."""
        self.config_entry = entry

        # Get settings from options or data
        self.api_token = entry.options.get(
            CONF_API_TOKEN, entry.data.get(CONF_API_TOKEN)
        )
        self.email = entry.options.get(CONF_EMAIL, entry.data.get(CONF_EMAIL))
        self.api_key = entry.options.get(CONF_API_KEY, entry.data.get(CONF_API_KEY))
        self.zone_ids = entry.data.get(CONF_ZONES, [])
        update_interval = entry.options.get(CONF_UPDATE_INTERVAL, 3600)
        self.enable_ddns = entry.options.get(
            CONF_ENABLE_DDNS, entry.data.get(CONF_ENABLE_DDNS, False)
        )

        self.ddns_records = entry.options.get(
            CONF_RECORDS, entry.data.get(CONF_RECORDS, [])
        )

        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=update_interval),
        )

        session = async_get_clientsession(hass)
        self.client = CloudflareApiClient(
            session, api_token=self.api_token, email=self.email, api_key=self.api_key
        )

    async def _async_update_data(self) -> dict[str, Any]:
        """Fetch all data from Cloudflare and perform automated DDNS updates."""
        data: dict[str, Any] = {
            "zones": {},
            "tunnels": [],
            "public_ip": None,
            "workers": [],
            "turnstile_widgets": [],
            "access_apps": [],
            "pages_projects": [],
        }

        try:
            # 1. Get current public IPv4 (DDNS) only when DDNS is enabled
            public_ip = None
            if self.enable_ddns:
                ip_services = (
                    ("https://api.ipify.org?format=json", "ip"),
                    ("https://ipv4.icanhazip.com", ""),
                )
                for url, key in ip_services:
                    try:
                        async with self.client.session.get(
                            url, timeout=aiohttp.ClientTimeout(total=10)
                        ) as resp:
                            if resp.status == 200:
                                content_type = resp.headers.get("Content-Type", "")
                                candidate_ip = None
                                if "application/json" in content_type:
                                    ip_info = await resp.json()
                                    candidate_ip = ip_info.get(key)
                                else:
                                    text_val = (await resp.text()).strip()
                                    if text_val and not text_val.startswith("<"):
                                        candidate_ip = text_val
                                if (
                                    candidate_ip
                                    and ipaddress.ip_address(candidate_ip).version == 4
                                ):
                                    public_ip = candidate_ip
                                    data["public_ip"] = public_ip
                                    break
                    except (
                        aiohttp.ClientError,
                        TimeoutError,
                        KeyError,
                        ValueError,
                    ) as ip_err:
                        _LOGGER.debug(
                            "Failed to fetch public IPv4 from %s: %s", url, ip_err
                        )

            # 2. Fetch all zones
            all_zones = await self.client.get_zones()
            account_id = None

            try:
                accounts = await self.client.get_accounts()
                if accounts:
                    account_id = accounts[0]["id"]
            except (CloudflareError, aiohttp.ClientError, KeyError) as acc_err:
                _LOGGER.debug("Failed to fetch accounts directly: %s", acc_err)

            async def _fetch_single_zone(
                zone: dict[str, Any],
            ) -> tuple[str, dict[str, Any]] | None:
                zone_id = zone["id"]
                if zone_id not in self.zone_ids:
                    return None

                settings_task = self.client.get_zone_settings(zone_id)
                records_task = self.client.get_dns_records(zone_id)
                analytics_task = self.client.get_analytics(zone_id)
                health_checks_task = self.client.get_health_checks(zone_id)
                page_rules_task = self.client.get_page_rules(zone_id)
                firewall_task = self.client.get_firewall_events(zone_id)
                cert_packs_task = self.client.get_certificate_packs(zone_id)
                email_rules_task = self.client.get_email_routing_rules(zone_id)
                rulesets_task = self.client.get_zone_rulesets(zone_id)

                zone_results = await asyncio.gather(
                    settings_task,
                    records_task,
                    analytics_task,
                    health_checks_task,
                    page_rules_task,
                    firewall_task,
                    cert_packs_task,
                    email_rules_task,
                    rulesets_task,
                    return_exceptions=True,
                )
                (
                    settings,
                    dns_records,
                    analytics,
                    health_checks,
                    page_rules,
                    firewall,
                    cert_packs,
                    email_rules,
                    rulesets,
                ) = zone_results

                waf_rules: list[dict[str, Any]] = []
                cache_rules: list[dict[str, Any]] = []
                custom_ruleset_id = None
                cache_ruleset_id = None
                rulesets_list: list[dict[str, Any]] = (
                    rulesets if isinstance(rulesets, list) else []
                )
                if rulesets_list:
                    waf_task = None
                    cache_task = None
                    for ruleset in rulesets_list:
                        if ruleset.get("phase") == "http_request_firewall_custom":
                            custom_ruleset_id = str(ruleset["id"])
                            waf_task = self.client.get_zone_ruleset_rules(
                                zone_id, custom_ruleset_id
                            )
                        elif ruleset.get("phase") == "http_request_cache_settings":
                            cache_ruleset_id = str(ruleset["id"])
                            cache_task = self.client.get_zone_ruleset_rules(
                                zone_id, cache_ruleset_id
                            )

                    if waf_task or cache_task:
                        sub_res = await asyncio.gather(
                            waf_task if waf_task else asyncio.sleep(0),
                            cache_task if cache_task else asyncio.sleep(0),
                            return_exceptions=True,
                        )
                        if waf_task and isinstance(sub_res[0], list):
                            waf_rules = sub_res[0]
                        if cache_task and isinstance(sub_res[1], list):
                            cache_rules = sub_res[1]

                dns_list: list[dict[str, Any]] = (
                    dns_records if isinstance(dns_records, list) else []
                )

                # Perform automatic DDNS update if IP changed and enabled for this record
                if self.enable_ddns and public_ip and dns_list:
                    for record in dns_list:
                        if (
                            record.get("type") == "A"
                            and record.get("id") in self.ddns_records
                            and record.get("content") != public_ip
                        ):
                            _LOGGER.info(
                                "Updating Cloudflare DNS record %s from %s to %s",
                                record.get("name"),
                                record.get("content"),
                                public_ip,
                            )
                            try:
                                await self.client.update_dns_record(
                                    zone_id,
                                    str(record["id"]),
                                    {
                                        "name": str(record["name"]),
                                        "type": "A",
                                        "content": public_ip,
                                        "proxied": record.get("proxied", True),
                                        "ttl": record.get("ttl", 1),
                                    },
                                )
                            except (
                                CloudflareError,
                                aiohttp.ClientError,
                            ) as dns_update_err:
                                _LOGGER.error(
                                    "Failed to update DNS record: %s",
                                    dns_update_err,
                                )

                return zone_id, {
                    "info": zone,
                    "settings": settings if not isinstance(settings, Exception) else [],
                    "dns_records": dns_list,
                    "analytics": analytics
                    if not isinstance(analytics, Exception)
                    else {},
                    "health_checks": health_checks
                    if not isinstance(health_checks, Exception)
                    else [],
                    "page_rules": page_rules
                    if not isinstance(page_rules, Exception)
                    else [],
                    "firewall_events": firewall
                    if not isinstance(firewall, Exception)
                    else [],
                    "cert_packs": cert_packs
                    if not isinstance(cert_packs, Exception)
                    else [],
                    "email_rules": email_rules
                    if not isinstance(email_rules, Exception)
                    else [],
                    "waf_rules": waf_rules,
                    "custom_ruleset_id": custom_ruleset_id,
                    "cache_rules": cache_rules,
                    "cache_ruleset_id": cache_ruleset_id,
                }

            zone_tasks = [_fetch_single_zone(zone) for zone in all_zones]
            fetched_zones = await asyncio.gather(*zone_tasks, return_exceptions=True)
            for item in fetched_zones:
                if item and isinstance(item, tuple):
                    z_id, z_data = item
                    data["zones"][z_id] = z_data
                    if not account_id and z_data.get("info", {}).get("account", {}).get(
                        "id"
                    ):
                        account_id = z_data["info"]["account"]["id"]

            # 3. Fetch Tunnels & Account level services
            data["account_id"] = account_id
            if account_id:
                tunnels_task = self.client.get_tunnels(account_id)
                workers_task = self.client.get_workers(account_id)
                turnstile_task = self.client.get_turnstile_widgets(account_id)
                access_task = self.client.get_access_apps(account_id)
                pages_task = self.client.get_pages_projects(account_id)
                gateway_rules_task = self.client.get_gateway_rules(account_id)
                lb_pools_task = self.client.get_load_balancer_pools(account_id)
                registrar_task = self.client.get_registrar_domains(account_id)
                images_task = self.client.get_images_stats(account_id)
                ai_gateways_task = self.client.get_ai_gateways(account_id)
                mcp_portals_task = self.client.get_mcp_portals(account_id)

                results = await asyncio.gather(
                    tunnels_task,
                    workers_task,
                    turnstile_task,
                    access_task,
                    pages_task,
                    gateway_rules_task,
                    lb_pools_task,
                    registrar_task,
                    images_task,
                    ai_gateways_task,
                    mcp_portals_task,
                    return_exceptions=True,
                )
                (
                    tunnels,
                    workers,
                    widgets,
                    apps,
                    pages,
                    gateway_rules,
                    lb_pools,
                    registrar,
                    images,
                    ai_gateways,
                    mcp_portals,
                ) = results

                data["workers"] = workers if not isinstance(workers, Exception) else []
                data["turnstile_widgets"] = (
                    widgets if not isinstance(widgets, Exception) else []
                )
                data["access_apps"] = apps if not isinstance(apps, Exception) else []
                data["pages_projects"] = (
                    pages if not isinstance(pages, Exception) else []
                )
                data["gateway_rules"] = (
                    gateway_rules if not isinstance(gateway_rules, Exception) else []
                )
                data["load_balancer_pools"] = (
                    lb_pools if not isinstance(lb_pools, Exception) else []
                )
                data["registrar_domains"] = (
                    registrar if not isinstance(registrar, Exception) else []
                )
                data["images_stats"] = (
                    images if not isinstance(images, Exception) else {}
                )
                data["ai_gateways"] = (
                    ai_gateways if not isinstance(ai_gateways, Exception) else []
                )
                data["mcp_portals"] = (
                    mcp_portals if not isinstance(mcp_portals, Exception) else []
                )

                tunnels_list: list[dict[str, Any]] = (
                    tunnels if isinstance(tunnels, list) else []
                )
                for tunnel in tunnels_list:
                    tunnel_id = str(tunnel["id"])
                    connections = await self.client.get_tunnel_connections(
                        account_id, tunnel_id
                    )
                    tunnel["connections"] = connections
                    data["tunnels"].append(tunnel)

                data["ratelimit"] = self.client.last_ratelimit

            return data

        except aiohttp.ClientError as err:
            raise UpdateFailedUnreachable(
                f"Unable to reach Cloudflare API: {err}"
            ) from err
        except CloudflareError as err:
            raise UpdateFailed(
                f"Error communicating with Cloudflare API: {err}"
            ) from err
