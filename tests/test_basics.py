"""Offline self-tests (no network). Run: python -m unittest discover tests"""
import unittest

from ionosphere_x import fetch, poll, process


def plane(**kw):
    base = {"hex": "abc123", "type": "adsb_icao", "nic": 8, "nac_p": 10, "seen_pos": 1.0, "lat": 1.0, "lon": 2.0}
    return {**base, **kw}


class GpsHealth(unittest.TestCase):
    def test_usable_skips_mlat_stale_and_missing(self):
        self.assertTrue(process.usable(plane()))
        self.assertFalse(process.usable(plane(type="mlat")))
        self.assertFalse(process.usable(plane(seen_pos=120)))
        self.assertFalse(process.usable(plane(nic=None)))
        self.assertFalse(process.usable(plane(alt_baro="ground")))
        no_position = plane()
        del no_position["lat"], no_position["seen_pos"]
        self.assertFalse(process.usable(no_position))

    def test_degraded_thresholds(self):
        self.assertFalse(process.degraded(plane(nic=7, nac_p=8)))
        self.assertTrue(process.degraded(plane(nic=6)))
        self.assertTrue(process.degraded(plane(nac_p=7)))
        self.assertTrue(process.degraded(plane(nic=0, nac_p=0)))  # GPS lost entirely

    def test_summarize_region(self):
        s = process.summarize_region([plane(), plane(nic=0), plane(type="mlat", nic=0)])
        self.assertEqual((s["planes"], s["degraded"], s["share"]), (2, 1, 0.5))
        self.assertEqual(s["bad"][0]["nic"], 0)
        self.assertIsNone(process.summarize_region([])["share"])


class SpaceWeather(unittest.TestCase):
    def test_xray_class(self):
        self.assertEqual(process.xray_class(3.7e-7), "B3.7")
        self.assertEqual(process.xray_class(1.2e-4), "X1.2")
        self.assertEqual(process.xray_class(5e-9), "A0.5")

    def test_latest_xray_uses_flare_band_and_newest(self):
        rows = [
            {"time_tag": "2026-01-01T00:02:00Z", "energy": "0.05-0.4nm", "flux": 9e-4},
            {"time_tag": "2026-01-01T00:01:00Z", "energy": "0.1-0.8nm", "flux": 2e-6},
            {"time_tag": "2026-01-01T00:00:00Z", "energy": "0.1-0.8nm", "flux": 1e-7},
        ]
        self.assertEqual(process.latest_xray(rows), ("2026-01-01T00:01:00Z", 2e-6))
        with self.assertRaises(ValueError):
            process.latest_xray(rows[:1])

    def test_latest_kp(self):
        rows = [{"time_tag": "2026-01-01T03:00:00", "Kp": 2.33}, {"time_tag": "2026-01-01T00:00:00", "Kp": 5}]
        self.assertEqual(process.latest_kp(rows), ("2026-01-01T03:00:00", 2.33))
        with self.assertRaises(ValueError):
            process.latest_kp([])


class Limits(unittest.TestCase):
    def test_bad_circle_refused_before_any_request(self):
        with self.assertRaises(ValueError):
            fetch.aircraft_near(10, 10, 300)
        with self.assertRaises(ValueError):
            fetch.aircraft_near(95, 10, 50)

    def test_poll_interval_fits_daily_budget(self):
        self.assertEqual(poll.min_interval_minutes(8), 26)  # 8 regions * 1440/26 = 443 requests/day
        self.assertLessEqual(len(poll.REGIONS) * 24 * 60 / poll.min_interval_minutes(len(poll.REGIONS)), poll.DAILY_BUDGET)


if __name__ == "__main__":
    unittest.main()
