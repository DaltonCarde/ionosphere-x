"""Phase 4: build data/map.html, one offline page with a GPS-health heatmap and an event timeline.

    python -m ionosphere_x.webmap          rebuild the map from data/ (uses no internet at all)
    python -m ionosphere_x.webmap --demo   write data/demo_map.html from simulated data (see demo.py)

This module only reads data/ and web/. It never imports fetch.py, so building or viewing
the map costs no adsb.lol requests. poll.py rebuilds the map after every poll.
"""
import argparse
import json
import math
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from ionosphere_x import demo, history, process
from ionosphere_x.regions import RADIUS_NM, REGIONS

WEB_DIR = Path(__file__).resolve().parent.parent / "web"
MAP_FILE = "map.html"
DEMO_FILE = "demo_map.html"
CAUSES = {"Solar Flare": 0, "Localized Interference": 1, "Geomagnetic Storm": 2}  # 3: no event, 4: equipment
DEMO_NOTICE = "Simulated demo data, not real observations: one day with Black Sea jamming and an M2.7 solar flare."
CELL_DEG = 1  # heatmap squares are 1 degree on a side
MIN_PLANES = 5  # fewer planes than this in a square: a coverage gap, not a clean sky
HOUR_FMT = "%Y-%m-%dT%H"


def hour_key(time_tag):
    """'2026-12-16T01:17:39Z' -> '2026-12-16T01'."""
    return time_tag[:13]


def hour_range(first, last):
    """Every hour from first to last (inclusive), so the page's time slider moves at an even pace."""
    start, end = datetime.strptime(first, HOUR_FMT), datetime.strptime(last, HOUR_FMT)
    return [f"{start + timedelta(hours=n):{HOUR_FMT}}" for n in range(int((end - start).total_seconds() // 3600) + 1)]


def build_data(snapshots, events, regions=REGIONS, built="", equipment=frozenset()):
    """Squeeze diary snapshots into small per-hour tables the page can draw quickly.

    cells: [hour index, lat, lon, planes seen, degraded] per 1-degree square (south-west corner).
    region_hours: [hour index, region index, planes seen, degraded].
    causes: [hour index, region index, flare, local, storm, no event, equipment]: degraded sightings by the
    label their region had at that poll, with known bad boxes (equipment) counted apart.
    No plane ids leave this function: the map shows squares, never individual aircraft.
    """
    names = [r[0] for r in regions]
    cells, region_hours, causes, polls = {}, {}, {}, {}
    for snap in snapshots:
        hour = hour_key(snap["time"])
        poll = polls.setdefault(snap["time"], {"t": snap["time"], "xray": snap.get("xray_peak"),
                                               "kp": snap.get("kp"), "labels": {}})
        poll["labels"][snap["region"]] = snap.get("label")
        for p in snap["planes"]:
            cell = cells.setdefault((hour, math.floor(p["lat"] / CELL_DEG) * CELL_DEG,
                                     math.floor(p["lon"] / CELL_DEG) * CELL_DEG), [0, 0])
            cell[0] += 1
            cell[1] += "drop" in p  # the diary marks every degraded plane with a drop label
        if snap["region"] in names:  # skip regions that were renamed or removed since
            totals = region_hours.setdefault((hour, names.index(snap["region"])), [0, 0])
            totals[0] += len(snap["planes"])
            totals[1] += sum("drop" in p for p in snap["planes"])
            split = causes.setdefault((hour, names.index(snap["region"])), [0] * 5)
            for p in snap["planes"]:
                if "drop" in p:
                    split[4 if p.get("hex") in equipment else CAUSES.get(snap.get("label"), 3)] += 1
    hours = hour_range(min(polls)[:13], max(polls)[:13]) if polls else []
    index = {h: i for i, h in enumerate(hours)}
    return {
        "built": built,
        "hours": hours,
        "cell_deg": CELL_DEG,
        "min_planes": MIN_PLANES,
        "radius_nm": RADIUS_NM,
        "regions": [{"name": n, "lat": lat, "lon": lon, "why": why} for n, lat, lon, why in regions],
        "cells": [[index[h], lat, lon, n, bad] for (h, lat, lon), (n, bad) in sorted(cells.items())],
        "region_hours": [[index[h], r, n, bad] for (h, r), (n, bad) in sorted(region_hours.items())],
        "causes": [[index[h], r, *split] for (h, r), split in sorted(causes.items())],
        "polls": [{**p, "h": index[hour_key(t)]} for t, p in sorted(polls.items())],
        "events": [
            {"t": e["time"], "h": index[hour_key(e["time"])], "region": e["region"], "label": e["label"],
             "confirmed": e.get("confirmed")}
            for e in events if hour_key(e.get("time", "")) in index
        ],
    }


def _js(value):
    """JSON that is safe inside a <script> tag: '</script>' in the data can't end the script early."""
    return json.dumps(value, separators=(",", ":")).replace("</", "<\\/").replace("<!--", "<\\!--")


def render(data, land, template):
    for marker in ("/*DATA*/null", "/*LAND*/null"):
        if template.count(marker) != 1:
            raise ValueError(f"map template must contain {marker} exactly once")
    return template.replace("/*LAND*/null", _js(land)).replace("/*DATA*/null", _js(data))


def write_map(data_dir=history.DATA_DIR, web_dir=WEB_DIR, now=None, simulated=False):
    """Build data_dir/map.html from the last week of diary (or demo_map.html from simulated data); return its path."""
    now = now or datetime.now(timezone.utc)
    if simulated:
        snapshots, events = demo.simulate()
        data = {**build_data(snapshots, events, built=f"{now:%Y-%m-%d %H:%M} UTC",
                             equipment=process.equipment_hexes(snapshots)), "notice": DEMO_NOTICE}
    else:
        # load() streams the diary, so read it twice rather than hold a week of planes in memory
        # shortcut: equipment is judged on the whole loaded week, so a box that broke on day 5 counts from day 1;
        # fine for a weekly picture, store the poll-time equipment flag in the diary if exact history is needed
        equipment = process.equipment_hexes(history.load(today=now.date(), data_dir=data_dir))
        data = build_data(history.load(today=now.date(), data_dir=data_dir), history.load_events(data_dir),
                          built=f"{now:%Y-%m-%d %H:%M} UTC", equipment=equipment)
    land = json.loads((web_dir / "land.json").read_text(encoding="utf-8"))
    html = render(data, land, (web_dir / "template.html").read_text(encoding="utf-8"))
    data_dir.mkdir(exist_ok=True)
    out = data_dir / (DEMO_FILE if simulated else MAP_FILE)
    tmp = out.with_suffix(".tmp")
    tmp.write_text(html, encoding="utf-8")
    os.replace(tmp, out)  # swap in whole: a page reloading mid-build never sees half a file
    return out


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--demo", action="store_true", help="build data/demo_map.html from simulated data")
    args = parser.parse_args(argv)
    try:
        path = write_map(simulated=args.demo)
    except Exception as err:  # e.g. a hand-edited diary line: say what broke instead of a traceback
        print(f"Could not build the map: {err!r}", file=sys.stderr)
        return 1
    print(f"Map written to {path}  (open it in a browser; it uses no internet)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
