# spoticar-mcp

[![ci](https://github.com/gjoris/spoticar-mcp/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/gjoris/spoticar-mcp/actions/workflows/ci.yml?query=branch%3Amain)
[![release workflow](https://github.com/gjoris/spoticar-mcp/actions/workflows/release.yml/badge.svg)](https://github.com/gjoris/spoticar-mcp/actions/workflows/release.yml)
[![latest release](https://img.shields.io/github/v/release/gjoris/spoticar-mcp?sort=semver)](https://github.com/gjoris/spoticar-mcp/releases/latest)
[![coverage](https://img.shields.io/badge/coverage-100%25%20line%20%2B%20branch-brightgreen)](CONTRIBUTING.md#how-we-work-tdd-and-bdd)
[![python](https://img.shields.io/badge/python-3.12%2B-blue?logo=python&logoColor=white)](pyproject.toml)
[![license: MIT](https://img.shields.io/github/license/gjoris/spoticar-mcp)](LICENSE)

A read-only [MCP](https://modelcontextprotocol.io) server (stdio) for the used-car stock of
[Spoticar Belgium](https://www.spoticar.be/nl), the used-car programme of Stellantis (Peugeot, Opel,
Citroën, DS, Jeep, Fiat, Alfa Romeo, Lancia, Leapmotor, Abarth). Spoticar dealers also list trade-ins
of other brands.

It scrapes the public website politely. It does not log in, post forms or reserve cars.

## Tools

| Tool | What it does |
|---|---|
| `search_cars` | Searches by `make`, `model`, `fuel`, `price_min`/`price_max`, `year_min`/`year_max`, `km_max`, and `postcode` + `radius_km`. `stellantis_only` drops other brands. `heat_pump`, `tow_hitch` and `camera_360` keep only cars whose title names that option. Each car has `title_flags` and `expected`, which is true when the title says the car hasn't arrived yet ("Verwacht"). `exclude_expected` leaves those cars out. Results are sorted by distance (with a postcode) or by price. |
| `get_car` | Details for one car: `expected`, equipment list, `heat_pump` / `tow_hitch` / `camera_360` flags with `*_evidence`, battery state of health, WLTP range, warranty (`warranty_months`, 12 or 24), and the dealer's street address and coordinates. |

`get_car` takes an id that `search_cars` returned or a full `spoticar.be` car URL. The site needs the
URL slug, so every search stores id → path in `~/.cache/spoticar-mcp/paths.json`. You can move it
with `SPOTICAR_MCP_CACHE_DIR` or `XDG_CACHE_HOME`. A bare id then works in later sessions too, as long
as the car has turned up in some search.

In the equipment flags, `true` means the equipment list or the title names the option. The
`*_evidence` field says which, e.g. `"equipment: Warmtepomp"` or `"title: WP"`. `false` means the
equipment list explicitly says it is absent. `null` means the option isn't mentioned, which says
nothing about whether the car has it. Dealers often list only a few items but put key options in
the title (`… | 4x4 | WP | 360°`).

## Install

Requires [uv](https://docs.astral.sh/uv/).

```bash
git clone https://github.com/gjoris/spoticar-mcp.git
cd spoticar-mcp
uv sync
claude mcp add --scope user spoticar -- uv run --directory "$PWD" spoticar-mcp
```

Example prompt: *"Electric Stellantis cars within 50 km of 2590 Berlaar, under €25,000."*

## How it works

- **Lists:** `GET /nl/occasiewagen-kopen?page=N&sort=price_asc&filters[i][key]=value`. The server sends
  the `energy`, `brand`, `min_price`, `max_price`, `min_year` and `max_km` filters to the site, which
  applies them. It then walks every page, about 11 cars each, and de-duplicates cars by ad id. Each
  card holds the price, km, first registration, fuel, warranty and a JSON blob
  (`multiple_teaser_data`). It also holds the dealer's map pin (`data-lat`/`data-long`).
- **Details:** `GET /nl/acheter-voiture-occasion/<slug>-<id>`. Specs come from the
  characteristics blocks, equipment from the "Alle uitrusting" modal, and the dealer and warranty
  from the page's `dataLayer` JSON and the sales-point block.
- **Distance:** a straight line from the centroid of your postcode to the dealer's map pin.
  Postcode centroids are from [GeoNames](https://www.geonames.org/) (CC BY 4.0) and ship in
  `src/spoticar_mcp/data/be_postcodes.tsv`.
- **Dealer names:** the label mixes the dealer name with its location, e.g. "Spoticar Barto
  Turnhout". `name` has the trailing city removed, `label` keeps the original, and `city` has the
  city. A truncated label is completed from the hidden tooltip.
- **Politeness:** one request at a time, at least 1 s apart (`SPOTICAR_MIN_INTERVAL_S`, default 1.2).
  Responses are cached in memory for 30 min (`SPOTICAR_CACHE_TTL_S`). An unfiltered crawl of the
  whole stock (~5000 cars) is refused.
- **Safety:** downloaded content is untrusted. It is only parsed with BeautifulSoup and `json`, never
  executed. Only `https://www.spoticar.be/nl/acheter-voiture-occasion/<slug>-<id>` pages are
  fetched for details, whether the URL comes from you, a search result or the cache. Redirects are
  followed by hand, at most 5, and never to another host.

## Fragile points

- **Akamai bot protection.** Requests over HTTP/1.1, or without full browser navigation headers
  (`Sec-Fetch-*`, `Accept`, `Accept-Language`, User-Agent), get `403 Access Denied`. The server uses
  HTTP/2 with those headers. It retries on a fresh connection when a request stalls or gets a 403.
  If Akamai tightens its rules, every tool fails.
- **Unstable pagination.** `last_page` differs between requests (39 vs 43 for the same query). Without a
  fixed sort, the order also shifted and a crawl got 426 unique cars out of 429. The server always
  sorts by `price_asc`, and a live run then got 429/429. If cars are still missed, `search_cars`
  says so in `missing` and `warning`.
- **Speed.** All ~429 EVs take about 40 pages, around a minute on a first search. Later searches
  with the same filters come from the cache.
- **HTML structure.** The parser relies on CSS classes (`vehicle-card`, `dealer-address`,
  `key-point-value`, `equipment-item`, `pdv-label`) and on the `dataLayer` and Drupal settings JSON.
  A site redesign breaks it.
- **Model filter.** The model is filtered on our side only, by substring match. The site's own
  `model` filter ignored values such as `e-208`.
- **Sold cars.** A sold car's URL redirects to the search page. `get_car` reports that as "no longer
  online".

## Development

```bash
uv run pytest -q                      # offline: unit tests + BDD scenarios, 100% line+branch gate
uv run python scripts/smoke_stdio.py  # live: tools/list + EVs within 50 km of 2590
```

- Behaviour is specified as Gherkin scenarios in `tests/features/` (pytest-bdd). The steps call
  the tools through a real in-memory MCP client against a fake spoticar.be (`tests/fakesite.py`,
  served with `httpx.MockTransport`).
- Parsers are also tested on real pages saved in `tests/fixtures/`. Third-party API keys in them
  are redacted.
- `pytest` fails below 100% line or branch coverage (`--cov-fail-under=100`, `--cov-branch`).

See [CONTRIBUTING.md](CONTRIBUTING.md) for the TDD/BDD workflow and the release process, and
[CHANGELOG.md](CHANGELOG.md) for what changed.

## License

MIT. Not affiliated with Stellantis or Spoticar.
