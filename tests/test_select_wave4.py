"""Wave 4 tests for Cloudflare Advanced select platform."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.cloudflare import select


@pytest.mark.asyncio
async def test_cloudflare_select_entity_and_change(monkeypatch) -> None:
    monkeypatch.setattr(select, "DeviceInfo", dict)
    coord = MagicMock()
    coord.data = {
        "zones": {
            "z1": {
                "info": {"name": "example.com", "account": {"id": "acc-1"}},
                "settings": [{"id": "security_level", "value": "high"}],
            },
            "z2": {
                "info": {"name": "other.example", "account": {}},
                "settings": [{"id": "security_level", "value": "invalid"}],
            },
        }
    }
    coord.client = MagicMock()
    coord.client.update_zone_setting = AsyncMock()
    coord.async_request_refresh = AsyncMock()

    entry = MagicMock()
    entry.runtime_data = coord

    added: list = []
    await select.async_setup_entry(MagicMock(), entry, added.extend)
    assert len(added) == 2

    s1, s2 = added
    assert s1.current_option == "high"
    assert s2.current_option is None
    assert "acc-1/example.com" in s1.device_info["configuration_url"]
    assert s2.device_info["configuration_url"] == "https://dash.cloudflare.com"

    await s1.async_select_option("under_attack")
    coord.client.update_zone_setting.assert_awaited_once_with(
        "z1", "security_level", "under_attack"
    )
    coord.async_request_refresh.assert_awaited_once()
