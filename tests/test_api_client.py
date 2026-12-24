"""Unit tests for CloudflareApiClient (api.py, api_part1.py, api_part2.py)."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import aiohttp
import pytest

from custom_components.cloudflare.api import CloudflareApiClient
from custom_components.cloudflare.exceptions import (
    CloudflareApiError,
    CloudflareAuthError,
    CloudflareConnectionError,
    CloudflareError,
)


def _make_response(
    status: int = 200,
    json_data: Any = None,
    headers: dict[str, str] | None = None,
    json_exc: Exception | None = None,
) -> MagicMock:
    resp = MagicMock()
    resp.status = status
    resp.headers = headers or {}
    resp.raise_for_status = MagicMock()
    if json_exc is not None:
        resp.json = AsyncMock(side_effect=json_exc)
    else:
        resp.json = AsyncMock(return_value=json_data)
    cm = MagicMock()
    cm.__aenter__ = AsyncMock(return_value=resp)
    cm.__aexit__ = AsyncMock(return_value=False)
    return cm


def _make_client(
    api_token: str | None = "tok",
    email: str | None = None,
    api_key: str | None = None,
) -> tuple[CloudflareApiClient, MagicMock]:
    session = MagicMock(spec=aiohttp.ClientSession)
    client = CloudflareApiClient(
        session, api_token=api_token, email=email, api_key=api_key
    )
    return client, session


def test_client_headers_variants() -> None:
    """Test Authorization vs legacy X-Auth headers initialization."""
    c_tok, _ = _make_client(api_token="secret")
    assert c_tok._headers["Authorization"] == "Bearer secret"

    c_leg, _ = _make_client(api_token=None, email="a@b.c", api_key="key123")
    assert c_leg._headers["X-Auth-Email"] == "a@b.c"
    assert c_leg._headers["X-Auth-Key"] == "key123"


@pytest.mark.asyncio
async def test_request_ratelimits_and_errors() -> None:
    """Test _request rate-limit parsing, auth errors, JSON errors, and retries."""
    client, session = _make_client()

    # Standard Ratelimit header + success
    session.request = MagicMock(
        return_value=_make_response(
            200,
            {"success": True, "result": {"ok": 1}},
            headers={"Ratelimit": '"default";r=42;t=15'},
        )
    )
    res = await client._request("GET", "/zones")
    assert res["result"] == {"ok": 1}
    assert client.last_ratelimit == {"remaining": 42, "reset": 15}

    # Malformed Ratelimit header is ignored gracefully
    session.request = MagicMock(
        return_value=_make_response(
            200,
            {"success": True, "result": {}},
            headers={"Ratelimit": "r=bad"},
        )
    )
    await client._request("GET", "zones")

    # Legacy X-Ratelimit headers
    session.request = MagicMock(
        return_value=_make_response(
            200,
            {"success": True, "result": {}},
            headers={"X-Ratelimit-Remaining": "99", "X-Ratelimit-Reset": "60"},
        )
    )
    await client._request("GET", "zones")
    assert client.last_ratelimit == {"remaining": 99, "reset": 60}

    # 401 and 403 -> CloudflareAuthError
    for code in (401, 403):
        session.request = MagicMock(return_value=_make_response(code))
        with pytest.raises(CloudflareAuthError):
            await client._request("GET", "zones")

    # Non-JSON response -> CloudflareApiError
    session.request = MagicMock(
        return_value=_make_response(500, json_exc=ValueError("not json"))
    )
    with pytest.raises(CloudflareApiError, match="non-JSON"):
        await client._request("GET", "zones")

    # success: False -> CloudflareApiError
    session.request = MagicMock(
        return_value=_make_response(
            200,
            {"success": False, "errors": [{"message": "Bad req", "code": 1001}]},
        )
    )
    with pytest.raises(CloudflareApiError, match="Bad req"):
        await client._request("GET", "zones")

    # Stale socket retry succeeds on second attempt
    session.request = MagicMock(
        side_effect=[
            aiohttp.ServerDisconnectedError(),
            _make_response(200, {"success": True, "result": [1]}),
        ]
    )
    assert (await client._request("GET", "zones"))["result"] == [1]

    # Persistent stale socket raises CloudflareConnectionError
    session.request = MagicMock(side_effect=BrokenPipeError("broken"))
    with pytest.raises(CloudflareConnectionError):
        await client._request("GET", "zones")

    # Generic ClientError raises CloudflareConnectionError
    session.request = MagicMock(side_effect=aiohttp.ClientError("timeout"))
    with pytest.raises(CloudflareConnectionError):
        await client._request("GET", "zones")


@pytest.mark.asyncio
async def test_verify_auth_token_info_and_probe() -> None:
    """Test verify_auth, get_token_info, and probe_permissions."""
    client, session = _make_client(api_token="tok")

    session.request = MagicMock(
        return_value=_make_response(
            200, {"success": True, "result": {"status": "active", "id": "t1"}}
        )
    )
    assert await client.verify_auth() is True
    assert (await client.get_token_info())["id"] == "t1"

    session.request = MagicMock(side_effect=CloudflareApiError("fail"))
    assert await client.verify_auth() is False
    assert await client.get_token_info() == {}

    # Legacy auth
    legacy, l_sess = _make_client(api_token=None, email="u@e.com", api_key="k")
    assert await legacy.get_token_info() == {}
    l_sess.request = MagicMock(
        return_value=_make_response(200, {"success": True, "result": []})
    )
    assert await legacy.verify_auth() is True
    l_sess.request = MagicMock(side_effect=CloudflareError("err"))
    assert await legacy.verify_auth() is False

    # No credentials
    none_client, _ = _make_client(api_token=None)
    assert await none_client.verify_auth() is False

    # probe_permissions empty
    assert all(v is False for v in (await client.probe_permissions([], [])).values())

    # probe_permissions full & failing probes
    zones = [
        {
            "id": "z1",
            "account": {"id": "acc1"},
            "permissions": [
                "#dns_records:edit",
                "#analytics:read",
                "#zone_settings:edit",
                "#waf:read",
                "#cache_purge:edit",
            ],
        }
    ]
    client.get_gateway_rules = AsyncMock(return_value=[])  # type: ignore[method-assign]
    client.get_workers = AsyncMock(side_effect=CloudflareError("no"))  # type: ignore[method-assign]
    client.get_registrar_domains = AsyncMock(return_value=[])  # type: ignore[method-assign]
    perms = await client.probe_permissions(zones, [{"id": "acc2"}])
    assert perms["dns"] is True
    assert perms["analytics"] is True
    assert perms["settings"] is True
    assert perms["security"] is True
    assert perms["caching"] is True
    assert perms["zt"] is True
    assert perms["workers"] is False
    assert perms["registrar"] is True


@pytest.mark.asyncio
async def test_api_part1_rest_and_error_fallbacks() -> None:
    """Test REST endpoints and error fallbacks in api_part1 and api_part2."""
    client, _ = _make_client()
    client._request = AsyncMock(return_value={"result": [{"id": "1"}]})  # type: ignore[method-assign]

    assert await client.get_zones() == [{"id": "1"}]
    assert await client.get_accounts() == [{"id": "1"}]
    assert await client.get_zone_settings("z1") == [{"id": "1"}]
    assert await client.get_dns_records("z1") == [{"id": "1"}]
    assert await client.get_tunnels("a1") == [{"id": "1"}]
    assert await client.get_tunnel_connections("a1", "t1") == [{"id": "1"}]
    assert await client.get_health_checks("z1") == [{"id": "1"}]
    assert await client.get_workers("a1") == [{"id": "1"}]
    assert await client.get_turnstile_widgets("a1") == [{"id": "1"}]
    assert await client.get_access_apps("a1") == [{"id": "1"}]
    assert await client.get_pages_projects("a1") == [{"id": "1"}]
    assert await client.get_ai_gateways("a1") == [{"id": "1"}]
    assert await client.get_mcp_portals("a1") == [{"id": "1"}]
    assert await client.get_page_rules("z1") == [{"id": "1"}]
    assert await client.get_certificate_packs("z1") == [{"id": "1"}]
    assert await client.get_email_routing_rules("z1") == [{"id": "1"}]
    assert await client.get_gateway_rules("a1") == [{"id": "1"}]
    assert await client.get_load_balancer_pools("a1") == [{"id": "1"}]
    assert await client.get_zone_rulesets("z1") == [{"id": "1"}]
    assert await client.get_registrar_domains("a1") == [{"id": "1"}]

    client._request = AsyncMock(return_value={"result": {"ok": True}})  # type: ignore[method-assign]
    assert await client.update_zone_setting("z1", "dev", "on") == {"ok": True}
    assert await client.update_dns_record("z1", "r1", {"a": 1}) == {"ok": True}
    assert await client.create_dns_record("z1", {"a": 1}) == {"ok": True}
    assert await client.purge_cache("z1", purge_everything=True) == {"ok": True}
    assert await client.purge_cache(
        "z1", purge_everything=False, files=["https://x"]
    ) == {"ok": True}
    assert await client.update_page_rule("z1", "r1", {}) == {"ok": True}
    assert await client.update_email_routing_rule("z1", "r1", {}) == {"ok": True}
    assert await client.update_gateway_rule("a1", "r1", {}) == {"ok": True}
    assert await client.get_images_stats("a1") == {"ok": True}
    assert await client.update_registrar_domain("a1", "ex.com", True) == {"ok": True}

    # Ruleset rules & update_zone_ruleset_rule
    client._request = AsyncMock(  # type: ignore[method-assign]
        return_value={
            "result": {
                "rules": [
                    {
                        "id": "rule1",
                        "version": "1",
                        "action": "block",
                        "expression": "true",
                        "enabled": False,
                    }
                ]
            }
        }
    )
    rules = await client.get_zone_ruleset_rules("z1", "rs1")
    assert len(rules) == 1
    await client.update_zone_ruleset_rule("z1", "rs1", "rule1", True)
    patch_call = client._request.call_args_list[-1]
    assert patch_call.args[0] == "PATCH"
    assert "version" not in patch_call.kwargs["json_data"]
    assert patch_call.kwargs["json_data"]["enabled"] is True

    with pytest.raises(CloudflareError, match="not found"):
        await client.update_zone_ruleset_rule("z1", "rs1", "missing", True)

    # Error fallbacks returning [] or {}
    client._request = AsyncMock(side_effect=CloudflareError("boom"))  # type: ignore[method-assign]
    assert await client.get_accounts() == []
    assert await client.get_tunnel_connections("a1", "t1") == []
    assert await client.get_health_checks("z1") == []
    assert await client.get_turnstile_widgets("a1") == []
    assert await client.get_access_apps("a1") == []
    assert await client.get_pages_projects("a1") == []
    assert await client.get_ai_gateways("a1") == []
    assert await client.get_mcp_portals("a1") == []
    assert await client.get_certificate_packs("z1") == []
    assert await client.get_email_routing_rules("z1") == []
    assert await client.get_gateway_rules("a1") == []
    assert await client.get_load_balancer_pools("a1") == []
    assert await client.get_zone_ruleset_rules("z1", "rs1") == []
    assert await client.get_images_stats("a1") == {}


@pytest.mark.asyncio
async def test_api_part1_graphql_analytics_and_firewall() -> None:
    """Test GraphQL get_analytics and get_firewall_events paths."""
    client, session = _make_client()

    # Analytics success
    gql_ok = {
        "data": {
            "viewer": {
                "zones": [
                    {
                        "httpRequests1dGroups": [
                            {
                                "sum": {"requests": 100, "bytes": 200},
                                "uniq": {"uniques": 12},
                            }
                        ]
                    }
                ]
            }
        }
    }
    session.post = MagicMock(return_value=_make_response(200, gql_ok))
    assert await client.get_analytics("z1") == {
        "requests": 100,
        "bytes": 200,
        "uniques": 12,
    }

    # Non-200 / errors / empty viewer
    session.post = MagicMock(return_value=_make_response(500))
    assert await client.get_analytics("z1") == {}
    session.post = MagicMock(return_value=_make_response(200, {"errors": ["bad"]}))
    assert await client.get_analytics("z1") == {}
    session.post = MagicMock(return_value=_make_response(200, {"data": None}))
    assert await client.get_analytics("z1") == {}
    session.post = MagicMock(
        return_value=_make_response(200, {"data": {"viewer": {"zones": []}}})
    )
    assert await client.get_analytics("z1") == {}

    # Retry on stale socket then succeed; ClientError returns {}
    session.post = MagicMock(
        side_effect=[aiohttp.ClientOSError("reset"), _make_response(200, gql_ok)]
    )
    assert (await client.get_analytics("z1"))["requests"] == 100
    session.post = MagicMock(side_effect=aiohttp.ClientError("fail"))
    assert await client.get_analytics("z1") == {}

    # Firewall events success
    fw_ok = {
        "data": {
            "viewer": {
                "zones": [
                    {
                        "firewallEventsAdaptive": [
                            {
                                "action": "block",
                                "clientIP": "1.2.3.4",
                                "clientCountryName": "DE",
                                "ruleId": "r1",
                                "datetime": "2026-01-01T00:00:00Z",
                            }
                        ]
                    }
                ]
            }
        }
    }
    session.post = MagicMock(return_value=_make_response(200, fw_ok))
    events = await client.get_firewall_events("z1")
    assert events == [
        {
            "action": "block",
            "ip": "1.2.3.4",
            "country": "DE",
            "rule_id": "r1",
            "datetime": "2026-01-01T00:00:00Z",
        }
    ]

    session.post = MagicMock(return_value=_make_response(502))
    assert await client.get_firewall_events("z1") == []
    session.post = MagicMock(return_value=_make_response(200, {"errors": ["err"]}))
    assert await client.get_firewall_events("z1") == []
    session.post = MagicMock(return_value=_make_response(200, {"data": {}}))
    assert await client.get_firewall_events("z1") == []
    session.post = MagicMock(
        side_effect=[aiohttp.ServerDisconnectedError(), _make_response(200, fw_ok)]
    )
    assert len(await client.get_firewall_events("z1")) == 1
    session.post = MagicMock(side_effect=aiohttp.ClientError("net"))
    assert await client.get_firewall_events("z1") == []
