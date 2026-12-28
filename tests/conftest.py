import asyncio
import json
import re
import sys
from pathlib import Path

import pytest
from mcp import Client
from pytest_bdd import given, parsers, then, when

sys.path.insert(0, str(Path(__file__).parent))

from fakesite import Car, FakeSite  # noqa: E402

from spoticar_mcp import server  # noqa: E402
from spoticar_mcp.fetch import Fetcher  # noqa: E402
from spoticar_mcp.index import PathIndex  # noqa: E402


async def _no_sleep(_s):
    return None


@pytest.fixture(autouse=True)
def private_index(monkeypatch, tmp_path):
    """No test may read or write the user's real ~/.cache index."""
    monkeypatch.setenv("SPOTICAR_MCP_CACHE_DIR", str(tmp_path / "cache"))
    monkeypatch.setattr(server, "_paths", PathIndex(tmp_path / "cache" / "paths.json"))


@pytest.fixture
def site(monkeypatch, tmp_path):
    holder = FakeSite([])
    holder.index_file = tmp_path / "paths.json"
    monkeypatch.setattr(server, "fetcher", Fetcher(transport=holder.transport(), sleep=_no_sleep))
    monkeypatch.setattr(server, "_paths", PathIndex(holder.index_file))
    return holder


@given("the server restarts")
def restart(site, monkeypatch):
    monkeypatch.setattr(server, "fetcher", Fetcher(transport=site.transport(), sleep=_no_sleep))
    monkeypatch.setattr(server, "_paths", PathIndex(site.index_file))


def call(tool, args):
    async def go():
        async with Client(server.server) as client:
            res = await client.call_tool(tool, args)
            text = res.content[0].text
            return {"error": text} if res.is_error else json.loads(text)

    return asyncio.run(go())


@pytest.fixture
def ctx():
    return {}


@given("the Spoticar stock")
def stock(site, datatable):
    head, *rows = datatable
    for row in rows:
        r = dict(zip(head, row))
        site.cars.append(
            Car(
                id=r["id"], make=r["make"], model=r["model"], version=r["version"], fuel=r["fuel"],
                price=int(r["price"]), km=int(r["km"]), year=int(r["year"]), dealer=r["dealer"],
                city=r["city"], lat=float(r["lat"]), lon=float(r["lon"]),
            )
        )


# --- search_cars -----------------------------------------------------------

ARG_PATTERNS = [
    (r'fuel "([^"]*)"', lambda m: {"fuel": m.group(1)}),
    (r'postcode "([^"]*)"', lambda m: {"postcode": m.group(1)}),
    (r"radius (\d+)", lambda m: {"radius_km": float(m.group(1))}),
    (r'model "([^"]*)"', lambda m: {"model": m.group(1)}),
    (r'make "([^"]*)"', lambda m: {"make": m.group(1)}),
    (r"limit (\d+)", lambda m: {"limit": int(m.group(1))}),
    (r"price (\d+) to (\d+)", lambda m: {"price_min": int(m.group(1)), "price_max": int(m.group(2))}),
    (r"year (\d+) to (\d+)", lambda m: {"year_min": int(m.group(1)), "year_max": int(m.group(2))}),
    (r"at most (\d+) km", lambda m: {"km_max": int(m.group(1))}),
    (r"at most (\d+) page", lambda m: {"max_pages": int(m.group(1))}),
    (r"stellantis only", lambda m: {"stellantis_only": True}),
    (r"without expected cars", lambda m: {"exclude_expected": True}),
    (r"heat pump in the title", lambda m: {"heat_pump": True}),
    (r"tow hitch in the title", lambda m: {"tow_hitch": True}),
    (r"360 camera in the title", lambda m: {"camera_360": True}),
]


def parse_args(text):
    args = {}
    for pat, fn in ARG_PATTERNS:
        for m in re.finditer(pat, text):
            args.update(fn(m))
    return args


@given(parsers.parse('the site ignores the "{key}" filter'))
def ignores(site, key):
    site.ignored_filters.add(key)


@given(parsers.parse("the site shows {n:d} car per page"))
def page_size(site, n):
    site.page_size = n


@given("the site ignores every filter except fuel")
def ignores_all_but_fuel(site):
    site.ignored_filters |= {"brand", "min_price", "max_price", "min_year", "max_km"}


@given(parsers.parse("the site reports {n:d} more cars than it shows"))
def over_reports(site, n):
    site.count_offset = n


@given("the site keeps returning the first page")
def repeat(site):
    site.repeat_pages = True


@given("I searched for electric cars")
def searched(site, ctx):
    ctx["search"] = call("search_cars", {"fuel": "elektrisch"})


@when(parsers.re(r"I search with (?P<text>.+)"))
def search(site, ctx, text):
    ctx["search"] = call("search_cars", parse_args(text))


@then(parsers.parse("I get the cars {ids} in that order"))
def cars_in_order(ctx, ids):
    assert "error" not in ctx["search"], ctx["search"]
    assert [c["id"] for c in ctx["search"]["cars"]] == [i.strip() for i in ids.split(",")]


@then(parsers.parse("I get {n:d} cars"))
def n_cars(ctx, n):
    assert ctx["search"]["count"] == n


@then("every car has a distance in km")
def has_distance(ctx):
    assert all(isinstance(c["distance_km"], float) for c in ctx["search"]["cars"])
    assert ctx["search"]["origin"]["postcode"] == "2590"


@then("every car is marked as Stellantis")
def all_stellantis(ctx):
    assert all(c["stellantis"] for c in ctx["search"]["cars"])


@then(parsers.parse('the site was asked for {key} "{value}"'))
def site_asked(site, key, value):
    name = {"fuel": "energy", "brand": "brand"}[key]
    assert any(any(k.endswith(f"[{name}]") and v == value for k, v in u.params.multi_items()) for u in site.requests)


@then(parsers.parse("the result reports {n:d} cars on the site"))
def site_total(ctx, n):
    assert ctx["search"]["site_total_for_filters"] == n


@then(parsers.parse('the first car\'s dealer is "{name}" in "{city}"'))
def first_dealer(ctx, name, city):
    d = ctx["search"]["cars"][0]["dealer"]
    assert (d["name"], d["city"]) == (name, city)


@then(parsers.parse("at most {n:d} result pages were fetched"))
def pages_fetched(site, n):
    assert sum(1 for u in site.requests if u.path == "/nl/occasiewagen-kopen") <= n


@then(parsers.parse("the result reports {n:d} missing cars with a warning"))
def missing_warn(ctx, n):
    assert ctx["search"]["missing"] == n
    assert str(n) in ctx["search"]["warning"]


@then(parsers.parse("the result reports {n:d} missing cars with a warning about {word}"))
def missing_warn_about(ctx, n, word):
    assert ctx["search"]["missing"] == n
    assert word in ctx["search"]["warning"]


@then(parsers.parse("the result reports {n:d} missing cars without a warning"))
def missing_none(ctx, n):
    assert ctx["search"]["missing"] == n
    assert ctx["search"]["warning"] is None


@then(parsers.re(r"car (?P<car_id>\d+) is (?P<neg>not )?marked as expected"))
def car_expected(ctx, car_id, neg):
    c = next(c for c in ctx["search"]["cars"] if c["id"] == car_id)
    assert c["expected"] is (not neg)


@then(parsers.re(r"the car is (?P<neg>not )?marked as expected"))
def detail_expected(ctx, neg):
    assert ctx["car"]["expected"] is (not neg), ctx["car"]


@then("the result is truncated")
def truncated(ctx):
    assert ctx["search"]["truncated"] is True


@then(parsers.parse('the search fails with "{message}"'))
def search_fails(ctx, message):
    assert message in ctx["search"].get("error", ""), ctx["search"]


# --- get_car ---------------------------------------------------------------


def _car(site, car_id):
    return next(c for c in site.cars if c.id == car_id)


@given(parsers.parse('car {car_id} has the equipment "{items}"'))
def equipment(site, car_id, items):
    _car(site, car_id).equipment = [i.strip() for i in items.split(";")]


@given(parsers.parse("car {car_id} has been sold"))
def sold(site, car_id):
    site.sold.add(car_id)


@when(parsers.parse('I ask for car "{car}"'))
def ask(site, ctx, car):
    ctx["car"] = call("get_car", {"car": car})


@when(parsers.parse("I ask for the URL of car {car_id}"))
def ask_url(site, ctx, car_id):
    ctx["car"] = call("get_car", {"car": "https://www.spoticar.be" + _car(site, car_id).path})


@then(parsers.parse("the car has a {months:d} month warranty"))
def warranty(ctx, months):
    assert ctx["car"]["warranty_months"] == months, ctx["car"]


@then(parsers.parse("the battery state of health is {pct:d} percent"))
def soh(ctx, pct):
    assert ctx["car"]["battery_soh_pct"] == pct


FLAG = {"true": True, "false": False, "unknown": None}


@then(parsers.parse("the flags are heat pump {hp}, tow hitch {tow}, 360 camera {cam}"))
def flags(ctx, hp, tow, cam):
    c = ctx["car"]
    assert (c["heat_pump"], c["tow_hitch"], c["camera_360"]) == (FLAG[hp], FLAG[tow], FLAG[cam])


@then(parsers.parse('the {flag} evidence is "{text}"'))
def evidence(ctx, flag, text):
    key = {"heat pump": "heat_pump", "tow hitch": "tow_hitch", "360 camera": "camera_360"}[flag]
    assert ctx["car"][f"{key}_evidence"] == text, ctx["car"]


@then(parsers.parse("the {flag} evidence is empty"))
def evidence_empty(ctx, flag):
    key = {"heat pump": "heat_pump", "tow hitch": "tow_hitch", "360 camera": "camera_360"}[flag]
    assert ctx["car"][f"{key}_evidence"] is None


@then(parsers.parse("car {car_id} has title flags heat pump {hp}, tow hitch {tow}, 360 camera {cam}"))
def title_flags(ctx, car_id, hp, tow, cam):
    c = next(c for c in ctx["search"]["cars"] if c["id"] == car_id)
    assert c["title_flags"] == {"heat_pump": FLAG[hp], "tow_hitch": FLAG[tow], "camera_360": FLAG[cam]}


@then(parsers.parse('the dealer is "{name}" at "{street}", "{postcode}" "{city}"'))
def dealer(ctx, name, street, postcode, city):
    d = ctx["car"]["dealer"]
    assert (d["name"], d["street"], d["postcode"], d["city"]) == (name, street, postcode, city)


@then(parsers.parse('the request fails with "{message}"'))
def request_fails(ctx, message):
    assert message in ctx["car"].get("error", ""), ctx["car"]
