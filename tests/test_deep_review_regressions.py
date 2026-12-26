"""Regression tests covering deep-review P0-P3 fixes for ha-cloudflare."""

from __future__ import annotations

import json
import sys
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest

from custom_components.cloudflare import (
    binary_sensor,
    config_flow,
    diagnostics,
    repairs,
    switch,
)
from custom_components.cloudflare.const import (
    CONF_API_KEY,
    CONF_API_TOKEN,
    CONF_EMAIL,
)
from custom_components.cloudflare.coordinator import CloudflareAdvancedCoordinator
from custom_components.cloudflare.exceptions import CloudflareError
from custom_components.cloudflare.faserf_update.rate_limit import parse_retry_after
from custom_components.cloudflare.self_update_base import (
    FaserFIntegrationSelfUpdateEntity,
    load_component_manifest,
)


class _MockUpdateFailed(Exception):
    pass


class _MockUpdateFailedUnreachable(Exception):
    pass


@pytest.mark.asyncio
async def test_self_update_non_blocking_startup_and_cancel(tmp_path: Path) -> None:
    """Self-update entity schedules initial refresh in background when running."""
    hass = MagicMock()
    hass.is_running = True
    hass.config.path = MagicMock(side_effect=lambda *parts: str(tmp_path.joinpath(*parts)))
    created_task = MagicMock()
    created_task.done = MagicMock(return_value=False)
    created_task.cancel = MagicMock()

    def _capture_task(coro):
        coro.close()
        return created_task

    hass.async_create_task = MagicMock(side_effect=_capture_task)

    entry = MagicMock()
    entry.domain = "cloudflare"
    entry.options = {}
    manifest = {
        "domain": "cloudflare",
        "name": "Cloudflare Advanced",
        "version": "2.0.0",
        "documentation": "https://github.com/FaserF/ha-cloudflare",
    }

    entity = FaserFIntegrationSelfUpdateEntity(hass, entry, manifest=manifest)
    entity.async_update = AsyncMock()
    with patch(
        "custom_components.cloudflare.self_update_base.async_track_time_interval",
        return_value=MagicMock(),
    ):
        await entity.async_added_to_hass()

    hass.async_create_task.assert_called_once()
    entity.async_update.assert_not_awaited()

    await entity.async_will_remove_from_hass()
    created_task.cancel.assert_called_once()


def test_manifest_cache_returns_copy(tmp_path: Path) -> None:
    """load_component_manifest caches parsed data and returns a defensive copy."""
    manifest_file = tmp_path / "manifest.json"
    manifest_file.write_text('{"domain": "cloudflare", "version": "1.0.0"}', encoding="utf-8")
    first = load_component_manifest(tmp_path)
    first["version"] = "mutated"
    second = load_component_manifest(tmp_path)
    assert second["version"] == "1.0.0"


def test_rate_limit_parse_retry_after() -> None:
    """parse_retry_after handles seconds, blanks, invalid strings, and HTTP-date."""
    assert parse_retry_after(None) is None
    assert parse_retry_after("   ") is None
    assert parse_retry_after("12.5") == 12.5
    assert parse_retry_after("-3") == 0.0
    assert parse_retry_after("not-a-date") is None
    assert parse_retry_after("Thu, 01 Jan 1970 00:01:00 GMT", now=30.0) == 30.0


@pytest.mark.asyncio
async def test_repairs_fix_flow() -> None:
    """repairs module imports cleanly and returns ConfirmRepairFlow."""
    flow = await repairs.async_create_fix_flow(MagicMock(), "restart_required_cloudflare", None)
    assert isinstance(flow, repairs.ConfirmRepairFlow)


@pytest.mark.asyncio
async def test_config_flow_reconfigure_token_and_legacy(hass: MagicMock) -> None:
    """async_step_reconfigure validates credentials and calls async_reconfigure_entry."""
    flow = config_flow.CloudflareAdvancedConfigFlow()
    flow.hass = hass
    entry = MagicMock()
    entry.data = {CONF_API_TOKEN: "old-tok"}
    entry.options = {}
    flow._get_reconfigure_entry = MagicMock(return_value=entry)
    flow.async_reconfigure_entry = AsyncMock(return_value={"type": "abort", "reason": "reconfigure_successful"})

    client = MagicMock()
    client.verify_auth = AsyncMock(return_value=False)
    client.get_zones = AsyncMock(return_value=[])

    with (
        patch("custom_components.cloudflare.config_flow.async_get_clientsession"),
        patch("custom_components.cloudflare.config_flow.CloudflareApiClient", return_value=client),
    ):
        form = await flow.async_step_reconfigure()
        assert form["step_id"] == "reconfigure"

        bad = await flow.async_step_reconfigure({CONF_API_TOKEN: "bad"})
        assert bad["errors"]["base"] == "invalid_auth"

        client.verify_auth = AsyncMock(return_value=True)
        no_z = await flow.async_step_reconfigure({CONF_API_TOKEN: "good"})
        assert no_z["errors"]["base"] == "no_zones"

        client.verify_auth = AsyncMock(side_effect=aiohttp.ClientError("offline"))
        conn = await flow.async_step_reconfigure({CONF_API_TOKEN: "good"})
        assert conn["errors"]["base"] == "cannot_connect"

        client.verify_auth = AsyncMock(return_value=True)
        client.get_zones = AsyncMock(return_value=[{"id": "z1"}])
        ok = await flow.async_step_reconfigure({CONF_API_TOKEN: "new-tok"})
        assert ok["reason"] == "reconfigure_successful"
        flow.async_reconfigure_entry.assert_awaited_once_with({CONF_API_TOKEN: "new-tok"})

        # Legacy email + api_key entry
        entry.data = {CONF_EMAIL: "user@example.com", CONF_API_KEY: "old-key"}
        flow.async_reconfigure_entry.reset_mock()
        ok_legacy = await flow.async_step_reconfigure(
            {CONF_EMAIL: "new@example.com", CONF_API_KEY: "new-key"}
        )
        assert ok_legacy["reason"] == "reconfigure_successful"
        flow.async_reconfigure_entry.assert_awaited_once_with(
            {CONF_EMAIL: "new@example.com", CONF_API_KEY: "new-key"}
        )


@pytest.mark.asyncio
async def test_coordinator_raises_unreachable_on_client_error(hass: MagicMock) -> None:
    """Network errors raise UpdateFailedUnreachable while API errors raise UpdateFailed."""
    entry = MagicMock()
    entry.entry_id = "e1"
    entry.data = {"api_token": "tok", "zones": ["z1"]}
    entry.options = {}
    with patch("custom_components.cloudflare.coordinator.async_get_clientsession"):
        coord = CloudflareAdvancedCoordinator(hass, entry)

    coord.client.get_zones = AsyncMock(side_effect=aiohttp.ClientError("timeout"))
    with (
        patch("custom_components.cloudflare.coordinator.UpdateFailedUnreachable", _MockUpdateFailedUnreachable),
        patch("custom_components.cloudflare.coordinator.UpdateFailed", _MockUpdateFailed),
        pytest.raises(_MockUpdateFailedUnreachable),
    ):
        await coord._async_update_data()

    coord.client.get_zones = AsyncMock(side_effect=CloudflareError("bad api"))
    with (
        patch("custom_components.cloudflare.coordinator.UpdateFailedUnreachable", _MockUpdateFailedUnreachable),
        patch("custom_components.cloudflare.coordinator.UpdateFailed", _MockUpdateFailed),
        pytest.raises(_MockUpdateFailed),
    ):
        await coord._async_update_data()


@pytest.mark.asyncio
async def test_diagnostics_redacts_secrets_and_handles_none_data(hass: MagicMock) -> None:
    """Diagnostics redacts sensitive keys and tolerates None coordinator data."""
    entry = MagicMock()
    entry.runtime_data = MagicMock(data=None)
    entry.as_dict = MagicMock(
        return_value={
            "data": {
                CONF_API_TOKEN: "secret-tok",
                CONF_API_KEY: "secret-key",
                CONF_EMAIL: "me@example.com",
                "public_ip": "203.0.113.9",
                "authorization": "Bearer xyz",
            }
        }
    )

    def _fake_redact(data, to_redact):
        if isinstance(data, dict):
            return {
                k: ("**REDACTED**" if k in to_redact else _fake_redact(v, to_redact))
                for k, v in data.items()
            }
        return data

    with patch("custom_components.cloudflare.diagnostics.async_redact_data", side_effect=_fake_redact):
        out = await diagnostics.async_get_config_entry_diagnostics(hass, entry)

    assert out["data"] == {}
    for key in (CONF_API_TOKEN, CONF_API_KEY, CONF_EMAIL, "public_ip", "authorization"):
        assert out["entry"]["data"][key] == "**REDACTED**"


def test_split_platform_reexports_and_translation_parity() -> None:
    """Split platform modules re-export classes and translations have 100% parity."""
    for name in (
        "CloudflareZoneDmarcBinarySensor",
        "CloudflareZoneDkimBinarySensor",
        "CloudflareZoneSpfBinarySensor",
    ):
        assert hasattr(binary_sensor, name)
    assert hasattr(switch, "CloudflareGatewayRuleSwitch")

    base = Path("custom_components/cloudflare")
    strings = json.loads((base / "strings.json").read_text(encoding="utf-8"))
    en = json.loads((base / "translations/en.json").read_text(encoding="utf-8"))
    de = json.loads((base / "translations/de.json").read_text(encoding="utf-8"))

    def _flat_keys(obj, prefix=""):
        keys = set()
        for k, v in obj.items():
            p = f"{prefix}.{k}" if prefix else k
            if isinstance(v, dict):
                keys |= _flat_keys(v, p)
            else:
                keys.add(p)
        return keys

    assert _flat_keys(strings) == _flat_keys(en) == _flat_keys(de)

    for label, doc in (("strings", strings), ("en", en), ("de", de)):
        for section in ("config", "options"):
            for step_id, step in doc.get(section, {}).get("step", {}).items():
                for field in step.get("data", {}):
                    assert field in step.get("data_description", {}), (
                        f"Missing data_description: {label}.{section}.step.{step_id}.{field}"
                    )
                for sec_id, sec in step.get("sections", {}).items():
                    for field in sec.get("data", {}):
                        assert field in sec.get("data_description", {}), (
                            f"Missing data_description: {label}.{section}.step.{step_id}.sections.{sec_id}.{field}"
                        )
    assert "lb_pool" in strings["entity"]["binary_sensor"]
    assert "lb_pool" in en["entity"]["binary_sensor"]
    assert "lb_pool" in de["entity"]["binary_sensor"]
    assert sys.version_info >= (3, 12)
