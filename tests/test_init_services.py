"""Unit tests for __init__, services, diagnostics, repairs, button, update, and ssl_cert."""

from __future__ import annotations

import asyncio
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import aiohttp
import pytest
from homeassistant.exceptions import HomeAssistantError

import custom_components.cloudflare as cf_init
from custom_components.cloudflare import (
    button,
    diagnostics,
    repairs,
    services,
    ssl_cert,
    update,
)
from custom_components.cloudflare.const import LEGACY_DOMAIN
from custom_components.cloudflare.exceptions import CloudflareError


@pytest.mark.asyncio
async def test_diagnostics_and_repairs(hass: MagicMock, monkeypatch) -> None:
    """Test diagnostics redaction and repair issue helpers."""
    monkeypatch.setattr(
        diagnostics,
        "async_redact_data",
        lambda data, to_redact: {
            k: ("**REDACTED**" if k in to_redact else v) for k, v in data.items()
        },
    )
    entry = MagicMock()
    entry.as_dict.return_value = {
        "data": {"api_token": "secret"},
        "api_token": "secret",
    }
    entry.runtime_data = MagicMock(data={"ip": "1.2.3.4", "zones": {}})
    res = await diagnostics.async_get_config_entry_diagnostics(hass, entry)
    assert res["entry"]["api_token"] == "**REDACTED**"
    assert res["data"]["ip"] == "**REDACTED**"

    with patch("custom_components.cloudflare.repairs.ir") as mock_ir:
        repairs.async_create_migration_auth_repair(hass, "e1", "ex.com", "bad auth")
        repairs.async_create_legacy_domain_repair(hass, "e1")
        repairs.async_clear_entry_repairs(hass, "e1")
        assert mock_ir.async_create_issue.call_count == 2
        assert mock_ir.async_delete_issue.call_count == 2


@pytest.mark.asyncio
async def test_button_and_update_platforms(monkeypatch) -> None:
    """Test button purge cache and update platform delegation."""
    monkeypatch.setattr(button, "DeviceInfo", dict)
    coord = MagicMock()
    coord.data = {
        "zones": {"z1": {"info": {"name": "example.com", "account": {"id": "acc1"}}}}
    }
    coord.client = MagicMock()
    coord.client.purge_cache = AsyncMock(return_value={})
    entry = MagicMock(runtime_data=coord)

    added: list = []
    await button.async_setup_entry(MagicMock(), entry, added.extend)
    assert len(added) == 1
    btn = added[0]
    assert "acc1/example.com" in btn.device_info["configuration_url"]
    await btn.async_press()
    coord.client.purge_cache.assert_awaited_once_with("z1", purge_everything=True)

    with patch(
        "custom_components.cloudflare.update.async_setup_self_update",
        new=AsyncMock(),
    ) as mock_setup:
        await update.async_setup_entry(MagicMock(), entry, MagicMock())
        mock_setup.assert_awaited_once()


@pytest.mark.asyncio
async def test_services_handlers_and_unload(hass: MagicMock) -> None:
    """Test service registration, execution, error handling, and unloading."""
    registered: dict[str, Any] = {}

    def _register(domain, name, handler, schema=None):
        registered[name] = handler

    hass.services.async_register = MagicMock(side_effect=_register)
    hass.services.async_remove = MagicMock()
    hass.async_add_executor_job = AsyncMock(
        return_value={"common_name": "ha.local", "cert_path": "/ssl/cert.pem"}
    )

    coord = MagicMock()
    coord.data = {"zones": {"z1": {"info": {"name": "example.com"}}}}
    coord.client = MagicMock()
    coord.client.purge_cache = AsyncMock()
    coord.client.update_dns_record = AsyncMock()
    coord.client.create_dns_record = AsyncMock()
    coord.async_request_refresh = AsyncMock()

    entry = MagicMock(runtime_data=coord)
    hass.config_entries.async_entries = MagicMock(return_value=[entry])

    services.async_setup_services(hass)
    assert len(registered) == 6

    await registered[services.SERVICE_PURGE_CACHE](
        SimpleNamespace(data={"zone_id": "z1", "purge_everything": True})
    )
    coord.client.purge_cache.assert_awaited_once_with("z1", True, None)

    await registered[services.SERVICE_UPDATE_DNS_RECORD](
        SimpleNamespace(
            data={
                "zone_id": "z1",
                "record_id": "r1",
                "name": "a.ex",
                "type": "A",
                "content": "1.1.1.1",
                "proxied": True,
                "ttl": 1,
            }
        )
    )
    coord.client.update_dns_record.assert_awaited_once()
    await registered[services.SERVICE_CREATE_DNS_RECORD](
        SimpleNamespace(
            data={
                "zone_id": "z1",
                "name": "b.ex",
                "type": "A",
                "content": "1.1.1.2",
                "proxied": False,
                "ttl": 60,
            }
        )
    )
    coord.client.create_dns_record.assert_awaited_once()
    await registered[services.SERVICE_UPDATE_RECORDS](SimpleNamespace(data={}))
    await registered[services.SERVICE_GENERATE_SSL_CERT](
        SimpleNamespace(
            data={
                "website_name": "ha.local",
                "key_path": "/ssl/k",
                "cert_path": "/ssl/c",
                "key_bits": 2048,
                "valid_days": 365,
            }
        )
    )
    with patch(
        "custom_components.cloudflare.services.async_migrate_openssl_addon",
        new=AsyncMock(),
    ) as mock_mig:
        await registered[services.SERVICE_MIGRATE_OPENSSL_ADDON](
            SimpleNamespace(data={})
        )
        mock_mig.assert_awaited_once_with(hass, stop_addon=True)

    # Error paths
    with pytest.raises(HomeAssistantError, match="not found"):
        await registered[services.SERVICE_PURGE_CACHE](
            SimpleNamespace(data={"zone_id": "unknown", "purge_everything": True})
        )

    coord.client.purge_cache = AsyncMock(side_effect=CloudflareError("err"))
    with pytest.raises(HomeAssistantError, match="Failed to purge"):
        await registered[services.SERVICE_PURGE_CACHE](
            SimpleNamespace(data={"zone_id": "z1", "purge_everything": True})
        )
    coord.client.update_dns_record = AsyncMock(side_effect=CloudflareError("err"))
    with pytest.raises(HomeAssistantError, match="Failed to update"):
        await registered[services.SERVICE_UPDATE_DNS_RECORD](
            SimpleNamespace(
                data={
                    "zone_id": "z1",
                    "record_id": "r1",
                    "name": "a",
                    "type": "A",
                    "content": "1.1.1.1",
                    "proxied": True,
                    "ttl": 1,
                }
            )
        )
    coord.client.create_dns_record = AsyncMock(side_effect=CloudflareError("err"))
    with pytest.raises(HomeAssistantError, match="Failed to create"):
        await registered[services.SERVICE_CREATE_DNS_RECORD](
            SimpleNamespace(
                data={
                    "zone_id": "z1",
                    "name": "a",
                    "type": "A",
                    "content": "1.1.1.1",
                    "proxied": True,
                    "ttl": 1,
                }
            )
        )

    services.async_unload_services(hass)
    assert hass.services.async_remove.call_count == 6


@pytest.mark.asyncio
async def test_ssl_cert_migration_and_validation(
    hass: MagicMock, monkeypatch, tmp_path: Path
) -> None:
    """Test ssl_cert empty CN error and async_migrate_openssl_addon."""
    with pytest.raises(ValueError, match="must not be empty"):
        ssl_cert.generate_self_signed_cert_sync("   ")

    monkeypatch.delenv("SUPERVISOR_TOKEN", raising=False)
    assert (await ssl_cert.async_migrate_openssl_addon(hass)) == {
        "found": False,
        "migrated": False,
    }

    monkeypatch.setenv("SUPERVISOR_TOKEN", "sup_tok")

    def _cm(status=200, json_data=None):
        resp = MagicMock(status=status)
        resp.json = AsyncMock(return_value=json_data or {})
        cm = MagicMock()
        cm.__aenter__ = AsyncMock(return_value=resp)
        cm.__aexit__ = AsyncMock(return_value=False)
        return cm

    session = MagicMock()
    session.get = MagicMock(
        side_effect=[
            _cm(404),
            _cm(
                200,
                {
                    "data": {
                        "version": "1.0",
                        "state": "started",
                        "options": {"website_name": "ha.example.com"},
                    }
                },
            ),
        ]
    )
    session.post = MagicMock(return_value=_cm(200))
    hass.async_add_executor_job = AsyncMock(
        return_value={"common_name": "ha.example.com"}
    )
    with patch(
        "custom_components.cloudflare.ssl_cert.async_get_clientsession",
        return_value=session,
    ):
        res = await ssl_cert.async_migrate_openssl_addon(hass, stop_addon=True)
    assert res["found"] is True
    assert res["stopped"] is True
    assert res["uninstalled"] is True

    # ClientError across all slugs
    session.get = MagicMock(side_effect=aiohttp.ClientError("no supervisor"))
    with patch(
        "custom_components.cloudflare.ssl_cert.async_get_clientsession",
        return_value=session,
    ):
        res2 = await ssl_cert.async_migrate_openssl_addon(hass)
    assert res2 == {"found": False, "migrated": False}


@pytest.mark.asyncio
async def test_integration_init_setup_migrate_unload(hass: MagicMock) -> None:
    """Test __init__ marketplace check, legacy migration, setup, reload, unload."""
    # Marketplace already present
    repo_obj = SimpleNamespace(data=SimpleNamespace(full_name="FaserF/ha-cloudflare"))
    hass.data["hacs"] = SimpleNamespace(repositories={"1": repo_obj})
    assert await cf_init.async_ensure_marketplace_repo(hass) is True

    # Marketplace register callback
    reg_mock = AsyncMock()
    hass.data = {"marketplace": SimpleNamespace(async_register_repository=reg_mock)}
    assert await cf_init.async_ensure_marketplace_repo(hass) is True
    reg_mock.assert_awaited_once()

    # async_setup
    assert await cf_init.async_setup(hass, {}) is True

    # Legacy domain migration (duplicate + new)
    dup_legacy = MagicMock(
        entry_id="leg1", unique_id="u1", title="Dup", data={}, options={}
    )
    new_legacy = MagicMock(
        entry_id="leg2", unique_id="u2", title="New", data={}, options={}
    )
    current_entry = MagicMock(entry_id="cur1", unique_id="u1")
    hass.config_entries.async_entries = MagicMock(
        side_effect=lambda dom: (
            [dup_legacy, new_legacy] if dom == LEGACY_DOMAIN else [current_entry]
        )
    )
    hass.config_entries.async_remove = AsyncMock()
    hass.config_entries.flow = MagicMock()
    hass.config_entries.flow.async_init = AsyncMock(
        return_value={"type": "create_entry", "result": MagicMock(entry_id="created_1")}
    )
    with patch(
        "custom_components.cloudflare.async_create_legacy_domain_repair"
    ) as mock_rep:
        await cf_init._async_migrate_legacy_domain_entries(hass)
        mock_rep.assert_called_once_with(hass, "created_1")
        assert hass.config_entries.async_remove.await_count == 2

    # async_migrate_entry: version > 2, zone not found, v1 without CONF_ZONE
    v3_entry = MagicMock(version=3)
    assert await cf_init.async_migrate_entry(hass, v3_entry) is False

    v1_plain = MagicMock(version=1, data={"zones": ["z1"]})
    assert await cf_init.async_migrate_entry(hass, v1_plain) is True

    v1_missing_zone = MagicMock(
        version=1,
        entry_id="e1",
        title="t",
        data={"zone": "missing.com", "api_token": "t"},
    )
    with (
        patch("custom_components.cloudflare.async_get_clientsession"),
        patch(
            "custom_components.cloudflare.CloudflareApiClient.get_zones",
            new=AsyncMock(return_value=[]),
        ),
        patch("custom_components.cloudflare.async_create_migration_auth_repair"),
    ):
        assert await cf_init.async_migrate_entry(hass, v1_missing_zone) is False

    # async_setup_entry, reload, unload
    entry = MagicMock()
    entry.entry_id = "e_setup"
    entry.data = {"api_token": "t", "zones": ["z1"]}
    entry.options = {}
    tasks: list[Any] = []

    def _create_bg(h, coro, name):
        t = asyncio.create_task(coro)
        tasks.append(t)
        return t

    entry.async_create_background_task = MagicMock(side_effect=_create_bg)
    entry.async_on_unload = MagicMock()
    hass.services.has_service = MagicMock(return_value=False)
    hass.config_entries.async_entries = MagicMock(return_value=[])
    hass.config_entries.async_forward_entry_setups = AsyncMock(return_value=True)
    hass.config_entries.async_reload = AsyncMock()
    hass.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    hass.is_running = True

    mock_coord = MagicMock()
    mock_coord.data = None
    mock_coord.async_config_entry_first_refresh = AsyncMock(side_effect=TimeoutError())
    mock_coord.async_refresh = AsyncMock()

    with (
        patch(
            "custom_components.cloudflare.CloudflareAdvancedCoordinator",
            return_value=mock_coord,
        ),
        patch(
            "custom_components.cloudflare.async_setup_frontend",
            new=AsyncMock(return_value=MagicMock()),
        ),
    ):
        assert await cf_init.async_setup_entry(hass, entry) is True
        await asyncio.gather(*tasks, return_exceptions=True)
        mock_coord.async_refresh.assert_awaited()

    await cf_init.async_reload_entry(hass, entry)
    hass.config_entries.async_reload.assert_awaited_once_with("e_setup")

    assert await cf_init.async_unload_entry(hass, entry) is True
    assert hass.services.async_remove.call_count >= 6
