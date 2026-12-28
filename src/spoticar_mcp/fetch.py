"""Polite HTTP access to spoticar.be: one request at a time, >=1 s apart, cached.

spoticar.be sits behind Akamai. Plain clients (curl defaults, HTTP/1.1, or
missing Sec-Fetch headers) get "403 Access Denied"; an HTTP/2 request with a
complete set of browser navigation headers is accepted.

Everything downloaded here is untrusted data. It is only parsed (HTML/JSON),
never executed.
"""

from __future__ import annotations

import asyncio
import os
import time
from collections.abc import Awaitable, Callable

import httpx

BASE_URL = "https://www.spoticar.be"
USER_AGENT = (
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)
BROWSER_HEADERS = {
    "User-Agent": USER_AGENT,
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,image/avif,image/webp,*/*;q=0.8",
    "Accept-Language": "nl-BE,nl;q=0.9,en;q=0.8",
    "Sec-Fetch-Dest": "document",
    "Sec-Fetch-Mode": "navigate",
    "Sec-Fetch-Site": "none",
    "Sec-Fetch-User": "?1",
    "Upgrade-Insecure-Requests": "1",
}
MIN_INTERVAL_S = float(os.environ.get("SPOTICAR_MIN_INTERVAL_S", "1.2"))
CACHE_TTL_S = float(os.environ.get("SPOTICAR_CACHE_TTL_S", "1800"))
MAX_REDIRECTS = 5
MAX_BYTES = 10 * 1024 * 1024  # list pages are ~50 kB, home ~1 MB


class FetchError(RuntimeError):
    pass


class Fetcher:
    def __init__(
        self,
        base_url: str = BASE_URL,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        min_interval: float = MIN_INTERVAL_S,
        cache_ttl: float = CACHE_TTL_S,
        max_bytes: int = MAX_BYTES,
        clock: Callable[[], float] = time.monotonic,
        sleep: Callable[[float], Awaitable[None]] = asyncio.sleep,
    ) -> None:
        self.base_url = base_url
        self._host = httpx.URL(base_url).host
        self._transport = transport
        self._min_interval = max(1.0, min_interval)
        self._ttl = cache_ttl
        self._max_bytes = max_bytes
        self._clock = clock
        self._sleep = sleep
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last: float | None = None
        self._cache: dict[str, tuple[float, str, str]] = {}

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                http2=self._transport is None,
                transport=self._transport,
                headers=BROWSER_HEADERS,
                timeout=httpx.Timeout(20.0, connect=10.0),
                follow_redirects=False,
            )
        return self._client

    async def _reset_client(self) -> None:
        client = self._get_client()
        self._client = None
        await client.aclose()

    def _cached(self, key: str) -> tuple[str, str] | None:
        hit = self._cache.get(key)
        if hit and self._clock() - hit[0] < self._ttl:
            return hit[1], hit[2]
        return None

    async def _throttle(self) -> None:
        if self._last is not None:
            wait = self._min_interval - (self._clock() - self._last)
            if wait > 0:
                await self._sleep(wait)

    async def get(self, path: str, params: dict[str, str] | None = None) -> tuple[str, str]:
        """Return (final_url_path_with_query, text). Raises FetchError on failure."""
        url = httpx.URL(path, params=params or {})
        key = str(url)
        if hit := self._cached(key):
            return hit
        async with self._lock:
            # Another task may have fetched the same URL while we waited.
            if hit := self._cached(key):
                return hit
            resp = await self._request(url, key)
            redirects = 0
            while resp.is_redirect:
                if redirects == MAX_REDIRECTS:
                    raise FetchError(f"too many redirects for {key}")
                # Follow redirects by hand so they can never leave the site.
                nxt = resp.url.join(resp.headers["Location"])
                if nxt.scheme != "https" or nxt.host != self._host:
                    raise FetchError(f"redirect off www.spoticar.be refused for {key}")
                resp = await self._request(nxt, key)
                redirects += 1
            if resp.status_code == 404:
                raise FetchError(f"not found: {key}")
            if resp.status_code == 403:
                raise FetchError(f"blocked by spoticar.be (HTTP 403, Akamai) for {key}")
            if resp.status_code != 200:
                raise FetchError(f"HTTP {resp.status_code} for {key}")
            if len(resp.content) > self._max_bytes:
                raise FetchError(f"response too large for {key}")
            final_path = resp.url.raw_path.decode("ascii", "replace")
            self._cache[key] = (self._clock(), final_path, resp.text)
            return final_path, resp.text

    async def _request(self, url: httpx.URL, key: str) -> httpx.Response:
        attempt = 0
        while True:
            await self._throttle()
            try:
                resp = await self._get_client().get(url)
            except httpx.TransportError as e:
                # Akamai sometimes stalls a reused HTTP/2 connection;
                # drop it and retry on a fresh one.
                self._last = self._clock()
                await self._reset_client()
                if attempt == 2:
                    raise FetchError(f"{type(e).__name__} for {key}") from e
                attempt += 1
                await self._sleep(2.0 * attempt)
                continue
            self._last = self._clock()
            # Akamai occasionally refuses an otherwise accepted client; a
            # slower retry on a fresh connection usually works.
            if resp.status_code in (403, 429, 503) and attempt < 2:
                await self._reset_client()
                attempt += 1
                await self._sleep(3.0 * attempt)
                continue
            return resp
