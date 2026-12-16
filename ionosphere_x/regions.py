"""The watched regions, read from regions.json. Kept apart from fetch.py so the map can use them without any network code.

To watch another place, add a line to regions.json: a name, the circle's center (lat, lon) and why it is watched.
"""
import json
from pathlib import Path

REGIONS_FILE = Path(__file__).resolve().parent / "regions.json"
RADIUS_NM = 250  # same as fetch.MAX_RADIUS_NM (a test keeps them equal)
# 'interference hotspot' changes the labels (see classify.HOTSPOT), so a misspelled kind must fail loudly
KINDS = ("interference hotspot", "aurora zone", "quiet control")
FIELDS = {"name", "lat", "lon", "why"}


def load_regions(path=REGIONS_FILE):
    """Read and check the region list; return [(name, lat, lon, why), ...]. Raises ValueError naming the bad entry."""
    file = Path(path).name
    try:
        entries = json.loads(Path(path).read_text(encoding="utf-8"))
    except json.JSONDecodeError as err:
        raise ValueError(f"{file} is not valid JSON: {err}") from err
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{file} must hold a non-empty list of regions")
    regions, seen = [], set()
    for i, entry in enumerate(entries, 1):
        where = f"{file}, region {i}"
        if not isinstance(entry, dict) or set(entry) != FIELDS:
            raise ValueError(f"{where}: needs exactly these fields: name, lat, lon, why")
        name, lat, lon, why = entry["name"], entry["lat"], entry["lon"], entry["why"]
        if not isinstance(name, str) or not name.strip():
            raise ValueError(f"{where}: name must be some text")
        where = f"{file}, region {i} ({name})"
        if name in seen:
            raise ValueError(f"{where}: the name is used twice")
        if not all(isinstance(v, (int, float)) and not isinstance(v, bool) for v in (lat, lon)):
            raise ValueError(f"{where}: lat and lon must be numbers")
        if not (-90 <= lat <= 90 and -180 <= lon <= 180):
            raise ValueError(f"{where}: lat must be -90 to 90 and lon -180 to 180")
        if why not in KINDS:
            raise ValueError(f"{where}: why must be one of: {', '.join(KINDS)}")
        seen.add(name)
        regions.append((name, float(lat), float(lon), why))
    return regions


REGIONS = load_regions()
