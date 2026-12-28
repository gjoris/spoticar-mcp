"""Fetcher behaviour: throttle, cache, retries and error mapping (offline)."""

import asyncio

import httpx
import pytest

from spoticar_mcp.fetch import Fetcher, FetchError


class Clock:
    def __init__(self):
        self.t = 1000.0
        self.sleeps: list[float] = []

    def now(self):
        return self.t

    async def sleep(self, s):
        self.sleeps.append(round(s, 3))
        self.t += s


def make(handler, **kw):
    clock = Clock()
    f = Fetcher(transport=httpx.MockTransport(handler), clock=clock.now, sleep=clock.sleep, **kw)
    return f, clock


def ok(text="hello"):
    return lambda request: httpx.Response(200, text=text)


async def test_returns_final_path_and_text():
    f, _ = make(ok("<html>x</html>"))
    path, text = await f.get("/nl/a", {"page": "1"})
    assert path == "/nl/a?page=1" and text == "<html>x</html>"


async def test_sends_browser_headers_over_http2_client():
    seen = {}

    def handler(request):
        seen.update(request.headers)
        return httpx.Response(200, text="ok")

    f, _ = make(handler)
    await f.get("/nl")
    assert seen["sec-fetch-mode"] == "navigate"
    assert seen["accept-language"].startswith("nl-BE")
    assert "Chrome" in seen["user-agent"]


async def test_follows_redirect_and_reports_final_path():
    def handler(request):
        if request.url.path == "/old":
            return httpx.Response(301, headers={"Location": "/nl/occasiewagen-kopen"})
        return httpx.Response(200, text="list")

    f, _ = make(handler)
    assert await f.get("/old") == ("/nl/occasiewagen-kopen", "list")


async def test_throttles_requests_at_least_min_interval_apart():
    f, clock = make(ok(), min_interval=1.5)
    await f.get("/a")
    clock.t += 0.5
    await f.get("/b")
    assert clock.sleeps == [1.0]


async def test_min_interval_floor_is_one_second():
    f, clock = make(ok(), min_interval=0.1)
    await f.get("/a")
    await f.get("/b")
    assert clock.sleeps == [1.0]


async def test_caches_responses_until_ttl_expires():
    calls = []

    def handler(request):
        calls.append(request.url.path)
        return httpx.Response(200, text=str(len(calls)))

    f, clock = make(handler, cache_ttl=60)
    assert (await f.get("/a"))[1] == "1"
    assert (await f.get("/a"))[1] == "1"
    clock.t += 61
    assert (await f.get("/a"))[1] == "2"
    assert calls == ["/a", "/a"]


async def test_concurrent_identical_requests_hit_the_network_once():
    calls = []

    async def slow(request):
        calls.append(1)
        await asyncio.sleep(0)
        return httpx.Response(200, text="x")

    f, _ = make(slow)
    a, b = await asyncio.gather(f.get("/a"), f.get("/a"))
    assert a == b and len(calls) == 1


async def test_retries_transport_errors_on_a_fresh_connection():
    attempts = []

    def handler(request):
        attempts.append(1)
        if len(attempts) < 3:
            raise httpx.ReadTimeout("stalled", request=request)
        return httpx.Response(200, text="late")

    f, clock = make(handler)
    assert (await f.get("/a"))[1] == "late"
    assert len(attempts) == 3
    assert 2.0 in clock.sleeps and 4.0 in clock.sleeps


async def test_gives_up_after_three_transport_errors():
    def handler(request):
        raise httpx.ConnectError("down", request=request)

    f, _ = make(handler)
    with pytest.raises(FetchError, match="ConnectError"):
        await f.get("/a")


async def test_retries_akamai_403_then_succeeds():
    codes = iter([403, 200])
    f, clock = make(lambda r: httpx.Response(next(codes), text="ok"))
    assert (await f.get("/a"))[1] == "ok"
    assert 3.0 in clock.sleeps


@pytest.mark.parametrize(
    "status,msg",
    [(403, "blocked by spoticar.be"), (429, "HTTP 429"), (404, "not found"), (500, "HTTP 500")],
)
async def test_maps_final_error_status(status, msg):
    f, _ = make(lambda r: httpx.Response(status, text="no"))
    with pytest.raises(FetchError, match=msg):
        await f.get("/a")


async def test_rejects_oversized_response():
    f, _ = make(ok("x" * 20), max_bytes=10)
    with pytest.raises(FetchError, match="too large"):
        await f.get("/a")


async def test_errors_are_not_cached():
    codes = iter([404, 200])
    f, _ = make(lambda r: httpx.Response(next(codes), text="ok"))
    with pytest.raises(FetchError):
        await f.get("/a")
    assert (await f.get("/a"))[1] == "ok"
