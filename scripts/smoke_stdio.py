"""Live smoke test over stdio: tools/list, EVs within 50 km of Berlaar (2590), one get_car."""

import asyncio
import json
import sys
import time

from mcp import Client
from mcp.client.stdio import StdioServerParameters


async def main() -> None:
    params = StdioServerParameters(command="uv", args=["run", "--quiet", "spoticar-mcp"])
    async with Client(params, read_timeout_seconds=300) as client:
        tools = await client.list_tools()
        print("tools:", [t.name for t in tools.tools])
        t0 = time.time()
        res = await client.call_tool(
            "search_cars",
            {"fuel": "elektrisch", "postcode": "2590", "radius_km": 50, "stellantis_only": True, "limit": 500},
        )
        if res.is_error:
            print("search error:", res.content[0].text)
            sys.exit(1)
        data = json.loads(res.content[0].text)
        print(f"search: {data['count']} Stellantis EVs within 50 km of 2590 ({time.time() - t0:.1f}s); "
              f"site total {data['site_total_for_filters']}, fetched {data['fetched_unique']} unique "
              f"over {data['pages_fetched']} pages, truncated={data['truncated']}, "
              f"missing={data['missing']}, warning={data['warning']}")
        for c in data["cars"]:
            d = c["dealer"] or {}
            print(f"  {c['distance_km']:5.1f} km  EUR {c['price_eur']:>7}  {c['year']}  {c['km']:>7} km  "
                  f"{c['title'][:45]:45}  {c['warranty_months']}m  {d.get('name')} ({d.get('city')})"
                  f"{'  [verwacht]' if c['expected'] else ''}"
                  f"{'  [WP]' if c['title_flags']['heat_pump'] else ''}")
        if not data["cars"]:
            sys.exit(1)
        wp = await client.call_tool("search_cars", {"fuel": "elektrisch", "postcode": "2590", "radius_km": 50,
                                                    "heat_pump": True, "exclude_expected": True})
        wpd = json.loads(wp.content[0].text)
        print(f"with WP in title, not expected: {wpd['count']} (cached: {time.time() - t0:.1f}s total)")
        det = await client.call_tool("get_car", {"car": data["cars"][0]["id"]})
        d = json.loads(det.content[0].text)
        print("get_car:", {k: d[k] for k in ("title", "price_eur", "warranty", "warranty_months", "battery_soh_pct",
                                              "wltp_range_km", "heat_pump", "heat_pump_evidence", "tow_hitch",
                                              "camera_360", "camera_360_evidence", "expected",
                                              "equipment_count", "dealer")})


asyncio.run(main())
