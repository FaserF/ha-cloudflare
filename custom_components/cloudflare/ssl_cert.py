"""Native SSL certificate generation replacing the legacy openssl add-on."""

from __future__ import annotations

import logging
import os
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import aiohttp
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from cryptography.x509.oid import NameOID
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

_LOGGER = logging.getLogger(__name__)

DEFAULT_KEY_PATH = "/ssl/key_openssl.pem"
DEFAULT_CERT_PATH = "/ssl/cert_openssl.pem"
LEGACY_OPENSSL_SLUGS = ("605cee21_openssl", "edfe50eb_openssl", "local_openssl")


def generate_self_signed_cert_sync(
    website_name: str,
    key_path: str = DEFAULT_KEY_PATH,
    cert_path: str = DEFAULT_CERT_PATH,
    key_bits: int = 4096,
    valid_days: int = 10000,
) -> dict[str, str]:
    """Generate a self-signed RSA X.509 certificate and private key."""
    cn = website_name.strip()
    if not cn:
        raise ValueError("website_name must not be empty")

    private_key = rsa.generate_private_key(public_exponent=65537, key_size=key_bits)
    subject = issuer = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, cn)])
    now = datetime.now(UTC)
    cert = (
        x509.CertificateBuilder()
        .subject_name(subject)
        .issuer_name(issuer)
        .public_key(private_key.public_key())
        .serial_number(x509.random_serial_number())
        .not_valid_before(now - timedelta(minutes=5))
        .not_valid_after(now + timedelta(days=valid_days))
        .add_extension(x509.SubjectAlternativeName([x509.DNSName(cn)]), critical=False)
        .sign(private_key, hashes.SHA256())
    )

    key_file = Path(key_path)
    cert_file = Path(cert_path)
    key_file.parent.mkdir(parents=True, exist_ok=True)
    cert_file.parent.mkdir(parents=True, exist_ok=True)

    key_file.write_bytes(
        private_key.private_bytes(
            encoding=serialization.Encoding.PEM,
            format=serialization.PrivateFormat.TraditionalOpenSSL,
            encryption_algorithm=serialization.NoEncryption(),
        )
    )
    cert_file.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    return {
        "common_name": cn,
        "key_path": str(key_file),
        "cert_path": str(cert_file),
        "not_after": cert.not_valid_after_utc.isoformat(),
    }


async def async_migrate_openssl_addon(
    hass: HomeAssistant, stop_addon: bool = True
) -> dict[str, Any]:
    """Import website_name from legacy openssl add-on, generate cert, and stop add-on."""
    token = os.environ.get("SUPERVISOR_TOKEN", "")
    if not token:
        return {"found": False, "migrated": False}
    headers = {"Authorization": f"Bearer {token}", "Content-Type": "application/json"}
    session = async_get_clientsession(hass)

    for slug in LEGACY_OPENSSL_SLUGS:
        try:
            async with session.get(
                f"http://supervisor/addons/{slug}/info",
                headers=headers,
                timeout=aiohttp.ClientTimeout(total=8),
            ) as resp:
                if resp.status != 200:
                    continue
                payload = await resp.json()
                info = payload.get("data") or {}
                if not info.get("version"):
                    continue
                website_name = str(
                    (info.get("options") or {}).get("website_name", "")
                ).strip()
                generated = None
                if website_name:
                    generated = await hass.async_add_executor_job(
                        generate_self_signed_cert_sync, website_name
                    )
                stopped = False
                if stop_addon and info.get("state") == "started":
                    async with session.post(
                        f"http://supervisor/addons/{slug}/stop",
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=15),
                    ) as stop_resp:
                        stopped = stop_resp.status == 200
                uninstalled = False
                if stop_addon:
                    async with session.post(
                        f"http://supervisor/addons/{slug}/uninstall",
                        headers=headers,
                        timeout=aiohttp.ClientTimeout(total=30),
                    ) as uninst_resp:
                        uninstalled = uninst_resp.status == 200
                return {
                    "found": True,
                    "slug": slug,
                    "website_name": website_name,
                    "generated": generated,
                    "stopped": stopped,
                    "uninstalled": uninstalled,
                }
        except aiohttp.ClientError as err:
            _LOGGER.debug("Supervisor check for %s failed: %s", slug, err)
    return {"found": False, "migrated": False}
