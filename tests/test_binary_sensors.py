"""Unit tests for binary_sensor platform."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from custom_components.cloudflare import binary_sensor


@pytest.mark.asyncio
async def test_binary_sensor_setup_and_entities(monkeypatch) -> None:
    """Test binary_sensor.async_setup_entry and all binary sensor classes."""
    monkeypatch.setattr(binary_sensor, "DeviceInfo", dict)
    coord = MagicMock()
    coord.config_entry = MagicMock(entry_id="entry_1")
    coord.data = {
        "account_id": "acc_1",
        "tunnels": [
            {
                "id": "tun_1",
                "name": "home-tunnel",
                "status": "healthy",
                "connections": [{"version": "2026.2.0"}],
            },
            {"id": "tun_2", "name": "down-tunnel", "status": "down", "connections": []},
        ],
        "zones": {
            "z1": {
                "info": {"name": "example.com", "account": {"id": "acc_1"}},
                "health_checks": [{"id": "hc_1", "name": "API", "status": "healthy"}],
                "dns_records": [
                    {
                        "id": "r1",
                        "type": "TXT",
                        "name": "_dmarc.example.com",
                        "content": "v=DMARC1; p=reject",
                    },
                    {
                        "id": "r2",
                        "type": "TXT",
                        "name": "s1._domainkey.example.com",
                        "content": "v=DKIM1;",
                    },
                    {
                        "id": "r3",
                        "type": "TXT",
                        "name": "example.com",
                        "content": "v=spf1 -all",
                    },
                ],
            }
        },
        "access_apps": [
            {"id": "app_1", "name": "Grafana", "active": True, "domain": "g.ex"}
        ],
        "load_balancer_pools": [
            {
                "id": "lb_1",
                "name": "Primary",
                "health": "healthy",
                "origins": [{"name": "o1"}],
                "enabled": True,
                "check_regions": ["WNAM"],
                "description": "main pool",
            },
            {"id": "lb_2", "name": "BoolPool", "health": False},
        ],
    }
    entry = MagicMock(runtime_data=coord)
    added: list = []
    await binary_sensor.async_setup_entry(MagicMock(), entry, added.extend)
    # 2 tunnels + 1 health check + 3 dns sec + 1 access app + 2 lb pools = 9
    assert len(added) == 9

    # Tunnel sensors
    t1, t2 = [
        e for e in added if isinstance(e, binary_sensor.CloudflareTunnelBinarySensor)
    ]
    assert t1.is_on is True
    assert t1.extra_state_attributes["connector_version"] == "2026.2.0"
    assert t2.is_on is False
    assert t2.extra_state_attributes["connector_version"] == "none"
    assert "acc_1" in t1.device_info["configuration_url"]

    # Health check sensor
    hc = next(
        e
        for e in added
        if isinstance(e, binary_sensor.CloudflareHealthCheckBinarySensor)
    )
    assert hc.is_on is True
    assert "acc_1/example.com" in hc.device_info["configuration_url"]

    # Access app sensor
    app = next(
        e for e in added if isinstance(e, binary_sensor.CloudflareAccessAppBinarySensor)
    )
    assert app.is_on is True
    assert app.extra_state_attributes == {"domain": "g.ex", "app_id": "app_1"}
    assert "acc_1" in app.device_info["configuration_url"]

    # Load balancer pools (PROBLEM class: True when unhealthy)
    lb1, lb2 = [
        e
        for e in added
        if isinstance(e, binary_sensor.CloudflareLoadBalancerPoolBinarySensor)
    ]
    assert lb1.is_on is False
    assert lb1.extra_state_attributes["description"] == "main pool"
    assert lb2.is_on is True
    assert "acc_1" in lb1.device_info["configuration_url"]

    # DMARC/DKIM/SPF device_info and missing states
    dmarc = next(
        e for e in added if isinstance(e, binary_sensor.CloudflareZoneDmarcBinarySensor)
    )
    dkim = next(
        e for e in added if isinstance(e, binary_sensor.CloudflareZoneDkimBinarySensor)
    )
    spf = next(
        e for e in added if isinstance(e, binary_sensor.CloudflareZoneSpfBinarySensor)
    )
    assert "acc_1/example.com" in dmarc.device_info["configuration_url"]
    assert "acc_1/example.com" in dkim.device_info["configuration_url"]
    assert "acc_1/example.com" in spf.device_info["configuration_url"]

    # Missing items return False / {}
    coord.data["tunnels"] = []
    coord.data["access_apps"] = []
    coord.data["load_balancer_pools"] = []
    coord.data["zones"]["z1"]["health_checks"] = []
    coord.data["zones"]["z1"]["dns_records"] = []
    assert t1.is_on is False
    assert t1.extra_state_attributes == {}
    assert hc.is_on is False
    assert app.is_on is False
    assert app.extra_state_attributes == {}
    assert lb1.is_on is False
    assert lb1.extra_state_attributes == {}
    assert dmarc.is_on is False
    assert dmarc.extra_state_attributes == {}
    assert dkim.is_on is False
    assert dkim.extra_state_attributes == {}
    assert spf.is_on is False
    assert spf.extra_state_attributes == {}
