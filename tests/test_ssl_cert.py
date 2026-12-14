"""Tests for native SSL certificate generation in cloudflare_advanced."""

from __future__ import annotations

from pathlib import Path

from custom_components.cloudflare_advanced.ssl_cert import (
    generate_self_signed_cert_sync,
)


def test_generate_self_signed_cert(tmp_path: Path) -> None:
    """Test generating RSA self-signed certificate and private key."""
    key_path = tmp_path / "key_openssl.pem"
    cert_path = tmp_path / "cert_openssl.pem"
    res = generate_self_signed_cert_sync(
        "ha.example.com",
        key_path=str(key_path),
        cert_path=str(cert_path),
        key_bits=2048,
        valid_days=365,
    )
    assert res["common_name"] == "ha.example.com"
    assert key_path.exists()
    assert cert_path.exists()
    assert "BEGIN CERTIFICATE" in cert_path.read_text(encoding="utf-8")
