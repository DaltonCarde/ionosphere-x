"""Pure functions: grade aircraft GPS health and read space weather. No network."""
import math
from collections import Counter

NIC_OK = 7  # NIC 7+ = position contained within 0.2 nm; lower = degraded
NACP_OK = 8  # NACp 8+ = position error under 0.05 nm; lower = degraded
MAX_AGE_S = 60  # ignore positions older than a minute
XRAY_BAND = "0.1-0.8nm"  # the band flare classes are defined on
EARTH_RADIUS_NM = 3440.065
NEIGHBOR_NM = 50  # planes this close at the same moment share the same sky
MIN_NEIGHBORS = 2  # fewer planes nearby than this: can't tell; this many low neighbors: shared drop
MIN_SIGHTINGS = 3  # a plane needs this many diary sightings before it can be called equipment
EQUIPMENT_SHARE = 0.8  # ...and must be low-while-neighbors-fine in at least this share of them
SAVED_KEYS = ("hex", "lat", "lon", "alt_baro", "nic", "nac_p")  # no call signs in the diary


def usable(ac):
    """A fresh, direct ADS-B position that reports both GPS-quality numbers."""
    return (
        str(ac.get("type", "")).startswith("adsb")  # MLAT / TIS-B positions carry no real NIC
        and ac.get("nic") is not None
        and ac.get("nac_p") is not None
        and ac.get("lat") is not None
        and ac.get("lon") is not None
        and ac.get("seen_pos") is not None
        and ac["seen_pos"] <= MAX_AGE_S
        and ac.get("alt_baro") != "ground"  # buildings block GPS at airports: not a sky event
    )


def degraded(ac):
    return ac["nic"] < NIC_OK or ac["nac_p"] < NACP_OK


def distance_nm(a, b):
    """Great-circle distance between two planes, in nautical miles."""
    lat1, lat2 = math.radians(a["lat"]), math.radians(b["lat"])
    dlat, dlon = lat2 - lat1, math.radians(b["lon"] - a["lon"])
    h = math.sin(dlat / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin(dlon / 2) ** 2
    return 2 * EARTH_RADIUS_NM * math.asin(math.sqrt(h))


def drop_label(plane, planes):
    """Why a degraded plane is low, judged by the other planes within NEIGHBOR_NM right now.

    'shared': enough neighbors are low too (a real event); 'lone': neighbors are fine;
    'no neighbors': too few planes nearby to tell (a coverage gap).
    """
    near = [
        q for q in planes
        if q is not plane
        and abs(q["lat"] - plane["lat"]) <= NEIGHBOR_NM / 60  # 1 degree of latitude = 60 nm: cheap pre-check
        and distance_nm(plane, q) <= NEIGHBOR_NM
    ]
    if len(near) < MIN_NEIGHBORS:
        return "no neighbors"
    # shortcut: a known-equipment neighbor still counts as low; only matters if 2+ broken boxes fly within 50 nm
    return "shared" if sum(degraded(q) for q in near) >= MIN_NEIGHBORS else "lone"


def summarize_region(aircraft, equipment=frozenset()):
    """Count usable and degraded planes; 'confirmed' = shared drops not caused by known bad equipment.

    'rows' is what gets saved to the diary: no call signs, and a 'drop' label on degraded planes.
    """
    planes = [a for a in aircraft if usable(a)]
    rows = []
    for a in planes:
        row = {k: a.get(k) for k in SAVED_KEYS}
        if degraded(a):
            row["drop"] = drop_label(a, planes)
        rows.append(row)
    bad = [{**row, "flight": a.get("flight")} for row, a in zip(rows, planes) if "drop" in row]
    return {
        "planes": len(planes),
        "degraded": len(bad),
        "confirmed": sum(p["drop"] == "shared" and p["hex"] not in equipment for p in bad),
        "equipment": sum(p["hex"] in equipment for p in bad),
        "share": len(bad) / len(planes) if planes else None,
        "bad": bad,
        "rows": rows,
    }


def equipment_hexes(snapshots, min_sightings=MIN_SIGHTINGS, lone_share=EQUIPMENT_SHARE):
    """Planes that are low again and again while their neighbors are fine: a broken box, not the sky.

    A plane that is low only when its neighbors are low too (say, a daily route through jamming)
    is never counted here.
    """
    seen, lone = Counter(), Counter()
    for snap in snapshots:
        for p in snap["planes"]:
            seen[p["hex"]] += 1
            lone[p["hex"]] += p.get("drop") == "lone"
    return {h for h, n in seen.items() if n >= min_sightings and lone[h] / n >= lone_share}


def xray_class(flux):
    """GOES flux in W/m^2 -> flare class like 'B3.7' or 'X1.2'."""
    for letter, base in (("X", 1e-4), ("M", 1e-5), ("C", 1e-6), ("B", 1e-7)):
        if flux >= base:
            return f"{letter}{flux / base:.1f}"
    return f"A{flux / 1e-8:.1f}"


def latest_xray(rows):
    """Newest (time, flux) in the flare-class band."""
    good = [r for r in rows if r.get("energy") == XRAY_BAND and r.get("flux") is not None]
    if not good:
        raise ValueError(f"no {XRAY_BAND} X-ray readings in NOAA feed")
    newest = max(good, key=lambda r: r["time_tag"])
    return newest["time_tag"], float(newest["flux"])


def latest_kp(rows):
    """Newest (time, Kp)."""
    good = [r for r in rows if isinstance(r, dict) and r.get("Kp") is not None]
    if not good:
        raise ValueError("no Kp readings in NOAA feed")
    newest = max(good, key=lambda r: r["time_tag"])
    return newest["time_tag"], float(newest["Kp"])
