# Contributing

Thanks for helping. This project scrapes a third-party site, so changes should be small, well
tested and gentle on spoticar.be.

## Setup

```bash
git clone https://github.com/gjoris/spoticar-mcp.git
cd spoticar-mcp
uv sync
uv run pytest -q
```

## How we work: TDD and BDD

1. **Describe the behaviour first.** User-visible behaviour of the tools goes into a Gherkin
   scenario in `tests/features/*.feature`. Steps live in `tests/conftest.py` and run through a real
   in-memory MCP client against the fake site in `tests/fakesite.py`. Parser details and helpers
   get plain unit tests.
2. **Watch it fail** for the right reason (red), and commit that test on its own (`test: ...`).
3. **Write the least code** that makes it pass (green), then refactor. Commit the code separately
   (`feat: ...` / `fix: ...` / `refactor: ...`).
4. **Keep coverage at 100%.** `pytest` fails below 100% line or branch coverage. Remove dead or
   unreachable code instead of excluding it. No `pragma: no cover`.

The suite is offline. Never let a test reach the real site, and never let one use the real
`~/.cache` (`tests/conftest.py` takes care of this).

### Saved pages

`tests/fixtures/` holds real pages from spoticar.be. Treat them as untrusted data: parse them, never
execute them. Redact any third-party API keys in them before you commit
(`REDACTED_PUBLIC_MAPS_KEY`).

### Live checks

`uv run python scripts/smoke_stdio.py` runs the server over stdio against the real site, with an EV
search around 2590 Berlaar. A full EV crawl is about 40 requests, spaced at least 1 s apart. Don't
run it in a loop, and never lower the throttle below 1 s.

## Commits and pull requests

- Commit messages follow [Conventional Commits](https://www.conventionalcommits.org/): one line,
  lower case, imperative (`fix: refuse redirects off spoticar.be`).
- Keep each commit about one thing. Tests come before the code they cover.
- One issue per pull request, with `Closes #N` in the description. CI must be green.
  Merge with *rebase*, so the test-then-code history stays readable.
- If a change affects users, add it under `## [Unreleased]` in `CHANGELOG.md`.

## Releasing

Releases follow [Semantic Versioning](https://semver.org/). The tag drives the release.

1. On a branch, bump the version with `uv version X.Y.Z`. In `CHANGELOG.md`, rename
   `## [Unreleased]` to `## [X.Y.Z] - YYYY-MM-DD`, add a new empty `## [Unreleased]` above it, and
   update the compare links at the bottom. Open a PR (`chore: release X.Y.Z`) and merge it once
   it's green.
2. Tag the merge commit on `main` and push the tag:

   ```bash
   git switch main && git pull --ff-only
   git tag -a vX.Y.Z -m "vX.Y.Z"
   git push origin vX.Y.Z
   ```

3. The `release` workflow then:
   - checks that the tag matches `pyproject.toml` and that the changelog has an entry for it
     (`scripts/release_notes.py`),
   - runs the full test suite with the coverage gate,
   - builds the sdist and wheel with `uv build`,
   - publishes a GitHub release with those files and the changelog section as notes.

   If any step fails, nothing is published. Delete the tag, fix the problem, and tag again.
