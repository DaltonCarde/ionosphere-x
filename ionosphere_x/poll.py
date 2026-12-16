"""Poll world regions for aircraft GPS health and print it next to space weather.

    python -m ionosphere_x.poll             one snapshot
    python -m ionosphere_x.poll --every 30  one snapshot every 30 minutes
"""
import argparse
import math
import sys
import time
import urllib.error
from datetime import datetime, timezone

from ionosphere_x import fetch, process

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


def space_weather_line():
    try:
        xray_rows, kp_rows = fetch.space_weather()
        xray_time, flux = process.latest_xray(xray_rows)
        kp_time, kp = process.latest_kp(kp_rows)
    except (urllib.error.URLError, TimeoutError, ValueError) as err:
        return f"Space weather unavailable: {err}"
    return f"Space weather: X-ray {process.xray_class(flux)} ({xray_time}) | Kp {kp:.1f} ({kp_time})"


def poll_once():
    print(f"\n=== {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC ===")
    print(space_weather_line())
    print(f"{'Region':24} {'Why':22} {'Planes':>6} {'Degraded':>8} {'Share':>6}")
    bad_lists = []
    for name, lat, lon, why in REGIONS:
        time.sleep(PAUSE_S)
        try:
            summary = process.summarize_region(fetch.aircraft_near(lat, lon, fetch.MAX_RADIUS_NM))
        except (urllib.error.URLError, TimeoutError, ValueError) as err:
            print(f"{name:24} {why:22} error: {err}")
            continue
        share = "-" if summary["share"] is None else f"{summary['share']:.0%}"
        print(f"{name:24} {why:22} {summary['planes']:>6} {summary['degraded']:>8} {share:>6}")
        if summary["bad"]:
            bad_lists.append((name, summary["bad"]))
    for name, bad in bad_lists:
        print(f"\n{name}: degraded planes (first {min(SHOW_BAD, len(bad))} of {len(bad)})")
        for p in bad[:SHOW_BAD]:
            print(
                f"  {p['hex']} {(p['flight'] or '').strip():8} {p['lat']:.2f},{p['lon']:.2f} "
                f"alt {p['alt_baro']}  NIC {p['nic']}  NACp {p['nac_p']}"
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
