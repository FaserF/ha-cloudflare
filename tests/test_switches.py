"""Unit tests for switch and switch_rules platforms."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.cloudflare import switch, switch_rules
from custom_components.cloudflare.exceptions import CloudflareError


def _make_switch_coordinator() -> MagicMock:
    coord = MagicMock()
    coord.config_entry = MagicMock(entry_id="entry_1")
    coord.client = MagicMock()
    coord.client.update_zone_setting = AsyncMock()
    coord.client.update_page_rule = AsyncMock()
    coord.client.update_email_routing_rule = AsyncMock()
    coord.client.update_gateway_rule = AsyncMock()
    coord.client.update_zone_ruleset_rule = AsyncMock()
    coord.client.update_registrar_domain = AsyncMock()
    coord.client.update_dns_record = AsyncMock()
    coord.client.get_accounts = AsyncMock(return_value=[{"id": "acc_fb"}])
    coord.async_request_refresh = AsyncMock()
    coord.data = {
        "account_id": "acc_1",
        "zones": {
            "z1": {
                "info": {"name": "example.com", "account": {"id": "acc_1"}},
                "settings": [
                    {"id": "development_mode", "value": "on"},
                    {"id": "always_use_https", "value": "off"},
                ],
                "page_rules": [
                    {
                        "id": "pr_1",
                        "status": "active",
                        "targets": [{"constraint": {"value": "*example.com/*"}}],
                    }
                ],
                "email_rules": [
                    {
                        "id": "er_1",
                        "enabled": True,
                        "name": "Alias",
                        "matchers": [{"value": "hi@example.com"}],
                        "actions": [],
                    }
                ],
                "waf_rules": [
                    {"id": "waf_1", "enabled": True, "description": "Block bad"}
                ],
                "custom_ruleset_id": "rs_waf",
                "cache_rules": [
                    {"id": "cache_1", "enabled": False, "description": "Bypass"}
                ],
                "cache_ruleset_id": "rs_cache",
                "dns_records": [
                    {
                        "id": "dns_a",
                        "name": "app.example.com",
                        "type": "A",
                        "content": "1.2.3.4",
                        "proxied": True,
                        "ttl": 1,
                    },
                    {
                        "id": "dns_txt",
                        "name": "example.com",
                        "type": "TXT",
                        "content": "x",
                    },
                ],
            }
        },
        "gateway_rules": [{"id": "gw_1", "enabled": True, "name": "Block ads"}],
        "registrar_domains": [{"name": "example.com", "auto_renew": True}],
    }
    return coord


@pytest.mark.asyncio
async def test_switch_platform_setup_and_core_switches(monkeypatch) -> None:
    """Test switch.async_setup_entry and zone/page/email/gateway switches."""
    monkeypatch.setattr(switch, "DeviceInfo", dict)
    monkeypatch.setattr(switch_rules, "DeviceInfo", dict)
    coord = _make_switch_coordinator()
    entry = MagicMock(runtime_data=coord)

    added: list = []
    await switch.async_setup_entry(MagicMock(), entry, added.extend)
    # 13 settings + 1 page + 1 email + 1 waf + 1 cache + 1 A dns + 1 gw + 1 reg = 20
    assert len(added) == 20

    # Setting switch
    dev_sw = next(
        e
        for e in added
        if isinstance(e, switch.CloudflareSettingSwitch)
        and e._setting_id == "development_mode"
    )
    https_sw = next(
        e
        for e in added
        if isinstance(e, switch.CloudflareSettingSwitch)
        and e._setting_id == "always_use_https"
    )
    brotli_sw = next(
        e
        for e in added
        if isinstance(e, switch.CloudflareSettingSwitch) and e._setting_id == "brotli"
    )
    assert dev_sw.is_on is True
    assert https_sw.is_on is False
    assert brotli_sw.is_on is False
    assert "acc_1/example.com" in dev_sw.device_info["configuration_url"]
    await dev_sw.async_turn_off()
    await dev_sw.async_turn_on()
    assert coord.client.update_zone_setting.await_count == 2

    # Page rule switch
    pr_sw = next(e for e in added if isinstance(e, switch.CloudflarePageRuleSwitch))
    assert pr_sw.is_on is True
    assert "acc_1/example.com" in pr_sw.device_info["configuration_url"]
    await pr_sw.async_turn_off()
    await pr_sw.async_turn_on()
    assert coord.client.update_page_rule.await_count == 2
    coord.data["zones"]["z1"]["page_rules"] = []
    assert pr_sw.is_on is False

    # Email routing switch
    er_sw = next(e for e in added if isinstance(e, switch.CloudflareEmailRoutingSwitch))
    assert er_sw.is_on is True
    assert "acc_1/example.com" in er_sw.device_info["configuration_url"]
    await er_sw.async_turn_off()
    await er_sw.async_turn_on()
    assert coord.client.update_email_routing_rule.await_count == 2
    coord.data["zones"]["z1"]["email_rules"] = []
    assert er_sw.is_on is False

    # Gateway rule switch (with zone account_id, fallback to get_accounts, and error)
    gw_sw = next(e for e in added if isinstance(e, switch.CloudflareGatewayRuleSwitch))
    assert gw_sw.is_on is True
    assert "acc_1" in gw_sw.device_info["configuration_url"]
    await gw_sw.async_turn_off()
    await gw_sw.async_turn_on()
    assert coord.client.update_gateway_rule.await_count == 2

    coord.data["zones"] = {}
    await gw_sw.async_turn_on()
    coord.client.get_accounts.assert_awaited_once()
    assert coord.client.update_gateway_rule.await_count == 3

    coord.client.get_accounts = AsyncMock(side_effect=CloudflareError("no acc"))
    await gw_sw.async_turn_off()
    assert coord.client.update_gateway_rule.await_count == 3
    coord.data["gateway_rules"] = []
    assert gw_sw.is_on is False


@pytest.mark.asyncio
async def test_switch_rules_waf_cache_registrar_dns(monkeypatch) -> None:
    """Test WAF, Cache, Registrar Auto-Renew, and DNS Proxy switches."""
    monkeypatch.setattr(switch_rules, "DeviceInfo", dict)
    coord = _make_switch_coordinator()

    # WAF rule switch
    waf_sw = switch_rules.CloudflareWafRuleSwitch(
        coord, "z1", "example.com", coord.data["zones"]["z1"]["waf_rules"][0]
    )
    assert waf_sw.is_on is True
    assert "acc_1/example.com" in waf_sw.device_info["configuration_url"]
    await waf_sw.async_turn_off()
    await waf_sw.async_turn_on()
    assert coord.client.update_zone_ruleset_rule.await_count == 2
    coord.data["zones"]["z1"]["custom_ruleset_id"] = None
    await waf_sw.async_turn_on()
    assert coord.client.update_zone_ruleset_rule.await_count == 2
    coord.data["zones"]["z1"]["waf_rules"] = []
    assert waf_sw.is_on is False

    # Cache rule switch
    cache_sw = switch_rules.CloudflareCacheRuleSwitch(
        coord, "z1", "example.com", coord.data["zones"]["z1"]["cache_rules"][0]
    )
    assert cache_sw.is_on is False
    assert "acc_1/example.com" in cache_sw.device_info["configuration_url"]
    await cache_sw.async_turn_on()
    await cache_sw.async_turn_off()
    assert coord.client.update_zone_ruleset_rule.await_count == 4
    coord.data["zones"]["z1"]["cache_ruleset_id"] = None
    await cache_sw.async_turn_on()
    assert coord.client.update_zone_ruleset_rule.await_count == 4
    coord.data["zones"]["z1"]["cache_rules"] = []
    assert cache_sw.is_on is False

    # Registrar auto-renew switch
    reg_sw = switch_rules.CloudflareRegistrarAutoRenewSwitch(
        coord, {"name": "example.com"}
    )
    assert reg_sw.is_on is True
    assert "acc_1" in reg_sw.device_info["configuration_url"]
    await reg_sw.async_turn_off()
    await reg_sw.async_turn_on()
    assert coord.client.update_registrar_domain.await_count == 2
    coord.data["registrar_domains"] = []
    assert reg_sw.is_on is False
    coord.data["zones"] = {}
    await reg_sw.async_turn_on()
    assert coord.client.update_registrar_domain.await_count == 2

    # DNS proxy switch missing record paths
    dns_sw = switch_rules.CloudflareDnsRecordProxySwitch(
        coord,
        "z1",
        "example.com",
        {"id": "dns_a", "name": "app.example.com", "type": "A"},
    )
    assert dns_sw.is_on is False
    await dns_sw.async_turn_on()
    await dns_sw.async_turn_off()
    coord.client.update_dns_record.assert_not_awaited()
    assert dns_sw.device_info["configuration_url"] == "https://dash.cloudflare.com"
