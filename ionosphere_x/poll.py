"""Poll world regions for aircraft GPS health and print it next to space weather.
Each region gets a label (see classify.py); each poll is saved to the diary in data/ (see history.py).

    python -m ionosphere_x.poll             one snapshot
    python -m ionosphere_x.poll --every 30  one snapshot every 30 minutes
"""
import argparse
import math
import sys
import time
import urllib.error
from datetime import datetime, timezone

from ionosphere_x import classify, fetch, history, process

# (name, lat, lon, why). Each is a circle of the API's largest radius.
REGIONS = [
    ("Baltic", 55.5, 19.5, "interference hotspot"),
    ("Black Sea", 44.0, 34.0, "interference hotspot"),
    ("Eastern Mediterranean", 34.0, 34.5, "interference hotspot"),
    ("Iceland / N. Atlantic", 64.0, -20.0, "aurora zone"),
    ("Alaska", 64.8, -147.7, "aurora zone"),
    ("Northern Scandinavia", 68.0, 20.0, "aurora zone"),
    ("Central Europe", 50.0, 8.6, "quiet control"),
    ("Central Florida", 28.5, -81.4, "quiet control"),
]
# shortcut: assumes the keyless 500/day limit (50 kept spare); raise it if you get a key
DAILY_BUDGET = 450
PAUSE_S = 1  # be polite between requests
SHOW_BAD = 5  # degraded planes listed per region


def min_interval_minutes(n_regions, budget=DAILY_BUDGET):
    """Shortest poll interval that keeps n_regions requests per poll within the daily budget."""
    return math.ceil(n_regions * 24 * 60 / budget)


def space_weather_now(now):
    """Latest {'xray': 'B5.6', 'xray_peak': flux, 'kp': 2.0, ...}, or {'error': text} so a NOAA hiccup doesn't stop the poll."""
    try:
        xray_rows, kp_rows = fetch.space_weather()
        xray_time, flux = process.latest_xray(xray_rows)
        kp_time, kp = process.latest_kp(kp_rows)
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        return {"error": str(err)}
    return {"xray": process.xray_class(flux), "xray_time": xray_time, "xray_peak": classify.peak_flux(xray_rows, now),
            "kp": kp, "kp_time": kp_time}


def poll_once():
    now = datetime.now(timezone.utc)
    weather = space_weather_now(now)
    equipment = process.equipment_hexes(history.load())  # read the diary before adding today's poll
    print(f"\n=== {now:%Y-%m-%d %H:%M} UTC ===")
    if "error" in weather:
        print(f"Space weather unavailable: {weather['error']}")
    else:
        peak = "none" if weather["xray_peak"] is None else process.xray_class(weather["xray_peak"])
        print(
            f"Space weather: X-ray {weather['xray']} ({weather['xray_time']}), {classify.FLARE_WINDOW_MIN}-min peak {peak}"
            f" | Kp {weather['kp']:.1f} ({weather['kp_time']})"
        )
    print(f"Known equipment planes (last {history.BASELINE_DAYS} days): {len(equipment)}")
    polled, failed = [], []
    for name, lat, lon, why in REGIONS:
        time.sleep(PAUSE_S)
        try:
            polled.append((name, lat, lon, why, process.summarize_region(fetch.aircraft_near(lat, lon, fetch.MAX_RADIUS_NM), equipment)))
        except (urllib.error.URLError, TimeoutError, ValueError) as err:
            failed.append((name, why, err))
    # labels need every region at once: space weather must show up outside the jamming hotspots too
    labels = classify.classify(
        [{"name": n, "lat": la, "lon": lo, "why": w, "confirmed": s["confirmed"]} for n, la, lo, w, s in polled],
        weather.get("xray_peak"), weather.get("kp"), now,
    )
    stamp = f"{now:%Y-%m-%dT%H:%M:%SZ}"
    print(f"{'Region':24} {'Why':22} {'Planes':>6} {'Degraded':>8} {'Share':>6} {'Confirmed':>9} {'Equip':>5}  Label")
    for name, lat, lon, why, summary in polled:
        share = "-" if summary["share"] is None else f"{summary['share']:.0%}"
        print(
            f"{name:24} {why:22} {summary['planes']:>6} {summary['degraded']:>8} {share:>6} "
            f"{summary['confirmed']:>9} {summary['equipment']:>5}  {labels[name]}"
        )
        record = {"time": stamp, "region": name, "label": labels[name], "xray": weather.get("xray"),
                  "xray_peak": weather.get("xray_peak"), "kp": weather.get("kp")}
        try:
            history.save({**record, "planes": summary["rows"]})
            if labels[name] != classify.NORMAL:
                history.log_event({**record, "confirmed": summary["confirmed"], "plane_count": summary["planes"]})
        except OSError as err:
            print(f"Could not save {name} to the diary: {err}", file=sys.stderr)
    for name, why, err in failed:
        print(f"{name:24} {why:22} error: {err}")
    for name, _, _, _, summary in polled:
        bad = summary["bad"]
        if not bad:
            continue
        print(f"\n{name}: degraded planes (first {min(SHOW_BAD, len(bad))} of {len(bad)})")
        for p in bad[:SHOW_BAD]:
            tag = "equipment" if p["hex"] in equipment else p["drop"]
            print(
                f"  {p['hex']} {(p['flight'] or '').strip():8} {p['lat']:.2f},{p['lon']:.2f} "
                f"alt {p['alt_baro']}  NIC {p['nic']}  NACp {p['nac_p']}  [{tag}]"
            )


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--every", type=int, metavar="MINUTES", help="keep polling at this interval")
    args = parser.parse_args(argv)
    shortest = min_interval_minutes(len(REGIONS))
    if args.every is not None and args.every < shortest:
        parser.error(f"--every must be at least {shortest} minutes to stay inside adsb.lol's free daily limit")
    try:
        while True:
            poll_once()
            if args.every is None:
                return 0
            time.sleep(args.every * 60)
    except fetch.QuotaExceeded as err:
        print(f"\nStopped: {err}", file=sys.stderr)
        return 2
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    sys.exit(main())
