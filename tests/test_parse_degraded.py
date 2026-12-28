"""How the parsers degrade when the site's markup is incomplete or changes."""

import json

from bs4 import BeautifulSoup

from spoticar_mcp import parse

DETAIL = "/nl/acheter-voiture-occasion/x-1200000009"


def card(inner: str):
    soup = BeautifulSoup(f'<div class="vehicle-card" data-vo-id="1">{inner}</div>', "html.parser")
    return soup.div


LINK = f'<a href="{DETAIL}?x=1"></a>'


def teaser(obj) -> str:
    from html import escape

    return f'<input class="multiple_teaser_data" value="{escape(json.dumps(obj))}">'


def test_helpers_handle_missing_values():
    assert parse._first_text(None) == ""
    assert parse._first_text(BeautifulSoup("<b> </b>", "html.parser").b) == ""
    assert parse._int(None) is None and parse._int("geen") is None
    assert parse._float("abc") is None and parse._float(None) is None
    assert parse.ad_id_from_path("/nl/acheter-voiture-occasion/zonder-id") is None


def test_split_dealer_keeps_name_when_only_the_city_remains():
    assert parse.split_dealer("- Lier", "Lier")["name"] == "- Lier"


def test_card_without_car_link_or_id_is_skipped():
    assert parse.parse_card(card("<h3>Peugeot 208</h3>")) is None
    assert parse.parse_card(card('<a href="/nl/acheter-voiture-occasion/geen-id"></a>')) is None


def test_card_falls_back_to_teaser_json_for_price_km_and_year():
    c = parse.parse_card(
        card(LINK + "<h3>Alfa Romeo Junior</h3>"
             + teaser({"AP": {"vehicles": {"pricing": {"netPriceInclTax": 28650},
                                           "state": {"mileage": "9875", "firstRegistrationDate": "2024-05-01"},
                                           "features": {"energyUsed": "ELEC"}}}}))
    )
    assert (c["make"], c["model"]) == ("Alfa Romeo", "Junior")
    assert (c["price_eur"], c["km"], c["year"]) == (28650, 9875, 2024)
    assert c["fuel"] == "elektrisch" and c["version"] is None
    assert c["dealer"] is None and c["warranty_months"] is None
    assert c["url"] == "https://www.spoticar.be" + DETAIL


def test_card_with_broken_or_foreign_teaser_json():
    bad = '<input class="multiple_teaser_data" value="{not json">'
    assert parse.parse_card(card(LINK + bad))["price_eur"] is None
    assert parse.parse_card(card(LINK + teaser({"AP": {"other": 1}})))["km"] is None
    assert parse.parse_card(card(LINK + '<input class="multiple_teaser_data" value="">'))["km"] is None


def test_card_without_title_and_dealer_details():
    c = parse.parse_card(card(LINK + '<div class="dealer-address"><span>Lier</span></div>'))
    assert c["make"] is None and c["model"] is None
    assert c["dealer"] == {"name": "", "label": "", "city": "Lier", "geo_id": None, "lat": None,
                           "lon": None, "url": None}


def test_card_with_unparseable_coordinates():
    c = parse.parse_card(card(LINK + '<div class="dealer-address"><span class="address-name">X</span>'
                                     "<span data-lat='n/a' data-long='' data-geoid='1'></span></div>"))
    assert c["dealer"]["lat"] is None and c["dealer"]["city"] == ""


def test_list_without_settings_or_with_broken_settings():
    page = '<div class="vehicle-card" data-vo-id="1"><h3>x</h3></div>'
    assert parse.parse_list(page) == {"count": None, "last_page": None, "page": None,
                                      "applied_filters": None, "cards": []}
    broken = '<script type="application/json" data-drupal-selector="drupal-settings-json">{oops</script>'
    assert parse.parse_list(broken)["count"] is None


def test_detail_without_datalayer_falls_back_to_visible_markup():
    page = """<h1><span class="title-brand-model">Opel Corsa</span></h1>
    <div class="total-price-value">18 900 €</div>
    <div class="warranty-tag">Spoticar Advanced 12 Maanden</div>
    <div class="equipments-content-list">
      <div class="filter-section"><ul><li class="equipment-item">Trekhaak: zonder</li></ul></div>
      <div class="filter-section"><span class="filter-title">Leeg</span><ul></ul></div>
    </div>
    <a class="gtm-pdv-adresse" href="https://www.google.com/maps?q=onbekend">adres</a>"""
    d = parse.parse_detail(page, DETAIL)
    assert d["price_eur"] == 18900 and d["warranty_months"] == 12
    assert d["equipment"] == {"Overig": ["Trekhaak: zonder"]}
    assert d["tow_hitch"] is False
    assert d["dealer"]["name"] is None and "lat" not in d["dealer"]
    assert d["km"] is None and d["battery_soh_pct"] is None


def test_detail_with_broken_or_unexpected_datalayer():
    assert parse.parse_detail("<script>var dataLayer = [oops</script>", DETAIL)["reference"] is None
    assert parse.parse_detail('<script>var dataLayer = {"a": 1};</script>', DETAIL)["reference"] is None


def test_detail_uses_datalayer_dealer_name_without_sales_point_block():
    page = '<script>var dataLayer = [{"edealerName": "spoticar x lier", "edealerCity": "lier"}];</script>'
    assert parse.parse_detail(page, DETAIL)["dealer"]["name"] == "spoticar x"
