"""Cloudflare API Client."""

from __future__ import annotations

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

import aiohttp

from .const import API_URL, GRAPHQL_URL
from .exceptions import (
    CloudflareApiError,
    CloudflareAuthError,
    CloudflareConnectionError,
    CloudflareError,
)

_LOGGER = logging.getLogger(__name__)


class CloudflareApiClient:
    """Client for Cloudflare API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_token: str | None = None,
        email: str | None = None,
        api_key: str | None = None,
    ) -> None:
        """Initialize the client."""
        self.session = session
        self.api_token = api_token
        self.email = email
        self.api_key = api_key
        self._headers: dict[str, str] = {}

        if api_token:
            self._headers["Authorization"] = f"Bearer {api_token}"
        elif email and api_key:
            self._headers["X-Auth-Email"] = email
            self._headers["X-Auth-Key"] = api_key

        self._headers["Content-Type"] = "application/json"
        self.last_ratelimit: dict[str, Any] = {}

    async def _request(
        self, method: str, endpoint: str, json_data: dict | None = None
    ) -> dict[str, Any]:
        """Send an HTTP request to the API."""
        url = f"{API_URL}/{endpoint.lstrip('/')}"

        try:
            async with self.session.request(
                method, url, headers=self._headers, json=json_data
            ) as response:
                # Track rate limits
                if "Ratelimit" in response.headers:
                    rl = response.headers["Ratelimit"]
                    # Format: "default";r=50;t=30
                    try:
                        parts = rl.split(";")
                        for p in parts:
                            if p.startswith("r="):
                                self.last_ratelimit["remaining"] = int(p[2:])
                            elif p.startswith("t="):
                                self.last_ratelimit["reset"] = int(p[2:])
                    except ValueError, IndexError:
                        pass
                elif "X-Ratelimit-Remaining" in response.headers:
                    self.last_ratelimit["remaining"] = int(
                        response.headers["X-Ratelimit-Remaining"]
                    )
                    if "X-Ratelimit-Reset" in response.headers:
                        self.last_ratelimit["reset"] = int(
                            response.headers["X-Ratelimit-Reset"]
                        )

                if response.status == 401:
                    raise CloudflareAuthError(
                        "Unauthorized: Check your API token or key."
                    )
                if response.status == 403:
                    raise CloudflareAuthError("Forbidden: Insufficient permissions.")

                try:
                    result = await response.json()
                except (aiohttp.ContentTypeError, ValueError) as exc:
                    response.raise_for_status()
                    raise CloudflareApiError(
                        f"HTTP Error {response.status} with non-JSON response"
                    ) from exc

                if not result.get("success", False):
                    errors = result.get("errors", [])
                    error_msg = ", ".join(
                        [f"{e.get('message')} ({e.get('code')})" for e in errors]
                    )
                    raise CloudflareApiError(f"Cloudflare API error: {error_msg}")

                return result
        except aiohttp.ClientError as err:
            _LOGGER.error("Client error communicating with Cloudflare: %s", err)
            raise CloudflareConnectionError(f"Connection error: {err}") from err

    async def verify_auth(self) -> bool:
        """Verify authentication credentials."""
        if self.api_token:
            # Token verification endpoint
            try:
                result = await self._request("GET", "user/tokens/verify")
                return result.get("result", {}).get("status") == "active"
            except (CloudflareError, aiohttp.ClientError) as err:
                _LOGGER.error("Token verification failed: %s", err)
                return False
        elif self.email and self.api_key:
            # Fallback verification by fetching zones
            try:
                await self.get_zones()
                return True
            except (CloudflareError, aiohttp.ClientError) as err:
                _LOGGER.error("Legacy key verification failed: %s", err)
                return False
        return False

    async def get_token_info(self) -> dict[str, Any]:
        """Get information about the current API token."""
        if not self.api_token:
            return {}
        try:
            result = await self._request("GET", "user/tokens/verify")
            return result.get("result", {})
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.error("Failed to get token info: %s", err)
            return {}

    async def probe_permissions(
        self, zones: list[dict[str, Any]], accounts: list[dict[str, Any]]
    ) -> dict[str, bool]:
        """Probe various endpoints to detect actual permissions."""
        results = {
            "dns": False,
            "analytics": False,
            "settings": False,
            "security": False,
            "caching": False,
            "zt": False,
            "workers": False,
            "registrar": False,
        }

        if not zones and not accounts:
            return results

        # 1-5: Zone-level permissions (extract from first zone's metadata if available)
        if zones:
            zone = zones[0]
            perms = zone.get("permissions", [])
            results["dns"] = any(
                "dns_records:edit" in p or "dns_records:read" in p for p in perms
            )
            results["analytics"] = any("analytics:read" in p for p in perms)
            results["settings"] = any(
                "zone_settings:edit" in p or "zone_settings:read" in p for p in perms
            )
            results["security"] = any(
                "waf:edit" in p or "waf:read" in p or "pagerules:edit" in p
                for p in perms
            )
            results["caching"] = any(
                "cache_purge:edit" in p or "cache_purge:read" in p for p in perms
            )

        # 6-8: Account-level permissions (probe all accounts found in zones or direct access)
        account_ids = {a["id"] for a in accounts}
        for z in zones:
            if "account" in z and "id" in z["account"]:
                account_ids.add(z["account"]["id"])

        for acc_id in account_ids:
            # Zero Trust Probe
            if not results["zt"]:
                try:
                    await self.get_gateway_rules(acc_id)
                    results["zt"] = True
                except CloudflareError, aiohttp.ClientError, KeyError:
                    pass

            # Workers Probe
            if not results["workers"]:
                try:
                    await self.get_workers(acc_id)
                    results["workers"] = True
                except CloudflareError, aiohttp.ClientError, KeyError:
                    pass

            # Registrar Probe
            if not results["registrar"]:
                try:
                    await self.get_registrar_domains(acc_id)
                    results["registrar"] = True
                except CloudflareError, aiohttp.ClientError, KeyError:
                    pass

        return results

    async def get_zones(self) -> list[dict[str, Any]]:
        """Get all zones (domains) in the account."""
        result = await self._request("GET", "zones")
        return result.get("result", [])

    async def get_accounts(self) -> list[dict[str, Any]]:
        """Get all accounts the credentials have access to."""
        try:
            result = await self._request("GET", "accounts")
            return result.get("result", [])
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.debug("Failed to fetch accounts: %s", err)
            return []

    async def get_zone_settings(self, zone_id: str) -> list[dict[str, Any]]:
        """Get settings for a specific zone."""
        result = await self._request("GET", f"zones/{zone_id}/settings")
        return result.get("result", [])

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

        try:
            async with self.session.post(
                GRAPHQL_URL, headers=self._headers, json={"query": query}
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
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.warning("GraphQL analytics fetch failed: %s", err)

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

        try:
            async with self.session.post(
                GRAPHQL_URL, headers=self._headers, json={"query": query}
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
        except (CloudflareError, aiohttp.ClientError) as err:
            _LOGGER.warning("GraphQL firewall events fetch failed: %s", err)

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
