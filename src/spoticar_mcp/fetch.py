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
MIN_INTERVAL_S = max(1.0, float(os.environ.get("SPOTICAR_MIN_INTERVAL_S", "1.2")))
CACHE_TTL_S = float(os.environ.get("SPOTICAR_CACHE_TTL_S", "1800"))
MAX_BYTES = 10 * 1024 * 1024  # list pages are ~50 kB, home ~1 MB


class FetchError(RuntimeError):
    pass


class Fetcher:
    def __init__(self, base_url: str = BASE_URL) -> None:
        self.base_url = base_url
        self._client: httpx.AsyncClient | None = None
        self._lock = asyncio.Lock()
        self._last = 0.0
        self._cache: dict[str, tuple[float, str, str]] = {}

    def _get_client(self) -> httpx.AsyncClient:
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self.base_url,
                http2=True,
                headers=BROWSER_HEADERS,
                timeout=httpx.Timeout(20.0, connect=10.0),
                follow_redirects=True,
            )
        return self._client

    async def _reset_client(self) -> None:
        if self._client is not None:
            try:
                await self._client.aclose()
            except Exception:
                pass
            self._client = None

    async def get(self, path: str, params: dict[str, str] | None = None) -> tuple[str, str]:
        """Return (final_url_path, text). Raises FetchError on non-200."""
        url = httpx.URL(path, params=params or {})
        key = str(url)
        hit = self._cache.get(key)
        if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
            return hit[1], hit[2]
        async with self._lock:
            hit = self._cache.get(key)
            if hit and time.monotonic() - hit[0] < CACHE_TTL_S:
                return hit[1], hit[2]
            resp = None
            for attempt in range(3):
                wait = MIN_INTERVAL_S - (time.monotonic() - self._last)
                if wait > 0:
                    await asyncio.sleep(wait)
                try:
                    resp = await self._get_client().get(url)
                except httpx.TransportError as e:
                    # Akamai sometimes stalls a reused HTTP/2 connection;
                    # drop it and retry on a fresh one.
                    await self._reset_client()
                    if attempt == 2:
                        raise FetchError(f"{type(e).__name__} for {key}") from e
                    await asyncio.sleep(2.0 * (attempt + 1))
                    continue
                finally:
                    self._last = time.monotonic()
                # Akamai occasionally answers 403 to an otherwise accepted
                # client; a slower retry on a fresh connection usually works.
                if resp.status_code in (403, 429, 503) and attempt < 2:
                    await self._reset_client()
                    await asyncio.sleep(3.0 * (attempt + 1))
                    continue
                break
            assert resp is not None
            if resp.status_code == 404:
                raise FetchError(f"not found: {key}")
            if resp.status_code == 403:
                raise FetchError(f"blocked by spoticar.be (HTTP 403, Akamai) for {key}")
            if resp.status_code != 200:
                raise FetchError(f"HTTP {resp.status_code} for {key}")
            if len(resp.content) > MAX_BYTES:
                raise FetchError(f"response too large for {key}")
            final_path = resp.url.raw_path.decode("ascii", "replace")
            text = resp.text
            self._cache[key] = (time.monotonic(), final_path, text)
            return final_path, text
