"""Simulated diary for the demo map: one day with Black Sea jamming and an M-class solar flare.

    python -m ionosphere_x.webmap --demo     writes data/demo_map.html (no internet)

Planes are made up, but they go through the real pipeline (usable, neighbor labels, classifier),
so every label on the demo map is earned by the same rules as live data.
"""
import math
import random
from datetime import datetime, timedelta, timezone

from ionosphere_x import classify, process
from ionosphere_x.regions import RADIUS_NM, REGIONS

START = datetime(2026, 3, 20, tzinfo=timezone.utc)  # fixed date, so the demo looks the same every time
POLLS, POLL_MIN = 48, 30  # one day, a poll every 30 minutes
DAY_PLANES = {"Central Florida": 220, "Central Europe": 170, "Eastern Mediterranean": 90, "Baltic": 80,
              "Black Sea": 70, "Northern Scandinavia": 30, "Alaska": 30, "Iceland / N. Atlantic": 25}
NOISE = 0.01  # odd planes with a bad GPS box, anywhere, any time
# (lat, lon, radius nm, share of planes inside that lose GPS, first hour, last hour UTC)
JAMMERS = [(44.6, 33.4, 120, 0.8, 0, 24), (33.6, 35.4, 110, 0.75, 15, 20)]
BROKEN_BOXES = {"Central Europe": 2, "Baltic": 1, "Central Florida": 1}  # planes whose GPS box is low every poll
FLARE_PEAK, FLARE_FLUX, FLARE_HIT = START + timedelta(hours=11, minutes=5), 2.7e-5, 0.45
QUIET_FLUX = 4e-7


def xray_flux(when):
    """Background B4 plus an M2.7 flare: fast 15-minute rise, slower decay."""
    minutes = (when - FLARE_PEAK).total_seconds() / 60
    if -15 <= minutes <= 0:
        return QUIET_FLUX + FLARE_FLUX * (1 + minutes / 15) ** 2
    if minutes > 0:
        return QUIET_FLUX + FLARE_FLUX * math.exp(-minutes / 20)
    return QUIET_FLUX


def plane(rng, hex_id, lat, lon, bad):
    nm = RADIUS_NM * math.sqrt(rng.random())  # spread evenly over the circle
    angle = rng.random() * 2 * math.pi
    p_lat = lat + nm / 60 * math.cos(angle)
    p_lon = lon + nm / 60 * math.sin(angle) / math.cos(math.radians(lat))
    low = bad(p_lat, p_lon)
    return {"hex": hex_id, "type": "adsb_icao", "seen_pos": 1.0, "alt_baro": 36000,
            "lat": p_lat, "lon": p_lon, "nic": 0 if low else 8, "nac_p": 0 if low else 10}


def simulate(seed=7):
    """Return (snapshots, events) in the same shape poll.py saves to the diary."""
    rng = random.Random(seed)
    box_rng = random.Random(seed + 1)  # its own dice, so adding boxes leaves every other plane where it was
    added_rng = random.Random(seed + 2)  # same for regions added to regions.json: the demo day stays the same
    snapshots, events = [], []
    for k in range(POLLS):
        when = START + timedelta(minutes=POLL_MIN * k)
        stamp = f"{when:%Y-%m-%dT%H:%M:%SZ}"
        peak = max(xray_flux(when - timedelta(minutes=m)) for m in range(classify.FLARE_WINDOW_MIN + 1))
        kp = 2.0 + (k % 16) / 16  # quiet, gently wobbling
        summaries = []
        for name, lat, lon, why in REGIONS:
            dice = rng if name in DAY_PLANES else added_rng
            sunlit = classify.sun_elevation(lat, lon, when) > 0
            flare_hit = FLARE_HIT if sunlit and peak >= classify.FLARE_FLUX else 0

            def bad(p_lat, p_lon, flare_hit=flare_hit, dice=dice):  # does this plane lose GPS right now?
                chance = NOISE + flare_hit
                for j_lat, j_lon, j_nm, share, h0, h1 in JAMMERS:
                    near = process.distance_nm({"lat": p_lat, "lon": p_lon}, {"lat": j_lat, "lon": j_lon}) <= j_nm
                    if near and h0 <= when.hour < h1:
                        chance = max(chance, share)
                return dice.random() < chance

            count = round(DAY_PLANES.get(name, 100) * (1 if sunlit else 0.45))  # fewer at night; 100 for added regions
            aircraft = [plane(dice, f"demo{n:05d}", lat, lon, bad) for n in range(count)]
            aircraft += [plane(box_rng, f"box-{name[:3].lower()}{i}", lat, lon, lambda *_: True)
                         for i in range(BROKEN_BOXES.get(name, 0))]
            summaries.append((name, lat, lon, why, process.summarize_region(aircraft)))
        labels = classify.classify(
            [{"name": n, "lat": la, "lon": lo, "why": w, "confirmed": s["confirmed"]} for n, la, lo, w, s in summaries],
            peak, kp, when)
        for name, _, _, _, s in summaries:
            record = {"time": stamp, "region": name, "label": labels[name], "xray": process.xray_class(xray_flux(when)),
                      "xray_peak": peak, "kp": kp}
            snapshots.append({**record, "planes": s["rows"]})
            if labels[name] != classify.NORMAL:
                events.append({**record, "confirmed": s["confirmed"], "plane_count": s["planes"]})
    return snapshots, events
