"""A small on-disk index of ad id -> detail path.

spoticar.be only serves a car page under its full slug, so a bare id is only
useful once we have seen that car in a search. Keeping the mapping on disk lets
a bare id work across sessions. The file is our own cache, but its values are
still validated before use (see server._detail_path).
"""

from __future__ import annotations

import json
import os
from pathlib import Path

MAX_ENTRIES = 20000


def default_path() -> Path:
    base = os.environ.get("SPOTICAR_MCP_CACHE_DIR")
    if base:
        return Path(base) / "paths.json"
    xdg = os.environ.get("XDG_CACHE_HOME") or str(Path.home() / ".cache")
    return Path(xdg) / "spoticar-mcp" / "paths.json"


class PathIndex:
    def __init__(self, path: Path | None = None, max_entries: int = MAX_ENTRIES) -> None:
        self.path = path or default_path()
        self.max_entries = max_entries
        self._data: dict[str, str] = self._load()

    def _load(self) -> dict[str, str]:
        try:
            raw = json.loads(self.path.read_text("utf-8"))
        except (OSError, ValueError):
            return {}
        if not isinstance(raw, dict):
            return {}
        return {k: v for k, v in raw.items() if isinstance(v, str)}

    def __contains__(self, ad_id: str) -> bool:
        return ad_id in self._data

    def get(self, ad_id: str) -> str | None:
        return self._data.get(ad_id)

    def update(self, entries: dict[str, str]) -> None:
        changed = {k: v for k, v in entries.items() if self._data.get(k) != v}
        if not changed:
            return
        for k, v in changed.items():
            self._data.pop(k, None)
            self._data[k] = v  # newest last
        excess = len(self._data) - self.max_entries
        for k in list(self._data)[: max(0, excess)]:
            del self._data[k]
        try:
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self._data), "utf-8")
            tmp.replace(self.path)
        except OSError:
            pass  # a read-only cache only costs us the cross-session lookup
