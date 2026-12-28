# Changelog

All notable changes to this project are documented here. The format follows
[Keep a Changelog](https://keepachangelog.com/en/1.1.0/) and the project uses
[Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [Unreleased]

## [1.0.0] - 2026-12-28

### Added
- `search_cars`: filters on make, model, fuel, price, registration year, mileage, and postcode +
  radius. Distance is measured from the postcode centroid to the dealer's map pin. Also
  `stellantis_only`, `exclude_expected`, and title-based `heat_pump` / `tow_hitch` / `camera_360`.
  Each search reports `missing` and gives a `warning` on incomplete crawls (#4, #5, #2).
- `get_car`: equipment, flags with `*_evidence`, battery state of health, WLTP range, warranty months,
  dealer address and coordinates, and `expected` (#2, #5).
- An on-disk id → URL index, so a bare car id works across sessions (#3).
- Polite fetching: HTTP/2 with browser headers (needed for Akamai), at least 1 s between requests,
  a 30 min cache, and retries on a fresh connection.
- Offline test suite: BDD scenarios, unit tests and saved pages, with 100% line and branch coverage
  enforced in CI (#1).
- Release workflow, CONTRIBUTING guide and this changelog (#6).

### Security
- Only `https://www.spoticar.be` car paths are fetched. Redirects off the site are refused (#7).

### Fixed
- Argument errors reach the client as `ToolError` instead of a generic failure (#1).

[Unreleased]: https://github.com/gjoris/spoticar-mcp/compare/v1.0.0...HEAD
[1.0.0]: https://github.com/gjoris/spoticar-mcp/releases/tag/v1.0.0
