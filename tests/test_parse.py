from pathlib import Path

from spoticar_mcp import geo, parse

FIX = Path(__file__).parent / "fixtures"
DETAIL_PATH = "/nl/acheter-voiture-occasion/peugeot-3008-3-e-3008-210-allure-wilrijk-1200360932"


def test_parse_list_cards_and_meta():
    d = parse.parse_list((FIX / "list_electric_p1.html").read_text("utf-8"))
    assert d["count"] == 429
    assert d["applied_filters"] == [{"energy": "elektrisch"}]
    assert len(d["cards"]) == 11
    c = d["cards"][0]
    assert c["id"] == "1200360932"
    assert (c["make"], c["model"]) == ("Peugeot", "3008")
    assert c["price_eur"] == 39999 and c["km"] == 13333 and c["year"] == 2025
    assert c["fuel"] == "Elektrisch" and c["warranty_months"] == 24
    assert c["dealer"]["name"] == "SPOTICAR STELLANTIS & YOU ANTWERPEN"
    assert c["dealer"]["city"] == "WILRIJK"
    assert abs(c["dealer"]["lat"] - 51.1538) < 0.001
    assert all(x["fuel"] == "Elektrisch" for x in d["cards"])


def test_dealer_name_city_split():
    d = parse.split_dealer("Spoticar Barto Turnhout", "Turnhout")
    assert d == {"name": "Spoticar Barto", "label": "Spoticar Barto Turnhout", "city": "Turnhout"}
    assert parse.split_dealer("SPOTICAR X", "")["name"] == "SPOTICAR X"
    # never strip the whole name
    assert parse.split_dealer("Lier", "Lier")["name"] == "Lier"


def test_parse_detail():
    d = parse.parse_detail((FIX / "detail_e3008.html").read_text("utf-8"), DETAIL_PATH)
    assert d["id"] == "1200360932"
    assert d["price_eur"] == 39999 and d["km"] == 13333
    assert d["warranty_months"] == 24
    assert d["battery_soh_pct"] == 100 and d["wltp_range_km"] == 525
    assert d["battery_warranty"] == "Augustus 2033 of 160000 km"
    assert d["equipment_count"] == 6
    assert d["heat_pump"] is None  # not listed -> unknown
    dl = d["dealer"]
    assert dl["name"] == "SPOTICAR STELLANTIS & YOU ANTWERPEN"
    assert (dl["street"], dl["postcode"], dl["city"]) == ("BOOMSESTEENWEG 894-898", "2610", "Wilrijk")


def test_flags_from_equipment_and_title():
    f = parse.equipment_flags(["Bluetooth", "Trekhaak afneembaar"], "Peugeot 5008 GT | 4x4 | WP | 360°")
    assert f["heat_pump"] == (True, "title: WP")
    assert f["tow_hitch"] == (True, "equipment: Trekhaak afneembaar")
    assert f["camera_360"] == (True, "title: 360")
    assert parse.equipment_flags([], "Opel Corsa-e GS")["heat_pump"] == (None, None)
    assert parse.equipment_flags(["Trekhaak: zonder"], "")["tow_hitch"] == (False, "equipment: Trekhaak: zonder")
    # "WP" must be a separate word, not part of e.g. "WPX"
    assert parse.equipment_flags([], "Fiat 500 WPX")["heat_pump"] == (None, None)
    assert parse.equipment_flags([], "Opel Vivaro 13600 km")["camera_360"] == (None, None)
    assert parse.equipment_flags([], "Opel Mokka warmtepomp")["heat_pump"] == (True, "title: warmtepomp")


def test_flags():
    assert parse._flag(["Warmtepomp"], parse.HEAT_PUMP_RE) is True
    assert parse._flag(["Bluetooth"], parse.HEAT_PUMP_RE) is None
    assert parse._flag(["camera 360°"], parse.CAM360_RE) is True
    assert parse._flag(["Trekhaak afneembaar"], parse.TOW_RE) is True


def test_geo_berlaar():
    place, lat, lon = geo.lookup("2590")
    assert "Berlaar" in place
    assert 30 < geo.haversine_km(lat, lon, 50.8504, 4.3488) < 45  # Berlaar -> Brussels


def test_geo_falls_back_to_nearest_lower_postcode_in_the_same_hundred():
    assert geo.lookup("2591") == geo.lookup("2590")
    assert geo.lookup(" 2590 ")[0] == geo.lookup(2590)[0]
    assert geo.lookup("abc") is None
    assert geo.lookup("0999") is None
