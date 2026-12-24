"""Unit tests for CloudflareAdvancedCoordinator."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.cloudflare.coordinator import CloudflareAdvancedCoordinator
from custom_components.cloudflare.exceptions import CloudflareError


class _MockUpdateFailed(Exception):
    pass


def _make_ip_resp(
    status: int = 200,
    content_type: str = "application/json",
    json_data: dict[str, Any] | None = None,
    text_data: str = "",
) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.headers = {"Content-Type": content_type}
    resp.json = AsyncMock(return_value=json_data or {})
    resp.text = AsyncMock(return_value=text_data)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def _make_coordinator(
    hass: MagicMock, enable_ddns: bool = True, ddns_records: list[str] | None = None
) -> tuple[CloudflareAdvancedCoordinator, MagicMock]:
    entry = MagicMock()
    entry.entry_id = "entry_1"
    entry.data = {
        "api_token": "tok",
        "zones": ["z1"],
        "enable_ddns": enable_ddns,
        "records": ddns_records or ["rec_a"],
    }
    entry.options = {}
    session = MagicMock(spec=aiohttp.ClientSession)
    with patch(
        "custom_components.cloudflare.coordinator.async_get_clientsession",
        return_value=session,
    ):
        coord = CloudflareAdvancedCoordinator(hass, entry)
    return coord, session


@pytest.mark.asyncio
async def test_coordinator_full_update_and_ddns(hass: MagicMock) -> None:
    """Test _async_update_data fetches zones, account resources, and updates DDNS."""
    coord, session = _make_coordinator(hass, enable_ddns=True, ddns_records=["rec_a"])

    # First IP service fails, second plain-text IPv4 succeeds
    session.get = MagicMock(
        side_effect=[
            aiohttp.ClientError("ipify down"),
            _make_ip_resp(200, "text/plain", text_data="203.0.113.42\n"),
        ]
    )

    coord.client.last_ratelimit = {"remaining": 100, "reset": 30}
    coord.client.get_zones = AsyncMock(
        return_value=[
            {"id": "z1", "name": "example.com", "account": {"id": "acc1"}},
            {"id": "z_ignored", "name": "other.com", "account": {"id": "acc1"}},
        ]
    )
    coord.client.get_accounts = AsyncMock(return_value=[])
    coord.client.get_zone_settings = AsyncMock(
        return_value=[{"id": "dev", "value": "off"}]
    )
    coord.client.get_dns_records = AsyncMock(
        return_value=[
            {
                "id": "rec_a",
                "name": "home.example.com",
                "type": "A",
                "content": "198.51.100.1",
                "proxied": True,
                "ttl": 120,
            }
        ]
    )
    coord.client.update_dns_record = AsyncMock(return_value={})
    coord.client.get_analytics = AsyncMock(return_value={"requests": 50})
    coord.client.get_health_checks = AsyncMock(return_value=[{"id": "hc1"}])
    coord.client.get_page_rules = AsyncMock(return_value=[{"id": "pr1"}])
    coord.client.get_firewall_events = AsyncMock(return_value=[{"action": "block"}])
    coord.client.get_certificate_packs = AsyncMock(return_value=[{"id": "cp1"}])
    coord.client.get_email_routing_rules = AsyncMock(return_value=[{"id": "er1"}])
    coord.client.get_zone_rulesets = AsyncMock(
        return_value=[
            {"id": "rs_waf", "phase": "http_request_firewall_custom"},
            {"id": "rs_cache", "phase": "http_request_cache_settings"},
        ]
    )
    coord.client.get_zone_ruleset_rules = AsyncMock(
        side_effect=[[{"id": "w1"}], [{"id": "c1"}]]
    )
    coord.client.get_tunnels = AsyncMock(return_value=[{"id": "t1", "name": "tun"}])
    coord.client.get_tunnel_connections = AsyncMock(
        return_value=[{"version": "2026.1"}]
    )
    coord.client.get_workers = AsyncMock(return_value=[{"id": "wk1"}])
    coord.client.get_turnstile_widgets = AsyncMock(return_value=[{"sitekey": "sk1"}])
    coord.client.get_access_apps = AsyncMock(return_value=[{"id": "app1"}])
    coord.client.get_pages_projects = AsyncMock(return_value=[{"name": "web"}])
    coord.client.get_gateway_rules = AsyncMock(return_value=[{"id": "gw1"}])
    coord.client.get_load_balancer_pools = AsyncMock(return_value=[{"id": "lb1"}])
    coord.client.get_registrar_domains = AsyncMock(
        return_value=[{"name": "example.com"}]
    )
    coord.client.get_images_stats = AsyncMock(side_effect=CloudflareError("no images"))
    coord.client.get_ai_gateways = AsyncMock(return_value=[{"id": "ai1"}])
    coord.client.get_mcp_portals = AsyncMock(return_value=[{"id": "mcp1"}])

    data = await coord._async_update_data()

    assert data["public_ip"] == "203.0.113.42"
    assert data["account_id"] == "acc1"
    assert "z1" in data["zones"]
    assert "z_ignored" not in data["zones"]
    assert data["zones"]["z1"]["waf_rules"] == [{"id": "w1"}]
    assert data["zones"]["z1"]["cache_rules"] == [{"id": "c1"}]
    assert data["zones"]["z1"]["custom_ruleset_id"] == "rs_waf"
    assert data["zones"]["z1"]["cache_ruleset_id"] == "rs_cache"
    assert data["images_stats"] == {}
    assert data["ai_gateways"] == [{"id": "ai1"}]
    assert data["mcp_portals"] == [{"id": "mcp1"}]
    assert data["tunnels"][0]["connections"] == [{"version": "2026.1"}]
    assert data["ratelimit"] == {"remaining": 100, "reset": 30}
    coord.client.update_dns_record.assert_awaited_once()


@pytest.mark.asyncio
async def test_coordinator_json_ip_and_errors(hass: MagicMock) -> None:
    """Test JSON public IP fetch, DDNS update error resilience, and UpdateFailed."""
    coord, session = _make_coordinator(hass, enable_ddns=True, ddns_records=["rec_a"])

    session.get = MagicMock(
        return_value=_make_ip_resp(
            200, "application/json", json_data={"ip": "198.51.100.77"}
        )
    )
    coord.client.get_zones = AsyncMock(
        return_value=[{"id": "z1", "name": "example.com", "account": {"id": "acc1"}}]
    )
    coord.client.get_accounts = AsyncMock(side_effect=CloudflareError("denied"))
    coord.client.get_zone_settings = AsyncMock(side_effect=CloudflareError("s"))
    coord.client.get_dns_records = AsyncMock(
        return_value=[
            {
                "id": "rec_a",
                "name": "a.example.com",
                "type": "A",
                "content": "198.51.100.1",
            }
        ]
    )
    coord.client.update_dns_record = AsyncMock(side_effect=CloudflareError("dns err"))
    coord.client.get_analytics = AsyncMock(return_value={})
    coord.client.get_health_checks = AsyncMock(return_value=[])
    coord.client.get_page_rules = AsyncMock(return_value=[])
    coord.client.get_firewall_events = AsyncMock(return_value=[])
    coord.client.get_certificate_packs = AsyncMock(return_value=[])
    coord.client.get_email_routing_rules = AsyncMock(return_value=[])
    coord.client.get_zone_rulesets = AsyncMock(return_value=[])
    coord.client.get_tunnels = AsyncMock(return_value=[])
    coord.client.get_workers = AsyncMock(return_value=[])
    coord.client.get_turnstile_widgets = AsyncMock(return_value=[])
    coord.client.get_access_apps = AsyncMock(return_value=[])
    coord.client.get_pages_projects = AsyncMock(return_value=[])
    coord.client.get_gateway_rules = AsyncMock(return_value=[])
    coord.client.get_load_balancer_pools = AsyncMock(return_value=[])
    coord.client.get_registrar_domains = AsyncMock(return_value=[])
    coord.client.get_images_stats = AsyncMock(return_value={})
    coord.client.get_ai_gateways = AsyncMock(return_value=[])
    coord.client.get_mcp_portals = AsyncMock(return_value=[])

    data = await coord._async_update_data()
    assert data["public_ip"] == "198.51.100.77"
    assert data["zones"]["z1"]["settings"] == []

    # Outer failure raises UpdateFailed
    coord.client.get_zones = AsyncMock(side_effect=CloudflareError("fatal"))
    with (
        patch(
            "custom_components.cloudflare.coordinator.UpdateFailed",
            _MockUpdateFailed,
        ),
        pytest.raises(_MockUpdateFailed),
    ):
        await coord._async_update_data()
