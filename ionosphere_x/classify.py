"""Phase 3: label each region's confirmed GPS drops. Pure functions, no network.

Rules, first match wins:
  Normal                  fewer than MIN_CONFIRMED confirmed drops
  Unclassified            drops, but NOAA space weather is missing
  Solar Flare             M/X flare peak in the last 30 min, region in daylight,
                          and a daylit non-hotspot region has drops too
  Geomagnetic Storm       Kp >= 6, region at high latitude,
                          and a high-latitude non-hotspot region has drops too
  Localized Interference  any other drops
The non-hotspot check keeps everyday jamming in hotspots from being blamed on space weather.
"""
import math
from datetime import timedelta

from ionosphere_x import process

NORMAL = "Normal"
UNCLASSIFIED = "Unclassified"
SOLAR = "Solar Flare"
GEOMAGNETIC = "Geomagnetic Storm"
LOCAL = "Localized Interference"

MIN_CONFIRMED = 3  # one plane plus its 2 low neighbors: the smallest real cluster
FLARE_FLUX = 1e-5  # M1.0 and above
FLARE_WINDOW_MIN = 30  # a flare can rise and fall between two polls 26+ minutes apart
STORM_KP = 6  # G2 storm
# shortcut: geographic latitude stands in for magnetic latitude; switch to magnetic coordinates if aurora labels look off
HIGH_LAT = 55
HOTSPOT = "interference hotspot"  # the 'why' of jamming regions in poll.REGIONS


def sun_elevation(lat, lon, when):
    """Sun height above the horizon in degrees at a UTC datetime (NOAA's formulas, about 0.5 degree accurate)."""
    hours = when.hour + when.minute / 60 + when.second / 3600
    g = 2 * math.pi / 365 * (when.timetuple().tm_yday - 1 + (hours - 12) / 24)  # the year as an angle
    declination = (
        0.006918 - 0.399912 * math.cos(g) + 0.070257 * math.sin(g) - 0.006758 * math.cos(2 * g)
        + 0.000907 * math.sin(2 * g) - 0.002697 * math.cos(3 * g) + 0.00148 * math.sin(3 * g)
    )
    eq_time_min = 229.18 * (
        0.000075 + 0.001868 * math.cos(g) - 0.032077 * math.sin(g)
        - 0.014615 * math.cos(2 * g) - 0.040849 * math.sin(2 * g)
    )
    hour_angle = math.radians((hours * 60 + eq_time_min + 4 * lon) / 4 - 180)
    lat_r = math.radians(lat)
    return math.degrees(math.asin(
        math.sin(lat_r) * math.sin(declination) + math.cos(lat_r) * math.cos(declination) * math.cos(hour_angle)
    ))


def peak_flux(rows, now, minutes=FLARE_WINDOW_MIN):
    """Highest flare-band X-ray flux in the last `minutes` before `now`; None if NOAA has no reading then."""
    start = f"{now - timedelta(minutes=minutes):%Y-%m-%dT%H:%M:%SZ}"  # NOAA time tags sort as text
    fluxes = [
        float(r["flux"]) for r in rows
        if r.get("energy") == process.XRAY_BAND and r.get("flux") is not None and r.get("time_tag", "") >= start
    ]
    return max(fluxes, default=None)


def classify(regions, flux_peak, kp, when):
    """Label every region. regions: dicts with name, lat, lon, why, confirmed. Returns {name: label}.

    flux_peak / kp are None when NOAA could not be read.
    """
    events = [r for r in regions if r["confirmed"] >= MIN_CONFIRMED]

    def daylit(r):
        return sun_elevation(r["lat"], r["lon"], when) > 0

    def high(r):
        return abs(r["lat"]) >= HIGH_LAT

    def seen_outside_hotspots(where):
        return any(r["why"] != HOTSPOT and where(r) for r in events)

    flare = flux_peak is not None and flux_peak >= FLARE_FLUX and seen_outside_hotspots(daylit)
    storm = kp is not None and kp >= STORM_KP and seen_outside_hotspots(high)
    labels = {}
    for r in regions:
        if r["confirmed"] < MIN_CONFIRMED:
            labels[r["name"]] = NORMAL
        elif flux_peak is None or kp is None:
            labels[r["name"]] = UNCLASSIFIED
        elif flare and daylit(r):
            labels[r["name"]] = SOLAR
        elif storm and high(r):
            labels[r["name"]] = GEOMAGNETIC
        else:
            labels[r["name"]] = LOCAL
    return labels
