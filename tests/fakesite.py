"""A small fake spoticar.be for offline tests.

It renders list and detail pages with the same markup the real site uses (see
the saved fixtures in tests/fixtures) and serves them through
httpx.MockTransport.
"""

from __future__ import annotations

import html
import json
import re
from dataclasses import dataclass, field

import httpx

LIST = "/nl/occasiewagen-kopen"
DETAIL = "/nl/acheter-voiture-occasion/"
FUEL_CODES = {"Elektrisch": "ELEC", "Benzine": "ESSENCE", "Diesel": "DIESEL"}


@dataclass
class Car:
    id: str
    make: str
    model: str
    version: str = "Base"
    fuel: str = "Elektrisch"
    price: int = 20000
    km: int = 10000
    year: int = 2024
    month: int = 3
    gearbox: str = "Automatisch"
    warranty: int = 12
    dealer: str = "Spoticar Test Lier"
    city: str = "Lier"
    lat: float | None = 51.13
    lon: float | None = 4.57
    tooltip: bool = False
    equipment: list[str] = field(default_factory=list)
    soh: int | None = 95
    street: str = "Teststraat 1"
    postcode: str = "2500"

    @property
    def slug(self) -> str:
        base = re.sub(r"[^a-z0-9]+", "-", f"{self.make} {self.model} {self.version} {self.city}".lower())
        return f"{base.strip('-')}-{self.id}"

    @property
    def path(self) -> str:
        return DETAIL + self.slug


def card_html(c: Car) -> str:
    teaser = {
        "AP": {
            "vehicles": {
                "brand": c.make[:3].upper(),
                "pricing": {"netPriceInclTax": c.price},
                "presentation": {"longLabel": f"{c.model} {c.version}"},
                "features": {"energyUsed": FUEL_CODES.get(c.fuel, "X"), "maximumPowerHP": 136},
                "state": {"mileage": str(c.km), "firstRegistrationDate": f"{c.year}-{c.month:02d}-01"},
            }
        }
    }
    name = html.escape(c.dealer)
    tip = f'<span class="pdv-tooltip">{name}</span>' if c.tooltip else ""
    geo = (
        f"<span data-geoid='000{c.id[-4:]}' data-lat='{c.lat}' data-long='{c.lon}' data-unit='km' class=\"distance\"></span>"
        if c.lat is not None
        else ""
    )
    return _card(c, teaser, name, tip, geo)


def _card(c: Car, teaser: dict, name: str, tip: str, geo: str) -> str:
    km = f"{c.km:,}".replace(",", " ")
    price = f"{c.price:,}".replace(",", " ")
    return f"""
<div class="vehicle-card   " data-vo-id="9{c.id[-5:]}" data-is-retail-facing="0">
  <a href="{c.path}" class="vehicle-images-link"></a>
  <div class="vehicle-card-warranty"><span class="warranty-text">garantie Spoticar Premium <span>{c.warranty}&nbsp;Maanden</span></span></div>
  <div class="vehicle-card-content">
    <a href="{c.path}" class="vehicle-card-link">
      <div class="vehicle-card-title"><h3>{html.escape(c.make)} {html.escape(c.model)}
        <span class="car-version"> {html.escape(c.version)} </span></h3></div>
      <div class="vehicle-card-subtitle"><div class="vehicle-card-tags characteristics-tags">
        <span class="tag">{km} km</span><span class="tag">{c.fuel}</span>
        <span class="tag">{c.month:02d}-{c.year}</span><span class="tag">{c.gearbox}</span>
      </div></div>
      <div class="vehicle-card-price"><div class="cash"><span class="price-value">{price} €</span></div>
        <input type="hidden" class="multiple_teaser_data" value="{html.escape(json.dumps(teaser))}">
      </div>
    </a>
  </div>
  <div class="vehicle-card-footer">
    <div class="vehicle-card-dealer"><a href="/nl/verkooppunten/{c.city.lower()}-000{c.id[-4:]}" class="dealer-link">
      <div class="dealer-address">
        <span class="address-name">{name}{tip}</span>
        <span>{html.escape(c.city)}</span>
        {geo}
      </div></a></div>
    <div class="vehicle-card-tags"><span class="tag">NEW</span></div>
  </div>
</div>"""


def list_html(cards: list[Car], count: int, page: int, last_page: int, filters: list[dict]) -> str:
    settings = {"count": count, "search_page": page, "last_page": last_page, "search_filters": filters}
    body = "".join(card_html(c) for c in cards)
    return (
        "<html><body>"
        f'<script type="application/json" data-drupal-selector="drupal-settings-json">{json.dumps(settings)}</script>'
        f'<div class="teaser-part">{body}</div></body></html>'
    )


def detail_html(c: Car) -> str:
    dl = [
        {
            "vehiclePriceFinal": c.price,
            "vehicleKm": c.km,
            "dl_vehicle_ID": f"BE_TEST_{c.id}",
            "vehicleRegistration": f"{c.year}-{c.month:02d}-01",
            "vehicleWarranty": f"Spoticar Premium ({c.warranty})",
            "edealerName": c.dealer.lower(),
            "edealerSiteGeo": "0000001234",
            "edealerIDLocal": "BE0TEST",
            "edealerCity": c.city.lower(),
            "edealerAddress": c.street.upper() + "  ",
            "edealerPostalCode": c.postcode,
        }
    ]

    def spec(k: str, v: str) -> str:
        return (
            '<div class="characteristic-content-element"><div class="key-point-label">'
            f'<div class="title-container">{k}</div></div><div class="key-point-value">{v}'
            '<div class="modal">Uitleg die niet in de waarde hoort</div></div></div>'
        )

    specs = [
        spec("Inschrijvingsdatum", f"{c.month:02d}/{c.year}"),
        spec("Jaar Model", str(c.year)),
        spec("Kilometerstand", f"{c.km} km"),
        spec("Brandstof", c.fuel),
        spec("Versnellingsbak", c.gearbox),
        spec("DIN vermogen", "136 ch"),
        spec("Kleur", "Blauw"),
        spec("Aantal deuren", "5"),
        spec("Zitplaatsen", "5"),
        spec("Categorie", "SUV"),
        spec("Elektrische actieradius in gecombineerde cyclus", "400 Km"),
    ]
    if c.soh is not None:
        specs.insert(0, spec("State of health van de batterij (SOH)", f"{c.soh}%"))
    eq = "".join(f'<li class="equipment-item">{html.escape(e)}</li>' for e in c.equipment)
    lat = c.lat if c.lat is not None else 0
    lon = c.lon if c.lon is not None else 0
    return f"""<html><head><script>var dataLayer = {json.dumps(dl)};</script></head><body>
<h1 class="hybrid-page-sidebar-title"><span class="title title-brand-model">{html.escape(c.make)} {html.escape(c.model)}</span>
<div class="sub-title title-finition">{html.escape(c.version)}</div></h1>
<div class="tag warranty-tag">Spoticar Premium {c.warranty} Maanden</div>
{''.join(specs)}
<div class="equipments-content-list"><div class="filter-section">
<div class="filter-header"><span class="filter-title">Psa.other_equipment</span></div>
<div class="filter-content"><ul>{eq}</ul></div></div></div>
<p><span class="pdv-label" title="POS name">{html.escape(c.dealer)}</span><br>
<a href="https://www.google.com/maps?q={lat},{lon}" class="gtm-pdv-adresse"><span>{html.escape(c.street)}</span></a></p>
</body></html>"""


class FakeSite:
    """Serves a stock of cars like spoticar.be does."""

    def __init__(self, cars: list[Car], page_size: int = 3) -> None:
        self.cars = cars
        self.page_size = page_size
        self.ignored_filters: set[str] = set()
        self.repeat_pages = False
        self.count_offset = 0
        self.sold: set[str] = set()
        self.requests: list[httpx.URL] = []

    def transport(self) -> httpx.MockTransport:
        return httpx.MockTransport(self.handle)

    def _filters(self, params: httpx.QueryParams) -> list[dict]:
        out = []
        for k, v in params.multi_items():
            m = re.fullmatch(r"filters\[(\d+)\]\[(\w+)\]", k)
            if m:
                out.append((int(m.group(1)), m.group(2), v))
        return [{k: v} for _, k, v in sorted(out)]

    def _match(self, c: Car, key: str, value: str) -> bool:
        if key in self.ignored_filters:
            return True
        return {
            "energy": lambda: c.fuel.lower() == value,
            "brand": lambda: c.make.lower() == value,
            "min_price": lambda: c.price >= int(value),
            "max_price": lambda: c.price <= int(value),
            "min_year": lambda: c.year >= int(value),
            "max_km": lambda: c.km <= int(value),
        }.get(key, lambda: True)()

    def handle(self, request: httpx.Request) -> httpx.Response:
        self.requests.append(request.url)
        path = request.url.path
        if path == LIST:
            filters = self._filters(request.url.params)
            stock = [c for c in self.cars if all(self._match(c, k, v) for f in filters for k, v in f.items())]
            stock.sort(key=lambda c: c.price)
            page = int(request.url.params.get("page", "1"))
            last = max(1, -(-len(stock) // self.page_size))
            start = 0 if self.repeat_pages else (page - 1) * self.page_size
            chunk = stock[start : start + self.page_size]
            return httpx.Response(200, text=list_html(chunk, len(stock) + self.count_offset, page, last, filters))
        if path.startswith(DETAIL) and path.endswith("-1299999999"):
            return httpx.Response(404, text="gone")
        if path.startswith(DETAIL):
            for c in self.cars:
                if c.path == path:
                    if c.id in self.sold:
                        return httpx.Response(301, headers={"Location": LIST})
                    return httpx.Response(200, text=detail_html(c))
            return httpx.Response(301, headers={"Location": LIST})
        return httpx.Response(404, text="not found")
