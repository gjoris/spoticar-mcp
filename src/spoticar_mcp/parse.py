"""Parsers for spoticar.be list and detail pages.

Input is untrusted HTML from a third-party site. It is only parsed with
BeautifulSoup / json.loads; nothing in it is ever executed or evaluated.
"""

from __future__ import annotations

import html
import json
import re
from urllib.parse import urlsplit
from typing import Any

from bs4 import BeautifulSoup, Tag

AD_ID_RE = re.compile(r"-(\d{6,})$")
SITE_HOST = "www.spoticar.be"
DETAIL_PREFIX = "/nl/acheter-voiture-occasion/"
SAFE_DETAIL_RE = re.compile(r"/nl/acheter-voiture-occasion/[a-z0-9-]+-\d{6,}", re.I)
SETTINGS_SELECTOR = {"data-drupal-selector": "drupal-settings-json"}

FUEL_LABELS = {
    "ELEC": "elektrisch",
    "ESSENCE": "benzine",
    "DIESEL": "diesel",
    "HYBRIDE": "hybrid",
    "HYBRIDE_RECHARGEABLE": "oplaadbare hybride",
}


def _text(node: Tag | None) -> str:
    if node is None:
        return ""
    return re.sub(r"\s+", " ", node.get_text(" ", strip=True)).strip()


def _first_text(node: Tag | None) -> str:
    """First non-empty text of a node; skips info-modal text that follows."""
    if node is None:
        return ""
    for t in node.stripped_strings:
        return re.sub(r"\s+", " ", t)
    return ""


def _int(s: str | None) -> int | None:
    if s is None:
        return None
    digits = re.sub(r"[^\d]", "", str(s))
    return int(digits) if digits else None


def _float(s: Any) -> float | None:
    try:
        return float(s)
    except (TypeError, ValueError):
        return None


def safe_detail_path(href: str) -> str | None:
    """Return the path of a spoticar.be car page, or None if `href` points
    anywhere else (other host, scheme, language, or odd path segments)."""
    parts = urlsplit(href.strip())
    if parts.scheme or parts.netloc:
        if parts.scheme != "https" or parts.netloc.lower() != SITE_HOST:
            return None
    if not SAFE_DETAIL_RE.fullmatch(parts.path):
        return None
    return parts.path


def ad_id_from_path(path: str) -> str | None:
    m = AD_ID_RE.search(path.rstrip("/").split("?")[0])
    return m.group(1) if m else None


def split_dealer(name: str, city: str) -> dict[str, str]:
    """Spoticar dealer labels mix the dealer name with location bits, e.g.
    "Spoticar De Tandt Erpe-Mere" + "Erpe-Mere" or "SPOTICAR STELLANTIS & YOU
    ANTWERPEN". Return the name with a trailing copy of the city removed,
    plus the city on its own."""
    name = re.sub(r"\s+", " ", name).strip()
    city = re.sub(r"\s+", " ", city).strip()
    short = name
    if city:
        pat = re.compile(r"[\s,\-–]+" + re.escape(city) + r"$", re.I)
        cand = pat.sub("", name).strip()
        if cand:
            short = cand
    return {"name": short, "label": name, "city": city}


def _teaser(card: Tag) -> dict[str, Any]:
    node = card.find("input", class_="multiple_teaser_data")
    if not node or not node.get("value"):
        return {}
    try:
        data = json.loads(html.unescape(str(node["value"])))
    except json.JSONDecodeError:
        return {}
    for v in data.values():
        if isinstance(v, dict) and isinstance(v.get("vehicles"), dict):
            return v["vehicles"]
    return {}


def parse_card(card: Tag) -> dict[str, Any] | None:
    link = card.find("a", href=re.compile(r"/acheter-voiture-occasion/"))
    if not link:
        return None
    path = safe_detail_path(str(link["href"]))
    if not path:
        return None
    ad_id = ad_id_from_path(path)
    h3 = card.find("h3")
    version = _text(h3.find("span", class_="car-version")) if h3 else ""
    make_model = _text(h3)
    if version and make_model.endswith(version):
        make_model = make_model[: -len(version)].strip()
    tags = [_text(t) for t in card.select(".vehicle-card-subtitle .tag")]
    km = year = month = None
    fuel = gearbox = None
    for t in tags:
        if re.fullmatch(r"[\d\s.]+km", t):
            km = _int(t)
        elif m := re.fullmatch(r"(\d{2})-(\d{4})", t):
            month, year = int(m.group(1)), int(m.group(2))
        elif t.lower() in ("automatisch", "handgeschakeld"):
            gearbox = t
        elif fuel is None:
            fuel = t
    price = _int(_text(card.select_one(".vehicle-card-price .cash .price-value")))
    warranty_txt = _text(card.select_one(".warranty-text"))
    wm = re.search(r"(\d+)\s*Maand", warranty_txt)

    teaser = _teaser(card)
    state = teaser.get("state") or {}
    features = teaser.get("features") or {}
    pricing = teaser.get("pricing") or {}
    if price is None:
        price = _int(str(pricing.get("netPriceInclTax") or "")) or None
    if km is None:
        km = _int(state.get("mileage"))
    first_reg = state.get("firstRegistrationDate")
    if year is None and first_reg and re.match(r"\d{4}", first_reg):
        year = int(first_reg[:4])

    dealer: dict[str, Any] | None = None
    addr = card.select_one(".dealer-address")
    if addr:
        name_node = addr.select_one(".address-name")
        name = ""
        if name_node is not None:
            # Long names are truncated in the visible text; the full name sits
            # in a nested tooltip span (which would otherwise be duplicated).
            tip = name_node.select_one(".pdv-tooltip")
            if tip is not None:
                name = _text(tip)
                tip.extract()
            name = name or _text(name_node)
        spans = [s for s in addr.find_all("span", recursive=False) if "address-name" not in (s.get("class") or [])]
        city = next((_text(s) for s in spans if _text(s) and not s.get("data-lat")), "")
        geo = addr.select_one("[data-lat]")
        dealer = split_dealer(name, city)
        dealer_link = card.select_one("a.dealer-link")
        dealer.update(
            {
                "geo_id": geo.get("data-geoid") if geo else None,
                "lat": _float(geo.get("data-lat")) if geo else None,
                "lon": _float(geo.get("data-long")) if geo else None,
                "url": ("https://www.spoticar.be" + str(dealer_link["href"])) if dealer_link else None,
            }
        )

    make = make_model.split(" ")[0] if make_model else None
    if make_model.lower().startswith("alfa romeo"):
        make = "Alfa Romeo"
    model = make_model[len(make) :].strip() if make else None
    tag_labels = [_text(t) for t in card.select(".vehicle-card-footer .vehicle-card-tags .tag")]
    long_label = (teaser.get("presentation") or {}).get("longLabel")
    flags = equipment_flags([], f"{make_model} {version} {long_label or ''}")
    return {
        "id": ad_id,
        "vo_id": card.get("data-vo-id"),
        "make": make,
        "model": model,
        "version": version or None,
        "title": f"{make_model} {version}".strip(),
        "long_label": long_label,
        "price_eur": price,
        "km": km,
        "year": year,
        "month": month,
        "first_registration": first_reg,
        "fuel": fuel or FUEL_LABELS.get(str(features.get("energyUsed"))),
        "fuel_code": features.get("energyUsed"),
        "gearbox": gearbox,
        "power_hp": features.get("maximumPowerHP"),
        "warranty": warranty_txt or None,
        "warranty_months": int(wm.group(1)) if wm else None,
        "labels": [t for t in tag_labels if t],
        "title_flags": {k: v[0] for k, v in flags.items()},
        "expected": is_expected(f"{version} {long_label or ''}"),
        "dealer": dealer,
        "url": "https://www.spoticar.be" + path,
    }


def parse_list(page: str) -> dict[str, Any]:
    soup = BeautifulSoup(page, "html.parser")
    cards = []
    for node in soup.select("div.vehicle-card[data-vo-id]"):
        c = parse_card(node)
        if c:
            cards.append(c)
    settings = {}
    node = soup.find("script", attrs=SETTINGS_SELECTOR)
    if node and node.string:
        try:
            settings = json.loads(node.string)
        except json.JSONDecodeError:
            settings = {}
    return {
        "count": settings.get("count"),
        "last_page": settings.get("last_page"),
        "page": settings.get("search_page"),
        "applied_filters": settings.get("search_filters"),
        "cards": cards,
    }


def _datalayer(page: str) -> dict[str, Any]:
    m = re.search(r"var dataLayer\s*=\s*", page)
    if not m:
        return {}
    try:
        obj, _ = json.JSONDecoder().raw_decode(page, m.end())
    except json.JSONDecodeError:
        return {}
    if isinstance(obj, list) and obj and isinstance(obj[0], dict):
        return obj[0]
    return {}


HEAT_PUMP_RE = re.compile(r"warmtepomp|pompe [àa] chaleur|heat ?pump|w[äa]rmepumpe", re.I)
TOW_RE = re.compile(r"trekhaak|attelage|tow ?(bar|hook|hitch)|anhängerkupplung", re.I)
CAM360_RE = re.compile(r"360|vision ?panoramique|surround ?view|rondomzicht|bird'?s? ?eye", re.I)


EXPECTED_RE = re.compile(r"\bverwacht\b|\bin aankomst\b|\ben arrivage\b|\bbient[ôo]t disponible\b", re.I)


def is_expected(text: str) -> bool:
    """Dealers mark cars that have not arrived yet in the title ("... GS Verwacht")."""
    return bool(EXPECTED_RE.search(text))


HEAT_PUMP_TITLE_RE = re.compile(r"\bWP\b|warmtepomp|heat ?pump|pompe [àa] chaleur", re.I)
CAM360_TITLE_RE = re.compile(r"\b360\b")
FLAG_RULES = {
    "heat_pump": (HEAT_PUMP_RE, HEAT_PUMP_TITLE_RE),
    "tow_hitch": (TOW_RE, TOW_RE),
    "camera_360": (CAM360_RE, CAM360_TITLE_RE),
}


def equipment_flags(items: list[str], title: str) -> dict[str, tuple[bool | None, str | None]]:
    """(value, evidence) per option. The equipment list wins over the title;
    the title only ever proves presence (dealers put key options in it)."""
    out: dict[str, tuple[bool | None, str | None]] = {}
    for key, (eq_rx, title_rx) in FLAG_RULES.items():
        value = _flag(items, eq_rx)
        if value is not None:
            hit = next(i for i in items if eq_rx.search(i))
            out[key] = (value, f"equipment: {hit}")
        elif m := title_rx.search(title):
            out[key] = (True, f"title: {m.group(0)}")
        else:
            out[key] = (None, None)
    return out


def _flag(items: list[str], rx: re.Pattern[str]) -> bool | None:
    hits = [i for i in items if rx.search(i)]
    if not hits:
        return None  # not listed: unknown, not necessarily absent
    if all(re.search(r"\b(zonder|sans|without|geen)\b", h, re.I) for h in hits):
        return False
    return True


def parse_detail(page: str, final_path: str) -> dict[str, Any]:
    soup = BeautifulSoup(page, "html.parser")
    dl = _datalayer(page)

    specs: dict[str, str] = {}
    for el in soup.select(".characteristic-content-element"):
        k = _text(el.select_one(".key-point-label"))
        v = _first_text(el.select_one(".key-point-value"))
        if k and v and k not in specs:
            specs[k] = v

    equipment: dict[str, list[str]] = {}
    for sec in soup.select(".equipments-content-list .filter-section"):
        cat = _text(sec.select_one(".filter-title")) or "Overig"
        if cat.lower().startswith("psa."):
            cat = "Overige uitrusting"
        items = [_text(li) for li in sec.select("li.equipment-item")]
        items = [i for i in items if i]
        if items:
            equipment.setdefault(cat, []).extend(items)
    flat = [i for v in equipment.values() for i in v]
    # Card-style icons (blind spot, CarPlay, ...) are sometimes the only info.
    icon_labels = [str(img.get("data-title") or img.get("alt") or "") for img in soup.select(".vehicle-card-icons img")]
    search_space = flat + [i for i in icon_labels if i]

    title = _text(soup.select_one("h1 .title-brand-model"))
    version = _text(soup.select_one("h1 .title-finition"))
    warranty_tag = _text(soup.select_one(".warranty-tag"))
    warranty_raw = dl.get("vehicleWarranty") or warranty_tag
    wm = re.search(r"\((\d+)\)", str(dl.get("vehicleWarranty") or "")) or re.search(r"(\d+)\s*Maand", warranty_tag)
    price = dl.get("vehiclePriceFinal")
    if not isinstance(price, int):
        price = _int(_text(soup.select_one(".total-price-value")))

    flags = equipment_flags(search_space, f"{title} {version}")
    soh = specs.get("State of health van de batterij (SOH)")
    dealer = {
        "name": None,
        "street": (str(dl.get("edealerAddress") or "").strip() or None),
        "postcode": (str(dl.get("edealerPostalCode") or "").strip() or None),
        "city": (str(dl.get("edealerCity") or "").strip().title() or None),
        "dealer_id": dl.get("edealerIDLocal") or None,
        "geo_id": dl.get("edealerSiteGeo") or None,
    }
    raw_name = str(dl.get("edealerName") or "")
    label = soup.select_one(".pdv-label")
    if label is not None and _text(label):
        raw_name = _text(label)
    maps = soup.select_one("a.gtm-pdv-adresse[href*='maps?q=']")
    if maps is not None:
        m = re.search(r"q=(-?\d+\.\d+),(-?\d+\.\d+)", str(maps["href"]))
        if m:
            dealer["lat"], dealer["lon"] = float(m.group(1)), float(m.group(2))
    if raw_name:
        d = split_dealer(raw_name, dealer["city"] or "")
        dealer["name"] = d["name"]
        dealer["label"] = d["label"]

    ad_id = ad_id_from_path(final_path)
    return {
        "id": ad_id,
        "reference": dl.get("dl_vehicle_ID") or specs.get("Referentie van de advertentie"),
        "title": f"{title} {version}".strip(),
        "make_model": title or None,
        "version": version or None,
        "price_eur": price,
        "km": dl.get("vehicleKm") if isinstance(dl.get("vehicleKm"), int) else _int(specs.get("Kilometerstand")),
        "first_registration": dl.get("vehicleRegistration") or specs.get("Inschrijvingsdatum"),
        "model_year": _int(specs.get("Jaar Model")),
        "fuel": specs.get("Brandstof"),
        "gearbox": specs.get("Versnellingsbak"),
        "power": specs.get("DIN vermogen"),
        "color": specs.get("Kleur"),
        "doors": _int(specs.get("Aantal deuren")),
        "seats": _int(specs.get("Zitplaatsen")),
        "body": specs.get("Categorie"),
        "battery_soh_pct": _int(soh) if soh else None,
        "battery_warranty": specs.get("Tractiebatterij : garantie tot"),
        "wltp_range_km": _int(specs.get("Elektrische actieradius in gecombineerde cyclus")),
        "consumption": specs.get("Elektrisch verbruik in gecombineerde cyclus"),
        "warranty": warranty_tag or warranty_raw or None,
        "warranty_months": int(wm.group(1)) if wm else None,
        "expected": is_expected(version),
        **{k: v[0] for k, v in flags.items()},
        **{f"{k}_evidence": v[1] for k, v in flags.items()},
        "equipment": equipment,
        "equipment_count": len(flat),
        "specs": specs,
        "dealer": dealer,
        "url": "https://www.spoticar.be" + final_path,
    }
