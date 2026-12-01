import asyncio
import re
from collections.abc import AsyncIterator, Mapping
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime

import httpx2

from edstem_mcp.config import Settings
from edstem_mcp.errors import AuthError, NotFoundError, UpstreamError

_RETRYABLE_STATUSES = {429, 502, 503, 504}
_RETRY_DELAYS = (0.5, 1.0)
_MAX_RETRY_DELAY = 5.0
_LOGIN_PATHS = {"login", "log-in", "signin", "sign-in"}
_LOGIN_TEXT = re.compile(rb"\b(?:sign[ -]?in|log[ -]?in)\b", re.IGNORECASE)


class EdStemClient:
    def __init__(self, http: httpx2.AsyncClient) -> None:
        self._http = http

    @classmethod
    @asynccontextmanager
    async def open(
        cls, settings: Settings, *, transport: httpx2.AsyncBaseTransport | None = None
    ) -> AsyncIterator["EdStemClient"]:
        async with httpx2.AsyncClient(
            base_url=str(settings.base_url),
            headers={
                "Accept": "application/json",
                "Authorization": f"Bearer {settings.token.get_secret_value()}",
            },
            timeout=settings.timeout_s,
            follow_redirects=False,
            transport=transport,
        ) as http:
            yield cls(http)

    async def get_json(
        self, path: str, *, params: Mapping[str, str | int | bool] | None = None
    ) -> object:
        url = httpx2.URL(path)
        if url.scheme or url.host:
            raise ValueError("EdStem API calls require a relative endpoint path.")

        try:
            response = await self._http.get(url, params=params)
            for fallback_delay in _RETRY_DELAYS:
                if response.status_code not in _RETRYABLE_STATUSES:
                    break
                delay = _retry_delay(response, fallback_delay)
                if delay > _MAX_RETRY_DELAY:
                    break
                await asyncio.sleep(delay)
                response = await self._http.get(url, params=params)
        except httpx2.RequestError as exc:
            raise UpstreamError(
                "Could not complete a request to the EdStem API."
            ) from exc

        if response.is_redirect:
            location = response.headers.get("Location", "").partition("?")[0]
            if _LOGIN_PATHS.intersection(location.lower().split("/")):
                raise AuthError(
                    "EdStem redirected the API request to sign-in. Check EDSTEM_TOKEN."
                )
            raise UpstreamError(
                f"EdStem redirected the API request (HTTP {response.status_code}). Check EDSTEM_BASE_URL."
            )
        error_code = None
        if response.status_code in (400, 403):
            try:
                error = response.json()
            except ValueError:
                error = None
            if isinstance(error, dict):
                error_code = error.get("code")
        if (
            response.status_code == 403
            and error_code == "unknown"
            and path.startswith("courses/")
        ):
            raise NotFoundError(
                "The requested EdStem course was not found or is inaccessible."
            )
        if response.status_code in (401, 403) or error_code == "bad_token":
            raise AuthError(
                "EdStem rejected EDSTEM_TOKEN. Check your personal API key."
            )
        if response.status_code == 404:
            raise NotFoundError("The requested EdStem resource was not found.")
        if not response.is_success:
            raise UpstreamError(f"EdStem returned HTTP {response.status_code}.")

        media_type = (
            response.headers.get("Content-Type", "").partition(";")[0].strip().lower()
        )
        body_start = response.content[:512].lstrip().lower()
        if media_type == "text/html" or body_start.startswith(
            (b"<!doctype html", b"<html")
        ):
            if _LOGIN_TEXT.search(response.content):
                raise AuthError("EdStem returned a sign-in page. Check EDSTEM_TOKEN.")
            raise UpstreamError("EdStem returned HTML instead of API data.")
        try:
            return response.json()
        except ValueError as exc:
            raise UpstreamError("EdStem returned invalid JSON.") from exc


def _retry_delay(response: httpx2.Response, fallback: float) -> float:
    value = response.headers.get("Retry-After", "").strip()
    if value.isascii() and value.isdecimal():
        return float(value)
    if value:
        try:
            retry_at = parsedate_to_datetime(value)
        except ValueError:
            return fallback
        if retry_at.tzinfo is None:
            retry_at = retry_at.replace(tzinfo=UTC)
        return max(0.0, (retry_at - datetime.now(UTC)).total_seconds())
    return fallback
