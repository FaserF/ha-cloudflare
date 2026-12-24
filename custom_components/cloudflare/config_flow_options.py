"""Options flow and permission summary helpers for Cloudflare Advanced."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

try:
    import probatio as vol
except ImportError:
    import voluptuous as vol  # type: ignore[no-redef]
from homeassistant import config_entries
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import selector

from .api import CloudflareApiClient
from .config_flow_base import BaseOptionsFlow
from .const import (
    CONF_API_KEY,
    CONF_API_TOKEN,
    CONF_EMAIL,
    CONF_ENABLE_DDNS,
    CONF_RECORDS,
    CONF_UPDATE_INTERVAL,
    CONF_ZONES,
)
from .exceptions import CloudflareError

_LOGGER = logging.getLogger(__name__)


def get_permissions_summary(probe_results: dict[str, bool]) -> str:
    """Generate a markdown table of token permissions based on active probing."""

    def get_status(key: str) -> str:
        return "✅" if probe_results.get(key, False) else "❌"

    rows = [
        ("DNS & DDNS", "dns", "No IP updates possible"),
        ("Analytics", "analytics", "No traffic statistics"),
        ("Zone Discovery", "discovery", "Active"),
        ("Settings", "settings", "Performance toggles missing"),
        ("Security", "security", "WAF/Firewall rules missing"),
        ("Caching", "caching", "Cache control missing"),
        ("Zero Trust", "zt", "Tunnel info missing"),
        ("Workers / Pages", "workers", "Deployments missing"),
        ("Account Resources", "registrar", "Registrar/Images/LB missing"),
    ]

    header = "| Subsystem | Status | Missing Features |\n| :--- | :---: | :--- |\n"
    table_rows = []
    for name, key, note in rows:
        if key == "discovery":
            status = "✅"
            note_text = "-"
        else:
            status = get_status(key)
            note_text = "-" if status == "✅" else note
        table_rows.append(f"| **{name}** | {status} | {note_text} |")

    return header + "\n".join(table_rows)


class CloudflareAdvancedOptionsFlowHandler(BaseOptionsFlow):
    """Handle Cloudflare Advanced options."""

    def __init__(self) -> None:
        """Initialize."""
        self._options: dict[str, Any] = {}
        self._token_info: dict[str, Any] = {}
        self._probe_results: dict[str, bool] = {}

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            self._options = user_input
            old_token = self.config_entry.options.get(
                CONF_API_TOKEN, self.config_entry.data.get(CONF_API_TOKEN, "")
            )
            new_token = user_input.get(CONF_API_TOKEN)

            if new_token and new_token != old_token:
                session = async_get_clientsession(self.hass)
                client = CloudflareApiClient(session, api_token=new_token)
                self._token_info = await client.get_token_info()
                zones = await client.get_zones()
                accounts = await client.get_accounts()
                self._probe_results = await client.probe_permissions(zones, accounts)
                return await self.async_step_verify_token()

            if user_input.get(CONF_ENABLE_DDNS):
                return await self.async_step_records()
            return self.async_create_entry(title="", data=user_input)

        api_token = self.config_entry.options.get(
            CONF_API_TOKEN, self.config_entry.data.get(CONF_API_TOKEN, "")
        )
        email = self.config_entry.options.get(
            CONF_EMAIL, self.config_entry.data.get(CONF_EMAIL, "")
        )
        api_key = self.config_entry.options.get(
            CONF_API_KEY, self.config_entry.data.get(CONF_API_KEY, "")
        )
        update_interval = self.config_entry.options.get(CONF_UPDATE_INTERVAL, 3600)
        enable_ddns = self.config_entry.options.get(
            CONF_ENABLE_DDNS, self.config_entry.data.get(CONF_ENABLE_DDNS, False)
        )

        options_schema: dict[vol.Required | vol.Optional, Any] = {}
        if self.config_entry.data.get(CONF_API_TOKEN):
            options_schema[vol.Required(CONF_API_TOKEN, default=api_token)] = selector(
                {"text": {"type": "password"}}
            )
        else:
            options_schema[vol.Required(CONF_EMAIL, default=email)] = selector(
                {"text": {"type": "email"}}
            )
            options_schema[vol.Required(CONF_API_KEY, default=api_key)] = selector(
                {"text": {"type": "password"}}
            )

        options_schema[vol.Required(CONF_UPDATE_INTERVAL, default=update_interval)] = (
            selector(
                {
                    "number": {
                        "min": 10,
                        "max": 3600,
                        "step": 10,
                        "unit_of_measurement": "s",
                        "mode": "box",
                    }
                }
            )
        )
        options_schema[vol.Optional(CONF_ENABLE_DDNS, default=enable_ddns)] = bool

        return self.async_show_form(
            step_id="init",
            data_schema=vol.Schema(options_schema),
        )

    async def async_step_verify_token(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step to show token permissions summary in options."""
        if user_input is not None:
            if self._options.get(CONF_ENABLE_DDNS):
                return await self.async_step_records()
            return self.async_create_entry(title="", data=self._options)

        summary = get_permissions_summary(self._probe_results)
        return self.async_show_form(
            step_id="verify_token",
            description_placeholders={"permissions": summary},
        )

    async def async_step_records(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Step for selecting DNS records for DDNS in options."""
        if user_input is not None:
            self._options.update(user_input)
            return self.async_create_entry(title="", data=self._options)

        coordinator = self.config_entry.runtime_data
        client = coordinator.client
        selected_zone_ids = self.config_entry.data.get(CONF_ZONES, [])
        current_records = self.config_entry.options.get(
            CONF_RECORDS, self.config_entry.data.get(CONF_RECORDS, [])
        )

        record_options = {}
        for zone_id in selected_zone_ids:
            try:
                zone_data = coordinator.data.get("zones", {}).get(zone_id, {})
                zone_name = zone_data.get("info", {}).get("name", zone_id)
                records = await client.get_dns_records(zone_id)
                for record in records:
                    if record.get("type") == "A":
                        rec_name = record["name"]
                        rec_id = record["id"]
                        record_options[rec_id] = f"{rec_name} ({zone_name})"
            except (CloudflareError, aiohttp.ClientError, KeyError) as ex:
                _LOGGER.warning("Failed to fetch records for zone %s: %s", zone_id, ex)

        if not record_options:
            return self.async_create_entry(title="", data=self._options)

        return self.async_show_form(
            step_id="records",
            data_schema=vol.Schema(
                {
                    vol.Required(CONF_RECORDS, default=current_records): selector(
                        {
                            "select": {
                                "multiple": True,
                                "options": [
                                    {"value": r_id, "label": r_name}
                                    for r_id, r_name in record_options.items()
                                ],
                            }
                        }
                    ),
                }
            ),
        )
