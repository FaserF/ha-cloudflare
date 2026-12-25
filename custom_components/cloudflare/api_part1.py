"""Extracted methods (part 1) for CloudflareApiClient."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import TYPE_CHECKING, Any

import aiohttp

from .const import GRAPHQL_URL
from .exceptions import (
    CloudflareError,
)

_LOGGER = logging.getLogger(__name__)


class _CloudflareApiClientPart1Mixin:
    """Mixin part 1 for CloudflareApiClient."""

    if TYPE_CHECKING:
        session: aiohttp.ClientSession
        _headers: dict[str, str]

        async def _request(
            self, method: str, endpoint: str, json_data: dict[str, Any] | None = None
        ) -> Any: ...

    async def update_zone_setting(self, zone_id: str, setting: str, value: Any) -> Any:
        """Update a specific zone setting."""
        result = await self._request(
            "PATCH", f"zones/{zone_id}/settings/{setting}", json_data={"value": value}
        )
        return result.get("result", {})

    async def get_dns_records(self, zone_id: str) -> list[dict[str, Any]]:
        """Get all DNS records for a specific zone."""
        result = await self._request("GET", f"zones/{zone_id}/dns_records")
        return result.get("result", [])

    async def update_dns_record(
        self, zone_id: str, record_id: str, record_data: dict[str, Any]
    ) -> Any:
        """Update a specific DNS record."""
        result = await self._request(
            "PATCH", f"zones/{zone_id}/dns_records/{record_id}", json_data=record_data
        )
        return result.get("result", {})

    async def purge_cache(
        self,
        zone_id: str,
        purge_everything: bool = True,
        files: list[str] | None = None,
    ) -> Any:
        """Purge cache for a specific zone."""
        data: dict[str, Any] = {}
        if purge_everything:
            data["purge_everything"] = True
        elif files:
            data["files"] = files

        result = await self._request(
            "POST", f"zones/{zone_id}/purge_cache", json_data=data
        )
        return result.get("result", {})

    async def get_tunnels(self, account_id: str) -> list[dict[str, Any]]:
        """Get all Cloudflare Zero Trust Tunnels for an account."""
        result = await self._request(
            "GET", f"accounts/{account_id}/tunnels?is_deleted=false"
        )
        return result.get("result", [])

    async def get_tunnel_connections(
        self, account_id: str, tunnel_id: str
    ) -> list[dict[str, Any]]:
        """Get detailed connection status for a tunnel."""
        try:
            result = await self._request(
                "GET", f"accounts/{account_id}/cfd_tunnel/{tunnel_id}/connections"
            )
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch tunnel connections: %s", err)
            return []

    async def get_analytics(self, zone_id: str) -> dict[str, Any]:
        """Get traffic analytics via GraphQL API."""
        now = datetime.now(UTC)
        yesterday = now - timedelta(hours=23)
        yesterday_date_str = yesterday.strftime("%Y-%m-%d")

        query = f"""
        query {{
          viewer {{
            zones(filter: {{ zoneTag: "{zone_id}" }}) {{
              httpRequests1dGroups(limit: 1, filter: {{ date_geq: "{yesterday_date_str}" }}, orderBy: [date_DESC]) {{
                dimensions {{ date }}
                sum {{
                  requests
                  bytes
                  cachedRequests
                  cachedBytes
                  threats
                }}
                uniq {{
                  uniques
                }}
              }}
            }}
          }}
        }}
        """

        for attempt in range(2):
            try:
                async with self.session.post(
                    GRAPHQL_URL,
                    headers=self._headers,
                    json={"query": query},
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as response:
                    if response.status != 200:
                        _LOGGER.warning(
                            "GraphQL analytics request failed with status %s",
                            response.status,
                        )
                        return {}

                    result = await response.json()
                    if result.get("errors"):
                        _LOGGER.warning(
                            "Cloudflare GraphQL analytics reported errors: %s",
                            result["errors"],
                        )
                        return {}

                    data_node = result.get("data")
                    if not data_node:
                        return {}

                    viewer_node = data_node.get("viewer")
                    if not viewer_node:
                        return {}

                    zones = viewer_node.get("zones", [])
                    if zones and zones[0].get("httpRequests1dGroups"):
                        group = zones[0]["httpRequests1dGroups"][0]
                        combined = {}
                        combined.update(group.get("sum", {}))
                        combined.update(group.get("uniq", {}))
                        return combined
                    return {}
            except (
                aiohttp.ClientOSError,
                aiohttp.ServerDisconnectedError,
                BrokenPipeError,
            ) as err:
                if attempt == 0:
                    _LOGGER.debug(
                        "Retrying GraphQL analytics fetch after stale socket error: %s",
                        err,
                    )
                    continue
                _LOGGER.debug("GraphQL analytics fetch failed: %s", err)
            except (CloudflareError, aiohttp.ClientError) as err:
                _LOGGER.warning("GraphQL analytics fetch failed: %s", err)
                break

        return {}

    async def get_health_checks(self, zone_id: str) -> list[dict[str, Any]]:
        """Get health checks for a specific zone."""
        try:
            result = await self._request("GET", f"zones/{zone_id}/health_checks")
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch health checks: %s", err)
            return []

    async def get_workers(self, account_id: str) -> list[dict[str, Any]]:
        """Get all Workers for an account."""
        result = await self._request("GET", f"accounts/{account_id}/workers/services")
        return result.get("result", [])

    async def get_turnstile_widgets(self, account_id: str) -> list[dict[str, Any]]:
        """Get all Turnstile widgets for an account."""
        try:
            result = await self._request(
                "GET", f"accounts/{account_id}/turnstile/widgets"
            )
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch Turnstile widgets: %s", err)
            return []

    async def get_access_apps(self, account_id: str) -> list[dict[str, Any]]:
        """Get all Access applications for an account."""
        try:
            result = await self._request("GET", f"accounts/{account_id}/access/apps")
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch Access apps: %s", err)
            return []

    async def get_pages_projects(self, account_id: str) -> list[dict[str, Any]]:
        """Get all Cloudflare Pages projects for an account."""
        try:
            result = await self._request("GET", f"accounts/{account_id}/pages/projects")
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch Pages projects: %s", err)
            return []

    async def get_ai_gateways(self, account_id: str) -> list[dict[str, Any]]:
        """Get all Cloudflare AI Gateways for an account."""
        try:
            result = await self._request(
                "GET", f"accounts/{account_id}/ai-gateway/gateways"
            )
            res = result.get("result", [])
            return res if isinstance(res, list) else []
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch AI Gateways: %s", err)
            return []

    async def get_mcp_portals(self, account_id: str) -> list[dict[str, Any]]:
        """Get all Zero Trust MCP Server Portals for an account."""
        try:
            result = await self._request(
                "GET", f"accounts/{account_id}/access/ai-controls/mcp/portals"
            )
            res = result.get("result", [])
            return res if isinstance(res, list) else []
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch Zero Trust MCP portals: %s", err)
            return []

    async def create_dns_record(self, zone_id: str, record_data: dict[str, Any]) -> Any:
        """Create a new DNS record in a zone."""
        result = await self._request(
            "POST", f"zones/{zone_id}/dns_records", json_data=record_data
        )
        return result.get("result", {})

    async def get_page_rules(self, zone_id: str) -> list[dict[str, Any]]:
        """Get all page rules for a zone."""
        result = await self._request("GET", f"zones/{zone_id}/pagerules")
        return result.get("result", [])

    async def update_page_rule(
        self, zone_id: str, rule_id: str, rule_data: dict[str, Any]
    ) -> Any:
        """Update a specific page rule."""
        result = await self._request(
            "PUT", f"zones/{zone_id}/pagerules/{rule_id}", json_data=rule_data
        )
        return result.get("result", {})

    async def get_firewall_events(self, zone_id: str) -> list[dict[str, Any]]:
        """Get recent firewall/security events via GraphQL."""
        now = datetime.now(UTC)
        yesterday = now - timedelta(hours=23)
        yesterday_datetime_str = yesterday.strftime("%Y-%m-%dT%H:%M:%SZ")

        query = f"""
        query {{
          viewer {{
            zones(filter: {{ zoneTag: "{zone_id}" }}) {{
              firewallEventsAdaptive(limit: 5, filter: {{ datetime_geq: "{yesterday_datetime_str}" }}, orderBy: [datetime_DESC]) {{
                action
                clientIP
                clientCountryName
                ruleId
                datetime
              }}
            }}
          }}
        }}
        """

        for attempt in range(2):
            try:
                async with self.session.post(
                    GRAPHQL_URL,
                    headers=self._headers,
                    json={"query": query},
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as response:
                    if response.status != 200:
                        _LOGGER.warning(
                            "GraphQL firewall events request failed with status %s",
                            response.status,
                        )
                        return []

                    result = await response.json()
                    if result.get("errors"):
                        _LOGGER.warning(
                            "Cloudflare GraphQL firewall events reported errors: %s",
                            result["errors"],
                        )
                        return []

                    data_node = result.get("data")
                    if not data_node:
                        return []

                    viewer_node = data_node.get("viewer")
                    if not viewer_node:
                        return []

                    zones = viewer_node.get("zones", [])
                    if zones and zones[0].get("firewallEventsAdaptive"):
                        events = []
                        for ev in zones[0]["firewallEventsAdaptive"]:
                            events.append(
                                {
                                    "action": ev.get("action"),
                                    "ip": ev.get("clientIP"),
                                    "country": ev.get("clientCountryName"),
                                    "rule_id": ev.get("ruleId"),
                                    "datetime": ev.get("datetime"),
                                }
                            )
                        return events
                    return []
            except (
                aiohttp.ClientOSError,
                aiohttp.ServerDisconnectedError,
                BrokenPipeError,
            ) as err:
                if attempt == 0:
                    _LOGGER.debug(
                        "Retrying GraphQL firewall events fetch after stale socket error: %s",
                        err,
                    )
                    continue
                _LOGGER.debug("GraphQL firewall events fetch failed: %s", err)
            except (CloudflareError, aiohttp.ClientError) as err:
                _LOGGER.warning("GraphQL firewall events fetch failed: %s", err)
                break

        return []

    async def get_certificate_packs(self, zone_id: str) -> list[dict[str, Any]]:
        """Get SSL certificate packs for a specific zone."""
        try:
            result = await self._request(
                "GET", f"zones/{zone_id}/ssl/certificate_packs?status=all"
            )
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch certificate packs: %s", err)
            return []

    async def get_email_routing_rules(self, zone_id: str) -> list[dict[str, Any]]:
        """Get email routing rules for a specific zone."""
        try:
            result = await self._request("GET", f"zones/{zone_id}/email/routing/rules")
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch email routing rules: %s", err)
            return []

    async def update_email_routing_rule(
        self, zone_id: str, rule_id: str, rule_data: dict[str, Any]
    ) -> Any:
        """Update a specific email routing rule."""
        result = await self._request(
            "PUT", f"zones/{zone_id}/email/routing/rules/{rule_id}", json_data=rule_data
        )
        return result.get("result", {})

    async def get_gateway_rules(self, account_id: str) -> list[dict[str, Any]]:
        """Get Zero Trust gateway rules for an account."""
        try:
            result = await self._request("GET", f"accounts/{account_id}/gateway/rules")
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch Zero Trust gateway rules: %s", err)
            return []

    async def update_gateway_rule(
        self, account_id: str, rule_id: str, rule_data: dict[str, Any]
    ) -> Any:
        """Update a specific Zero Trust gateway rule."""
        result = await self._request(
            "PUT", f"accounts/{account_id}/gateway/rules/{rule_id}", json_data=rule_data
        )
        return result.get("result", {})

    async def get_load_balancer_pools(self, account_id: str) -> list[dict[str, Any]]:
        """Get Load Balancer pools for an account."""
        try:
            result = await self._request(
                "GET", f"accounts/{account_id}/load_balancers/pools"
            )
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch Load Balancer pools: %s", err)
            return []

    async def get_zone_rulesets(self, zone_id: str) -> list[dict[str, Any]]:
        """Get rulesets for a zone."""
        result = await self._request("GET", f"zones/{zone_id}/rulesets")
        return result.get("result", [])

    async def get_zone_ruleset_rules(
        self, zone_id: str, ruleset_id: str
    ) -> list[dict[str, Any]]:
        """Get rules in a specific ruleset for a zone."""
        try:
            result = await self._request(
                "GET", f"zones/{zone_id}/rulesets/{ruleset_id}"
            )
            return result.get("result", {}).get("rules", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch ruleset rules: %s", err)
            return []

    async def update_zone_ruleset_rule(
        self, zone_id: str, ruleset_id: str, rule_id: str, enabled: bool
    ) -> Any:
        """Update a specific rule in a zone ruleset."""
        # Cloudflare requires the full rule object (action, expression, ...)
        # on update; sending only "enabled" fails with 20015/20125.
        rules = await self.get_zone_ruleset_rules(zone_id, ruleset_id)
        existing = next((r for r in rules if r.get("id") == rule_id), None)
        if existing is None:
            raise CloudflareError(f"Rule {rule_id} not found in ruleset {ruleset_id}")
        payload = {
            k: v
            for k, v in existing.items()
            if k not in ("id", "version", "last_updated", "ref", "categories")
        }
        payload["enabled"] = enabled
        result = await self._request(
            "PATCH",
            f"zones/{zone_id}/rulesets/{ruleset_id}/rules/{rule_id}",
            json_data=payload,
        )
        return result.get("result", {})

    async def get_registrar_domains(self, account_id: str) -> list[dict[str, Any]]:
        """Get domains registered via Cloudflare Registrar."""
        result = await self._request("GET", f"accounts/{account_id}/registrar/domains")
        return result.get("result", [])

    async def get_images_stats(self, account_id: str) -> dict[str, Any]:
        """Get Cloudflare Images usage statistics."""
        try:
            result = await self._request(
                "GET", f"accounts/{account_id}/images/v1/stats"
            )
            return result.get("result", {})
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch Cloudflare Images stats: %s", err)
            return {}

    async def update_registrar_domain(
        self, account_id: str, domain_name: str, auto_renew: bool
    ) -> dict[str, Any]:
        """Update registrar domain auto-renew status."""
        result = await self._request(
            "PATCH",
            f"accounts/{account_id}/registrar/registrations/{domain_name}",
            json_data={"auto_renew": auto_renew},
        )
        return result.get("result", {})
