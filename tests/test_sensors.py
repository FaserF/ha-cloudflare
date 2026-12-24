"""Unit tests for sensor, sensor_pages, sensor_pages_account, sensor_pages_extra, ai_sensors."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock

import pytest

from custom_components.cloudflare import (
    ai_sensors,
    sensor,
    sensor_pages,
    sensor_pages_account,
    sensor_pages_extra,
)


def _coord_with_data(data: dict) -> MagicMock:
    coord = MagicMock()
    coord.data = data
    coord.config_entry = MagicMock(entry_id="entry_1")
    return coord


@pytest.mark.asyncio
async def test_sensor_platform_setup_and_core_sensors(monkeypatch) -> None:
    """Test sensor.async_setup_entry and core analytics/worker/turnstile/firewall sensors."""
    for mod in (
        sensor,
        sensor_pages,
        sensor_pages_account,
        sensor_pages_extra,
        ai_sensors,
    ):
        monkeypatch.setattr(mod, "DeviceInfo", dict)

    coord = _coord_with_data(
        {
            "account_id": "acc_1",
            "zones": {
                "z1": {
                    "info": {"name": "example.com", "account": {"id": "acc_1"}},
                    "analytics": {
                        "requests": 1200,
                        "bytes": 2 * 1024**3,
                        "cachedBytes": 1 * 1024**3,
                        "threats": 5,
                        "uniques": 300,
                    },
                    "firewall_events": [
                        {
                            "action": "block",
                            "ip": "1.2.3.4",
                            "country": "DE",
                            "rule_id": "r1",
                            "datetime": "2026-01-01T00:00:00Z",
                        }
                    ],
                    "cert_packs": [
                        {"certificates": [{"expires_on": "2027-05-01T00:00:00Z"}]}
                    ],
                }
            },
            "workers": [{"id": "wk_1"}],
            "turnstile_widgets": [
                {"sitekey": "sk_1", "name": "Login", "mode": "managed"}
            ],
            "pages_projects": [
                {
                    "name": "docs-site",
                    "latest_deployment": {
                        "id": "dep_1",
                        "url": "https://abc123.docs-site.pages.dev",
                        "environment": "production",
                        "created_on": "2026-10-01T12:00:00Z",
                        "latest_stage": {"name": "deploy", "status": "success"},
                        "deployment_trigger": {
                            "type": "github:push",
                            "metadata": {
                                "branch": "main",
                                "commit_hash": "1234567890abcdef",
                                "commit_message": "feat: update",
                                "repo_name": "docs",
                                "repo_owner": "FaserF",
                                "pr_id": 42,
                            },
                        },
                    },
                }
            ],
            "registrar_domains": [
                {
                    "name": "example.com",
                    "registry_expires_at": "2028-01-01T00:00:00Z",
                    "auto_renew": True,
                    "status": "active",
                    "privacy": True,
                    "registry_created_at": "2020-01-01T00:00:00Z",
                }
            ],
            "images_stats": {"count": {"current": 10, "allowed": 5000}},
            "ratelimit": {"remaining": 1190, "reset": 299},
            "tunnels": [{"id": "tun_1", "name": "home", "status": "healthy"}],
            "ai_gateways": [
                {
                    "id": "gw_1",
                    "collect_logs": True,
                    "cache_ttl": 60,
                    "rate_limiting_interval": 60,
                    "rate_limiting_limit": 100,
                }
            ],
            "mcp_portals": [
                {
                    "id": "mcp_1",
                    "name": "Main Portal",
                    "status": "ready",
                    "hostname": "mcp.example.com",
                    "servers": ["s1", "s2"],
                }
            ],
        }
    )
    entry = MagicMock(runtime_data=coord)
    added: list = []
    await sensor.async_setup_entry(MagicMock(), entry, added.extend)
    assert len(added) == 26

    # Analytics
    req_s = next(
        e for e in added if getattr(e, "_attr_unique_id", "") == "z1_analytics_requests"
    )
    bytes_s = next(
        e for e in added if getattr(e, "_attr_unique_id", "") == "z1_analytics_bytes"
    )
    assert req_s.native_value == 1200
    assert bytes_s.native_value == 2.0
    assert "acc_1/example.com" in req_s.device_info["configuration_url"]

    # Worker & Turnstile
    wk_s = next(e for e in added if isinstance(e, sensor.CloudflareWorkerSensor))
    assert wk_s.native_value == "Active"
    assert wk_s.device_info["name"] == "Cloudflare Account Resources"
    coord.data["workers"] = []
    assert wk_s.native_value == "Unknown"

    ts_s = next(e for e in added if isinstance(e, sensor.CloudflareTurnstileSensor))
    assert ts_s.native_value == "managed"
    assert ts_s.device_info["name"] == "Cloudflare Account Resources"
    coord.data["turnstile_widgets"] = []
    assert ts_s.native_value is None

    # Firewall event
    fw_s = next(e for e in added if isinstance(e, sensor.CloudflareFirewallEventSensor))
    assert fw_s.native_value == "block"
    assert fw_s.extra_state_attributes["country"] == "DE"
    assert "acc_1/example.com" in fw_s.device_info["configuration_url"]
    coord.data["zones"]["z1"]["firewall_events"] = []
    assert fw_s.native_value == "No recent events"
    assert fw_s.extra_state_attributes == {}


def test_pages_extra_account_and_ai_sensors(monkeypatch) -> None:
    """Test Pages, Certificate, Registrar, Images, Ratelimit, CacheRatio, AI & MCP sensors."""
    for mod in (
        sensor,
        sensor_pages,
        sensor_pages_account,
        sensor_pages_extra,
        ai_sensors,
    ):
        monkeypatch.setattr(mod, "DeviceInfo", dict)
    monkeypatch.setattr(
        sensor_pages.CoordinatorEntity,
        "available",
        property(lambda self: True),
        raising=False,
    )

    coord = _coord_with_data(
        {
            "account_id": "acc_1",
            "zones": {
                "z1": {
                    "info": {"name": "example.com", "account": {"id": "acc_1"}},
                    "analytics": {"bytes": 0, "cachedBytes": 0},
                    "firewall_events": [{"action": "log"}],
                    "cert_packs": [
                        {"expires_on": "invalid-date"},
                        {
                            "certificates": [
                                {"expires_on": "2028-01-01T00:00:00Z"},
                                {"expires_on": "2027-02-01T00:00:00Z"},
                            ]
                        },
                        {"expires_on": "2026-12-31T00:00:00Z"},
                    ],
                }
            },
            "pages_projects": [
                {
                    "name": "docs-site",
                    "latest_deployment": {
                        "id": "dep_1",
                        "url": "https://abc123.docs-site.pages.dev",
                        "environment": "preview",
                        "created_on": "2026-10-01T12:00:00Z",
                        "latest_stage": {"name": "build", "status": "active"},
                        "deployment_trigger": {
                            "type": "ad_hoc",
                            "metadata": {
                                "branch": "feat",
                                "commit_hash": "abcdef123456",
                                "commit_message": "wip",
                                "repo_name": "docs",
                                "repo_owner": "FaserF",
                                "pr_id": 7,
                            },
                        },
                    },
                }
            ],
            "registrar_domains": [
                {
                    "name": "example.com",
                    "registry_expires_at": "2028-06-01T00:00:00Z",
                    "auto_renew": False,
                }
            ],
            "images_stats": {"count": {"current": 5, "allowed": 100}},
            "ratelimit": {"remaining": 500, "reset": 120},
            "tunnels": [{"id": "t1", "name": "tun", "status": "degraded"}],
            "ai_gateways": [{"id": "gw_min"}],
            "mcp_portals": [{"id": "mcp_1", "name": "P1", "sync_status": "synced"}],
        }
    )

    # Pages sensors
    p_status = sensor_pages.CloudflarePagesStatusSensor(coord, "docs-site")
    p_time = sensor_pages.CloudflarePagesLastDeployedSensor(coord, "docs-site")
    p_branch = sensor_pages.CloudflarePagesBranchSensor(coord, "docs-site")
    p_url = sensor_pages.CloudflarePagesUrlSensor(coord, "docs-site")
    p_stage = sensor_pages_extra.CloudflarePagesDeploymentStageSensor(
        coord, "docs-site"
    )
    p_env = sensor_pages_extra.CloudflarePagesEnvironmentSensor(coord, "docs-site")
    p_trig = sensor_pages_extra.CloudflarePagesTriggerTypeSensor(coord, "docs-site")
    p_hash = sensor_pages_extra.CloudflarePagesCommitHashSensor(coord, "docs-site")

    assert p_status.available is True
    assert p_status.native_value == "active"
    assert p_time.native_value == datetime(2026, 10, 1, 12, 0, tzinfo=UTC)
    assert p_branch.native_value == "feat"
    assert p_url.native_value == "abc123"
    assert p_url.extra_state_attributes == {"url": "https://abc123.docs-site.pages.dev"}
    assert p_stage.native_value == "build"
    assert p_env.native_value == "preview"
    assert p_trig.native_value == "ad_hoc"
    assert p_hash.native_value == "abcdef1"
    assert p_hash.extra_state_attributes["pr_id"] == 7
    assert "acc_1/pages/view/docs-site" in p_status.device_info["configuration_url"]

    # Missing deployment / invalid date
    coord.data["pages_projects"][0]["latest_deployment"]["created_on"] = "bad"
    assert p_time.native_value is None
    coord.data["pages_projects"][0]["latest_deployment"] = None
    assert p_status.native_value is None
    assert p_time.native_value is None
    assert p_branch.native_value is None
    assert p_url.native_value is None
    assert p_url.extra_state_attributes == {}
    assert p_stage.native_value is None
    assert p_env.native_value is None
    assert p_trig.native_value is None
    assert p_hash.native_value is None
    assert p_hash.extra_state_attributes == {}
    coord.data = {}
    assert p_status.available is False
    assert p_status.device_info["configuration_url"] == "https://dash.cloudflare.com"

    # Certificate, Registrar, Images, Ratelimit, CacheRatio, TopThreat, Tunnel
    coord.data = {
        "account_id": "acc_1",
        "zones": {
            "z1": {
                "info": {"name": "example.com", "account": {"id": "acc_1"}},
                "analytics": {"bytes": 0, "cachedBytes": 0},
                "firewall_events": [{"action": "log"}],
                "cert_packs": [
                    {"expires_on": "invalid-date"},
                    {"certificates": [{"expires_on": "2027-02-01T00:00:00Z"}]},
                    {"expires_on": "2026-12-31T00:00:00Z"},
                ],
            }
        },
        "registrar_domains": [
            {
                "name": "example.com",
                "registry_expires_at": "2028-06-01T00:00:00Z",
                "auto_renew": False,
            }
        ],
        "images_stats": {"count": {"current": 5, "allowed": 100}},
        "ratelimit": {"remaining": 500, "reset": 120},
        "tunnels": [{"id": "t1", "name": "tun", "status": "degraded"}],
        "ai_gateways": [{"id": "gw_min"}],
        "mcp_portals": [{"id": "mcp_1", "name": "P1", "sync_status": "synced"}],
    }
    cert_s = sensor_pages_extra.CloudflareCertificateSensor(coord, "z1", "example.com")
    assert cert_s.native_value == datetime(2026, 12, 31, 0, 0, tzinfo=UTC)
    assert "acc_1/example.com" in cert_s.device_info["configuration_url"]

    reg_s = sensor_pages_extra.CloudflareRegistrarDomainSensor(
        coord, {"name": "example.com"}
    )
    assert reg_s.native_value == datetime(2028, 6, 1, 0, 0, tzinfo=UTC)
    assert reg_s.extra_state_attributes["auto_renew"] is False
    assert "acc_1" in reg_s.device_info["configuration_url"]
    coord.data["registrar_domains"] = [
        {"name": "example.com", "registry_expires_at": "bad"}
    ]
    assert reg_s.native_value is None
    coord.data["registrar_domains"] = []
    assert reg_s.native_value is None
    assert reg_s.extra_state_attributes == {}

    img_s = sensor_pages_account.CloudflareImagesSensor(coord, "current")
    assert img_s.native_value == 5
    assert "acc_1" in img_s.device_info["configuration_url"]

    rl_rem = sensor_pages_account.CloudflareRatelimitSensor(coord, "remaining")
    rl_rst = sensor_pages_account.CloudflareRatelimitSensor(coord, "reset")
    assert rl_rem.native_value == 500
    assert rl_rst.native_value == 120
    assert rl_rem.device_info["name"] == "Cloudflare Account Resources"

    cr_s = sensor_pages_account.CloudflareCacheRatioSensor(coord, "z1", "example.com")
    assert cr_s.native_value == 0.0
    assert cr_s.extra_state_attributes["total_bandwidth_mb"] == 0.0
    assert "acc_1/example.com" in cr_s.device_info["configuration_url"]

    tt_s = sensor_pages_account.CloudflareTopThreatCountrySensor(
        coord, "z1", "example.com"
    )
    assert tt_s.native_value == "No threats"
    assert "acc_1/example.com" in tt_s.device_info["configuration_url"]
    coord.data["zones"]["z1"]["firewall_events"] = []
    assert tt_s.native_value == "No threats"

    tun_s = sensor_pages_account.CloudflareTunnelSensor(
        coord, {"id": "t1", "name": "tun"}
    )
    assert tun_s.native_value == "degraded"
    assert "acc_1" in tun_s.device_info["configuration_url"]
    coord.data["tunnels"] = []
    assert tun_s.native_value is None

    # AI Gateway & MCP Portal
    ai_s = ai_sensors.CloudflareAIGatewaySensor(coord, {"id": "gw_min"})
    assert ai_s.native_value == "configured"
    assert ai_s.extra_state_attributes["gateway_id"] == "gw_min"
    assert "acc_1/ai/ai-gateway" in ai_s.device_info["configuration_url"]
    coord.data["ai_gateways"] = [{"id": "gw_min", "collect_logs": True}]
    assert ai_s.native_value == "active"
    coord.data["ai_gateways"] = []
    assert ai_s.native_value is None

    mcp_s = ai_sensors.CloudflareMCPPortalSensor(coord, {"id": "mcp_1", "name": "P1"})
    assert mcp_s.native_value == "synced"
    assert mcp_s.extra_state_attributes["portal_id"] == "mcp_1"
    assert "acc_1/access/ai-controls" in mcp_s.device_info["configuration_url"]
    coord.data["mcp_portals"] = []
    assert mcp_s.native_value is None
