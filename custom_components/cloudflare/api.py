"""Cloudflare API Client."""

from __future__ import annotations

import logging
from typing import Any

import aiohttp

_LOGGER = logging.getLogger(__name__)


from .api_part1 import _CloudflareApiClientPart1Mixin
from .api_part2 import _CloudflareApiClientPart2Mixin


class CloudflareApiClient(_CloudflareApiClientPart1Mixin, _CloudflareApiClientPart2Mixin):
    """Client for Cloudflare API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_token: str | None = None,
        email: str | None = None,
        api_key: str | None = None,
    ) -> None:
        """Initialize the client."""
        self.session = session
        self.api_token = api_token
        self.email = email
        self.api_key = api_key
        self._headers: dict[str, str] = {}

        if api_token:
            self._headers["Authorization"] = f"Bearer {api_token}"
        elif email and api_key:
            self._headers["X-Auth-Email"] = email
            self._headers["X-Auth-Key"] = api_key

        self._headers["Content-Type"] = "application/json"
        self.last_ratelimit: dict[str, Any] = {}





































