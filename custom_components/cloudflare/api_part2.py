"""Extracted methods (part 2) for CloudflareApiClient."""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any

import aiohttp

from .const import API_URL
from .exceptions import (
    CloudflareApiError,
    CloudflareAuthError,
    CloudflareConnectionError,
    CloudflareError,
)

_LOGGER = logging.getLogger(__name__)


class _CloudflareApiClientPart2Mixin:
    """Mixin part 2 for CloudflareApiClient."""

    if TYPE_CHECKING:
        session: aiohttp.ClientSession
        api_token: str | None
        email: str | None
        api_key: str | None
        _headers: dict[str, str]
        last_ratelimit: dict[str, Any]

        async def get_gateway_rules(self, account_id: str) -> list[dict[str, Any]]: ...
        async def get_workers(self, account_id: str) -> list[dict[str, Any]]: ...
        async def get_registrar_domains(
            self, account_id: str
        ) -> list[dict[str, Any]]: ...

    async def _request(
        self, method: str, endpoint: str, json_data: dict | None = None
    ) -> dict[str, Any]:
        """Send an HTTP request to the API."""
        url = f"{API_URL}/{endpoint.lstrip('/')}"

        for attempt in range(2):
            try:
                async with self.session.request(
                    method,
                    url,
                    headers=self._headers,
                    json=json_data,
                    timeout=aiohttp.ClientTimeout(total=30),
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
                        except (ValueError, IndexError) as exc:
                            _LOGGER.debug(
                                "Ignoring malformed ratelimit header: %s", exc
                            )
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
                        raise CloudflareAuthError(
                            "Forbidden: Insufficient permissions."
                        )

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
            except (
                aiohttp.ClientOSError,
                aiohttp.ServerDisconnectedError,
                BrokenPipeError,
            ) as err:
                if attempt == 0:
                    _LOGGER.debug(
                        "Retrying Cloudflare request %s %s after stale socket error: %s",
                        method,
                        endpoint,
                        err,
                    )
                    continue
                _LOGGER.debug("Client error communicating with Cloudflare: %s", err)
                raise CloudflareConnectionError(f"Connection error: {err}") from err
            except aiohttp.ClientError as err:
                _LOGGER.error("Client error communicating with Cloudflare: %s", err)
                raise CloudflareConnectionError(f"Connection error: {err}") from err
        raise CloudflareConnectionError(f"Connection error requesting {endpoint}")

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
                except (CloudflareError, aiohttp.ClientError, KeyError) as exc:
                    _LOGGER.debug("Zero Trust probe failed for %s: %s", acc_id, exc)

            # Workers Probe
            if not results["workers"]:
                try:
                    await self.get_workers(acc_id)
                    results["workers"] = True
                except (CloudflareError, aiohttp.ClientError, KeyError) as exc:
                    _LOGGER.debug("Workers probe failed for %s: %s", acc_id, exc)

            # Registrar Probe
            if not results["registrar"]:
                try:
                    await self.get_registrar_domains(acc_id)
                    results["registrar"] = True
                except (CloudflareError, aiohttp.ClientError, KeyError) as exc:
                    _LOGGER.debug("Registrar probe failed for %s: %s", acc_id, exc)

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
