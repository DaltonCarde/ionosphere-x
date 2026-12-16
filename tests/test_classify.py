"""Offline tests for the Phase 3 classifier. Run: python -m unittest discover tests"""
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from ionosphere_x import classify, history
from ionosphere_x.classify import GEOMAGNETIC, LOCAL, NORMAL, SOLAR, UNCLASSIFIED

QUIET_FLUX, M_FLARE = 3e-7, 2e-5  # B3.0, M2.0
# 12:00 UTC on 20 March: sun up over Europe and the Middle East, down over Alaska
DAY_EUROPE = datetime(2026, 3, 20, 12, tzinfo=timezone.utc)
# 00:00 UTC on 20 March: night over Europe, sun up over Alaska (14:00 local)
NIGHT_EUROPE = datetime(2026, 3, 20, 0, tzinfo=timezone.utc)


def region(name, lat, lon, why, confirmed):
    return {"name": name, "lat": lat, "lon": lon, "why": why, "confirmed": confirmed}


def black_sea(confirmed=10):
    return region("Black Sea", 44.0, 34.0, "interference hotspot", confirmed)


def central_europe(confirmed=0):
    return region("Central Europe", 50.0, 8.6, "quiet control", confirmed)


def scandinavia(confirmed=0):
    return region("Northern Scandinavia", 68.0, 20.0, "aurora zone", confirmed)


def florida(confirmed=0):
    return region("Central Florida", 28.5, -81.4, "quiet control", confirmed)


class Rules(unittest.TestCase):
    def test_normal_below_three_confirmed(self):
        labels = classify.classify([central_europe(0), florida(2)], QUIET_FLUX, 2, DAY_EUROPE)
        self.assertEqual(labels, {"Central Europe": NORMAL, "Central Florida": NORMAL})

    def test_quiet_space_weather_means_local_interference(self):
        labels = classify.classify([black_sea(3), central_europe(0)], QUIET_FLUX, 2, DAY_EUROPE)
        self.assertEqual(labels, {"Black Sea": LOCAL, "Central Europe": NORMAL})

    def test_flare_with_daylit_control_drops_is_solar(self):
        labels = classify.classify([central_europe(5), black_sea(10)], M_FLARE, 2, DAY_EUROPE)
        self.assertEqual(labels, {"Central Europe": SOLAR, "Black Sea": SOLAR})

    def test_flare_does_not_reach_the_night_side(self):
        labels = classify.classify([central_europe(5)], M_FLARE, 2, NIGHT_EUROPE)
        self.assertEqual(labels["Central Europe"], LOCAL)

    def test_flare_with_drops_only_in_a_hotspot_stays_local(self):
        # everyday Black Sea jamming during an M flare must not be blamed on the sun
        labels = classify.classify([black_sea(10), central_europe(0)], M_FLARE, 2, DAY_EUROPE)
        self.assertEqual(labels["Black Sea"], LOCAL)

    def test_c_class_flare_is_not_enough(self):
        labels = classify.classify([central_europe(5)], 9e-6, 2, DAY_EUROPE)  # C9.0
        self.assertEqual(labels["Central Europe"], LOCAL)

    def test_storm_with_aurora_zone_drops_is_geomagnetic(self):
        labels = classify.classify([scandinavia(4)], QUIET_FLUX, 6, NIGHT_EUROPE)
        self.assertEqual(labels["Northern Scandinavia"], GEOMAGNETIC)

    def test_kp_five_is_not_a_storm(self):
        labels = classify.classify([scandinavia(4)], QUIET_FLUX, 5.67, NIGHT_EUROPE)
        self.assertEqual(labels["Northern Scandinavia"], LOCAL)

    def test_storm_does_not_reach_low_latitudes(self):
        labels = classify.classify([scandinavia(4), florida(6)], QUIET_FLUX, 7, NIGHT_EUROPE)
        self.assertEqual(labels, {"Northern Scandinavia": GEOMAGNETIC, "Central Florida": LOCAL})

    def test_storm_with_drops_only_in_a_high_latitude_hotspot_stays_local(self):
        baltic = region("Baltic", 55.5, 19.5, "interference hotspot", 8)  # 55.5 N counts as high latitude
        labels = classify.classify([baltic, scandinavia(0)], QUIET_FLUX, 7, NIGHT_EUROPE)
        self.assertEqual(labels["Baltic"], LOCAL)

    def test_solar_wins_when_flare_and_storm_overlap(self):
        labels = classify.classify([scandinavia(4)], M_FLARE, 7, datetime(2026, 6, 21, 12, tzinfo=timezone.utc))
        self.assertEqual(labels["Northern Scandinavia"], SOLAR)

    def test_missing_space_weather_is_unclassified_but_quiet_regions_stay_normal(self):
        for flux, kp in ((None, 2), (QUIET_FLUX, None), (None, None)):
            labels = classify.classify([black_sea(5), florida(0)], flux, kp, DAY_EUROPE)
            self.assertEqual(labels, {"Black Sea": UNCLASSIFIED, "Central Florida": NORMAL})


class Sun(unittest.TestCase):
    def test_equinox_noon_on_the_equator(self):
        self.assertGreater(classify.sun_elevation(0, 0, DAY_EUROPE), 85)
        self.assertLess(classify.sun_elevation(0, 180, DAY_EUROPE), -85)  # other side of the world

    def test_midnight_sun_and_polar_night(self):
        # Northern Scandinavia at local solar midnight in June (sun about 1.4 degrees up)
        self.assertGreater(classify.sun_elevation(68, 20, datetime(2026, 6, 21, 22, 40, tzinfo=timezone.utc)), 0)
        # ...and at local solar noon in December (about 1.4 degrees down)
        self.assertLess(classify.sun_elevation(68, 20, datetime(2026, 12, 21, 10, 40, tzinfo=timezone.utc)), 0)


class PeakFlux(unittest.TestCase):
    def test_peak_counts_last_30_minutes_in_flare_band_only(self):
        now = datetime(2026, 1, 1, 12, 0, tzinfo=timezone.utc)
        rows = [
            {"time_tag": "2026-01-01T10:00:00Z", "energy": "0.1-0.8nm", "flux": 1e-4},  # X1 two hours ago: too old
            {"time_tag": "2026-01-01T11:40:00Z", "energy": "0.1-0.8nm", "flux": 3e-5},  # M3 twenty minutes ago
            {"time_tag": "2026-01-01T11:59:00Z", "energy": "0.1-0.8nm", "flux": 2e-7},  # quiet again now
            {"time_tag": "2026-01-01T11:50:00Z", "energy": "0.05-0.4nm", "flux": 9e-4},  # other band: ignored
        ]
        self.assertEqual(classify.peak_flux(rows, now), 3e-5)
        self.assertIsNone(classify.peak_flux(rows[:1], now))  # nothing recent: unknown, not quiet


class EventLog(unittest.TestCase):
    def test_events_go_to_their_own_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            history.log_event({"time": "2026-12-16T01:00:00Z", "region": "Black Sea", "label": LOCAL}, Path(tmp))
            lines = (Path(tmp) / history.EVENTS_FILE).read_text(encoding="utf-8").splitlines()
            self.assertEqual(len(lines), 1)
            self.assertIn('"label":"Localized Interference"', lines[0])


if __name__ == "__main__":
    unittest.main()
