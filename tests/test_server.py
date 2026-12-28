import pytest

from mcp.server.mcpserver.exceptions import ToolError

from spoticar_mcp import server


def test_filters_encoding():
    f = server._filters("elektrisch", "citroën", None, 30000, 2023, 50000)
    assert f == {
        "filters[0][energy]": "elektrisch",
        "filters[1][brand]": "citroën",
        "filters[2][max_price]": "30000",
        "filters[3][min_year]": "2023",
        "filters[4][max_km]": "50000",
    }


def test_aliases():
    assert server._fuel("EV") == "elektrisch"
    assert server._fuel("phev") == "oplaadbare hybride"
    assert server._make("Citroen") == "citroën"
    with pytest.raises(ToolError):
        server._fuel("steam")


def test_detail_path_validation():
    url = "https://www.spoticar.be/nl/acheter-voiture-occasion/peugeot-208-x-1200360932?utm=1"
    assert server._detail_path(url) == "/nl/acheter-voiture-occasion/peugeot-208-x-1200360932"
    with pytest.raises(ToolError):
        server._detail_path("https://evil.example/nl/acheter-voiture-occasion/x-1200360932")
    with pytest.raises(ToolError):
        server._detail_path("/nl/verkooppunten/lier-123")
    with pytest.raises(ToolError, match="search_cars first"):
        server._detail_path("1299999999")


def test_main_runs_the_stdio_server(monkeypatch):
    ran = []
    monkeypatch.setattr(server.server, "run", lambda: ran.append(True))
    server.main()
    assert ran == [True]
