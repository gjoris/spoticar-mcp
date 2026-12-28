"""The id -> detail-path index survives restarts (#3)."""

import json

from spoticar_mcp.index import PathIndex, default_path

P1 = "/nl/acheter-voiture-occasion/peugeot-208-lier-1200000001"
P2 = "/nl/acheter-voiture-occasion/opel-corsa-lier-1200000002"


def test_round_trip_across_instances(tmp_path):
    f = tmp_path / "sub" / "paths.json"
    a = PathIndex(f)
    a.update({"1200000001": P1})
    b = PathIndex(f)
    assert b.get("1200000001") == P1
    assert "1200000001" in b and "1299999999" not in b


def test_missing_corrupt_or_foreign_files_start_empty(tmp_path):
    assert PathIndex(tmp_path / "none.json").get("1") is None
    bad = tmp_path / "bad.json"
    bad.write_text("{oops")
    assert PathIndex(bad).get("1") is None
    lst = tmp_path / "list.json"
    lst.write_text("[1, 2]")
    assert PathIndex(lst).get("1") is None


def test_only_string_entries_are_loaded(tmp_path):
    f = tmp_path / "p.json"
    f.write_text(json.dumps({"1200000001": P1, "x": 5}))
    idx = PathIndex(f)
    assert idx.get("1200000001") == P1 and idx.get("x") is None


def test_keeps_only_the_newest_entries(tmp_path):
    idx = PathIndex(tmp_path / "p.json", max_entries=1)
    idx.update({"1200000001": P1})
    idx.update({"1200000002": P2})
    again = PathIndex(tmp_path / "p.json", max_entries=1)
    assert again.get("1200000001") is None and again.get("1200000002") == P2


def test_unchanged_update_does_not_rewrite(tmp_path):
    f = tmp_path / "p.json"
    idx = PathIndex(f)
    idx.update({"1200000001": P1})
    f.write_text("{}")  # if update rewrote, the entry would come back
    idx.update({"1200000001": P1})
    assert json.loads(f.read_text()) == {}


def test_unwritable_location_is_not_fatal(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    idx = PathIndex(blocker / "paths.json")
    idx.update({"1200000001": P1})
    assert idx.get("1200000001") == P1


def test_default_location_honours_env(monkeypatch, tmp_path):
    monkeypatch.setenv("SPOTICAR_MCP_CACHE_DIR", str(tmp_path))
    assert default_path() == tmp_path / "paths.json"
    monkeypatch.delenv("SPOTICAR_MCP_CACHE_DIR")
    monkeypatch.delenv("XDG_CACHE_HOME", raising=False)
    assert str(default_path()).endswith(".cache/spoticar-mcp/paths.json")
