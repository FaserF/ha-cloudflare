"""Unit tests for config_flow and config_flow_options."""

from __future__ import annotations

import sys
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import homeassistant
import pytest

from custom_components.cloudflare.const import (
    CONF_API_KEY,
    CONF_API_TOKEN,
    CONF_EMAIL,
    CONF_ENABLE_DDNS,
    CONF_RECORDS,
    CONF_UPDATE_INTERVAL,
    CONF_ZONES,
    LEGACY_DOMAIN,
)
from custom_components.cloudflare.exceptions import CloudflareError


class _MockConfigFlow:
    def __init_subclass__(cls, domain=None, **kwargs):
        super().__init_subclass__(**kwargs)
        cls.domain = domain

    async def async_set_unique_id(self, unique_id, *, raise_on_progress=True):
        self._unique_id = unique_id

    def _abort_if_unique_id_configured(self, *args, **kwargs):
        pass

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_abort(self, **kwargs):
        return {"type": "abort", **kwargs}


class _MockOptionsFlow:
    config_entry = None

    def async_show_form(self, **kwargs):
        return {"type": "form", **kwargs}

    def async_create_entry(self, **kwargs):
        return {"type": "create_entry", **kwargs}

    def async_show_menu(self, **kwargs):
        return {"type": "menu", **kwargs}


_ce = sys.modules["homeassistant.config_entries"]
_ce.ConfigFlow = _MockConfigFlow
_ce.OptionsFlow = _MockOptionsFlow
_ce.OptionsFlowWithReload = _MockOptionsFlow
homeassistant.config_entries = _ce
sys.modules["homeassistant.core"].callback = lambda fn: fn

from custom_components.cloudflare import config_flow, config_flow_options  # noqa: E402


def test_permissions_summary_helper() -> None:
    """Test markdown table formatting for get_permissions_summary."""
    full = config_flow_options.get_permissions_summary(
        {"dns": True, "analytics": True, "settings": True}
    )
    assert "✅" in full
    assert "❌" in full
    assert "Zone Discovery" in full


@pytest.mark.asyncio
async def test_config_flow_token_verify_and_ddns(hass: MagicMock) -> None:
    """Test token config flow, permission verify step, zone & DDNS selection."""
    flow = config_flow.CloudflareAdvancedConfigFlow()
    flow.hass = hass
    flow.async_finish_with_privacy = AsyncMock(
        side_effect=lambda **kw: {"type": "create_entry", **kw}
    )
    hass.config_entries.async_entries = MagicMock(return_value=[])

    # Options flow factory
    assert isinstance(
        flow.async_get_options_flow(MagicMock()),
        config_flow_options.CloudflareAdvancedOptionsFlowHandler,
    )

    # Import step
    imp_res = await flow.async_step_import(
        {
            "unique_id": "z1",
            "title": "Imported",
            "data": {"zones": ["z1"]},
            "options": {},
        }
    )
    assert imp_res["type"] == "create_entry"
    assert imp_res["title"] == "Imported"

    # User form -> token step
    user_form = await flow.async_step_user()
    assert user_form["step_id"] == "user"

    # Token step with invalid auth, no zones, connection error, and success
    client = MagicMock()
    client.verify_auth = AsyncMock(return_value=False)
    client.get_token_info = AsyncMock(return_value={"id": "t1"})
    client.get_zones = AsyncMock(return_value=[])
    client.get_accounts = AsyncMock(return_value=[{"id": "acc1"}])
    client.probe_permissions = AsyncMock(return_value={"dns": True})
    client.get_dns_records = AsyncMock(
        return_value=[{"id": "r1", "name": "home.ex.com", "type": "A"}]
    )

    with (
        patch("custom_components.cloudflare.config_flow.async_get_clientsession"),
        patch(
            "custom_components.cloudflare.config_flow.CloudflareApiClient",
            return_value=client,
        ),
    ):
        res_user_tok = await flow.async_step_user({"auth_type": "token"})
        assert res_user_tok["step_id"] == "token"

        res_bad = await flow.async_step_token({CONF_API_TOKEN: "bad"})
        assert res_bad["errors"]["base"] == "invalid_auth"

        client.verify_auth = AsyncMock(return_value=True)
        res_noz = await flow.async_step_token({CONF_API_TOKEN: "good"})
        assert res_noz["errors"]["base"] == "no_zones"

        client.verify_auth = AsyncMock(side_effect=aiohttp.ClientError("down"))
        res_conn = await flow.async_step_token({CONF_API_TOKEN: "good"})
        assert res_conn["errors"]["base"] == "cannot_connect"

        client.verify_auth = AsyncMock(return_value=True)
        client.get_zones = AsyncMock(
            return_value=[{"id": "z1", "name": "ex.com", "account": {"name": "Fab"}}]
        )
        res_ok = await flow.async_step_token({CONF_API_TOKEN: "good"})
        assert res_ok["step_id"] == "verify_token"

        # Confirm verify_token -> select_zones form
        res_zones_form = await flow.async_step_verify_token({})
        assert res_zones_form["step_id"] == "select_zones"

        # Select zones with DDNS -> select_records form -> create_entry
        res_rec_form = await flow.async_step_select_zones(
            {CONF_ZONES: ["z1"], CONF_ENABLE_DDNS: True}
        )
        assert res_rec_form["step_id"] == "select_records"

        res_done = await flow.async_step_select_records({CONF_RECORDS: ["r1"]})
        assert res_done["type"] == "create_entry"
        assert res_done["title"] == "Cloudflare (Fab)"
        assert res_done["data"][CONF_RECORDS] == ["r1"]

        # Select records with no A records / error falls back to creating entry
        client.get_dns_records = AsyncMock(return_value=[])
        res_no_a = await flow.async_step_select_records()
        assert res_no_a["type"] == "create_entry"

        client.get_dns_records = AsyncMock(side_effect=CloudflareError("err"))
        res_rec_err = await flow.async_step_select_records()
        assert res_rec_err["type"] == "create_entry"


@pytest.mark.asyncio
async def test_config_flow_legacy_and_migration(hass: MagicMock) -> None:
    """Test legacy auth step, auto-migration in user step, and select_zones error."""
    flow = config_flow.CloudflareAdvancedConfigFlow()
    flow.hass = hass
    flow.async_finish_with_privacy = AsyncMock(
        side_effect=lambda **kw: {"type": "create_entry", **kw}
    )

    # Auto-migration when legacy entry exists
    leg_entry = MagicMock(
        entry_id="leg_1", unique_id="u1", title="Old", data={"a": 1}, options={}
    )
    hass.config_entries.async_entries = MagicMock(
        side_effect=lambda dom: [leg_entry] if dom == LEGACY_DOMAIN else []
    )
    hass.config_entries.async_remove = AsyncMock()
    res_mig = await flow.async_step_user()
    assert res_mig["type"] == "create_entry"
    hass.config_entries.async_remove.assert_awaited_once_with("leg_1")

    # Legacy flow paths
    client = MagicMock()
    client.verify_auth = AsyncMock(return_value=False)
    client.get_zones = AsyncMock(return_value=[])
    with (
        patch("custom_components.cloudflare.config_flow.async_get_clientsession"),
        patch(
            "custom_components.cloudflare.config_flow.CloudflareApiClient",
            return_value=client,
        ),
    ):
        res_user_leg = await flow.async_step_user({"auth_type": "legacy"})
        assert res_user_leg["step_id"] == "legacy"

        res_bad = await flow.async_step_legacy(
            {CONF_EMAIL: "a@b.c", CONF_API_KEY: "bad"}
        )
        assert res_bad["errors"]["base"] == "invalid_auth"

        client.verify_auth = AsyncMock(return_value=True)
        res_noz = await flow.async_step_legacy({CONF_EMAIL: "a@b.c", CONF_API_KEY: "k"})
        assert res_noz["errors"]["base"] == "no_zones"

        client.verify_auth = AsyncMock(side_effect=CloudflareError("err"))
        res_err = await flow.async_step_legacy({CONF_EMAIL: "a@b.c", CONF_API_KEY: "k"})
        assert res_err["errors"]["base"] == "cannot_connect"

        client.verify_auth = AsyncMock(return_value=True)
        client.get_zones = AsyncMock(return_value=[{"id": "z1", "name": "ex.com"}])
        res_ok = await flow.async_step_legacy({CONF_EMAIL: "a@b.c", CONF_API_KEY: "k"})
        assert res_ok["step_id"] == "select_zones"

    res_done = await flow.async_step_select_zones(
        {CONF_ZONES: ["z1"], CONF_ENABLE_DDNS: False}
    )
    assert res_done["type"] == "create_entry"
    assert res_done["data"][CONF_EMAIL] == "a@b.c"


@pytest.mark.asyncio
async def test_options_flow_all_steps(hass: MagicMock) -> None:
    """Test CloudflareAdvancedOptionsFlowHandler init, verify_token, and records."""
    coord = MagicMock()
    coord.data = {"zones": {"z1": {"info": {"name": "ex.com"}}}}
    coord.client = MagicMock()
    coord.client.get_dns_records = AsyncMock(
        return_value=[{"id": "r1", "name": "a.ex.com", "type": "A"}]
    )

    entry = MagicMock()
    entry.data = {
        CONF_API_TOKEN: "old_tok",
        CONF_ZONES: ["z1"],
        CONF_ENABLE_DDNS: False,
    }
    entry.options = {}
    entry.runtime_data = coord

    handler = config_flow_options.CloudflareAdvancedOptionsFlowHandler()
    handler.hass = hass
    handler.config_entry = entry

    # Initial form (token mode)
    init_form = await handler.async_step_init()
    assert init_form["step_id"] == "init"

    # Legacy mode initial form
    entry_leg = MagicMock(
        data={CONF_EMAIL: "u@e.com", CONF_API_KEY: "k", CONF_ZONES: ["z1"]},
        options={},
        runtime_data=coord,
    )
    handler.config_entry = entry_leg
    leg_form = await handler.async_step_init()
    assert leg_form["step_id"] == "init"

    # Back to token mode, submit changed token -> probe & verify_token -> records -> save
    handler.config_entry = entry
    probe_client = MagicMock()
    probe_client.get_token_info = AsyncMock(return_value={})
    probe_client.get_zones = AsyncMock(return_value=[])
    probe_client.get_accounts = AsyncMock(return_value=[])
    probe_client.probe_permissions = AsyncMock(return_value={"dns": True})

    with (
        patch(
            "custom_components.cloudflare.config_flow_options.async_get_clientsession"
        ),
        patch(
            "custom_components.cloudflare.config_flow_options.CloudflareApiClient",
            return_value=probe_client,
        ),
    ):
        res_verify = await handler.async_step_init(
            {
                CONF_API_TOKEN: "new_tok",
                CONF_UPDATE_INTERVAL: 600,
                CONF_ENABLE_DDNS: True,
            }
        )
        assert res_verify["step_id"] == "verify_token"

    res_recs = await handler.async_step_verify_token({})
    assert res_recs["step_id"] == "records"

    res_saved = await handler.async_step_records({CONF_RECORDS: ["r1"]})
    assert res_saved["type"] == "create_entry"
    assert res_saved["data"][CONF_RECORDS] == ["r1"]

    # Unchanged token without DDNS saves immediately
    res_direct = await handler.async_step_init(
        {CONF_API_TOKEN: "old_tok", CONF_UPDATE_INTERVAL: 300, CONF_ENABLE_DDNS: False}
    )
    assert res_direct["type"] == "create_entry"

    # Verify token without DDNS saves immediately
    handler._options = {CONF_ENABLE_DDNS: False}
    assert (await handler.async_step_verify_token({}))["type"] == "create_entry"

    # Records step error fallback creates entry
    coord.client.get_dns_records = AsyncMock(side_effect=CloudflareError("fail"))
    assert (await handler.async_step_records())["type"] == "create_entry"
