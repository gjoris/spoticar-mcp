"""Untrusted hrefs and redirects must never take requests off www.spoticar.be (#7)."""

import httpx
import pytest
from bs4 import BeautifulSoup
from mcp.server.mcpserver.exceptions import ToolError

from spoticar_mcp import parse, server
from spoticar_mcp.fetch import Fetcher, FetchError

GOOD = "/nl/acheter-voiture-occasion/peugeot-208-lier-1200000001"


def card(href):
    html = f'<div class="vehicle-card" data-vo-id="1"><a href="{href}"></a><h3>Peugeot 208</h3></div>'
    return BeautifulSoup(html, "html.parser").div


@pytest.mark.parametrize(
    "href",
    [
        "//evil.example/nl/acheter-voiture-occasion/x-1200000001",
        "https://evil.example/nl/acheter-voiture-occasion/x-1200000001",
        "http://www.spoticar.be/nl/acheter-voiture-occasion/x-1200000001",
        "javascript:alert(1)//acheter-voiture-occasion/x-1200000001",
        "/fr/acheter-voiture-occasion/x-1200000001",
        "/nl/acheter-voiture-occasion/../../admin-1200000001",
    ],
)
def test_cards_with_foreign_or_odd_hrefs_are_skipped(href):
    assert parse.parse_card(card(href)) is None


def test_absolute_spoticar_href_is_reduced_to_its_path():
    c = parse.parse_card(card("https://www.spoticar.be" + GOOD + "?utm=x"))
    assert c["url"] == "https://www.spoticar.be" + GOOD


def test_poisoned_cached_path_is_rejected(monkeypatch):
    monkeypatch.setattr(server, "_paths", {"1200000001": "//evil.example/nl/acheter-voiture-occasion/x-1200000001"})
    # a tampered index file on disk is just as untrusted as a card href
    with pytest.raises(ToolError):
        server._detail_path("1200000001")


async def _no_sleep(_s):
    return None


async def test_fetcher_refuses_redirects_to_another_host():
    hits = []

    def handler(request):
        hits.append(request.url.host)
        if request.url.host == "www.spoticar.be":
            return httpx.Response(302, headers={"Location": "https://evil.example/steal"})
        return httpx.Response(200, text="evil")

    f = Fetcher(transport=httpx.MockTransport(handler), sleep=_no_sleep)
    with pytest.raises(FetchError, match="off www.spoticar.be"):
        await f.get(GOOD)
    assert hits == ["www.spoticar.be"]


async def test_fetcher_gives_up_on_redirect_loops():
    f = Fetcher(transport=httpx.MockTransport(lambda r: httpx.Response(302, headers={"Location": "/loop"})),
                sleep=_no_sleep)
    with pytest.raises(FetchError, match="too many redirects"):
        await f.get("/loop")
