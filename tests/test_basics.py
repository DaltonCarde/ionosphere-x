"""Offline self-tests (no network). Run: python -m unittest discover tests"""
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr
from datetime import date
from pathlib import Path
from unittest import mock

from ionosphere_x import classify, demo, fetch, history, poll, process, regions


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
        self.assertFalse(process.usable(plane(lon=None)))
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


class Neighbors(unittest.TestCase):
    def test_distance_nm(self):
        self.assertAlmostEqual(process.distance_nm(plane(lat=0, lon=0), plane(lat=1, lon=0)), 60, delta=0.1)
        self.assertAlmostEqual(process.distance_nm(plane(lat=60, lon=0), plane(lat=60, lon=1)), 30, delta=0.1)

    def test_drop_labels(self):
        cluster = [plane(hex=f"c{i}", lat=1 + i / 10, nic=0) for i in range(3)]  # 3 low planes, 6 nm apart
        lone = plane(hex="lone", lat=5, nic=0)
        healthy = [plane(hex=f"h{i}", lat=5 + i / 10) for i in range(1, 4)]
        far = plane(hex="far", lat=30, nic=0)
        everyone = cluster + [lone] + healthy + [far]
        self.assertEqual(process.drop_label(cluster[0], everyone), "shared")
        self.assertEqual(process.drop_label(lone, everyone), "lone")
        self.assertEqual(process.drop_label(far, everyone), "no neighbors")

    def test_summary_confirms_shared_drops_and_skips_equipment(self):
        cluster = [plane(hex=f"c{i}", lat=1 + i / 10, nic=0, flight="TEST1") for i in range(3)]
        s = process.summarize_region(cluster + [plane(hex="ok", lat=1.05)], equipment={"c0"})
        self.assertEqual((s["degraded"], s["confirmed"], s["equipment"]), (3, 2, 1))
        self.assertEqual([r.get("drop") for r in s["rows"]], ["shared", "shared", "shared", None])
        self.assertNotIn("flight", s["rows"][0])  # no call signs in the diary
        self.assertEqual(s["bad"][0]["flight"], "TEST1")  # ...but the live report still shows them


class Baseline(unittest.TestCase):
    @staticmethod
    def snap(*planes):
        return {"planes": list(planes)}

    def test_equipment_needs_repeated_lone_drops(self):
        snaps = [
            self.snap({"hex": "box", "drop": "lone"}, {"hex": "route", "drop": "shared"}, {"hex": "new", "drop": "lone"}),
            self.snap({"hex": "box", "drop": "lone"}, {"hex": "route", "drop": "shared"}, {"hex": "new", "drop": "lone"}),
            self.snap({"hex": "box", "drop": "lone"}, {"hex": "route", "drop": "shared"}),
            self.snap({"hex": "box", "drop": "lone"}, {"hex": "route", "drop": "shared"}, {"hex": "fine"}),
            self.snap({"hex": "box"}, {"hex": "fine"}, {"hex": "fine"}),  # box fine once: 4/5 = 80% still counts
        ]
        # route: always low but neighbors low too (jamming), new: only 2 sightings, fine: never low
        self.assertEqual(process.equipment_hexes(snaps), {"box"})


class Diary(unittest.TestCase):
    def test_save_and_load_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            today = {"time": "2026-12-15T23:51:00Z", "region": "Test", "planes": [{"hex": "abc123", "nic": 0}]}
            history.save(today, folder)
            history.save({**today, "time": "2026-12-01T00:00:00Z"}, folder)  # too old for a 7-day window
            with open(folder / "2026-12-15.jsonl", "ab") as f:
                f.write(b'{"cut off mid-wri')  # a crash mid-write
            history.save({**today, "region": "After crash"}, folder)
            with redirect_stderr(io.StringIO()) as err:
                loaded = list(history.load(7, folder, today=date(2026, 12, 15)))
            self.assertEqual([s["region"] for s in loaded], ["Test", "After crash"])
            self.assertIn("2026-12-15.jsonl:2", err.getvalue())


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


class RegionsFile(unittest.TestCase):
    GOOD = {"name": "Taiwan Strait", "lat": 24.0, "lon": 119.5, "why": "interference hotspot"}

    def load(self, entries):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "regions.json"
            path.write_text(entries if isinstance(entries, str) else json.dumps(entries), encoding="utf-8")
            return regions.load_regions(path)

    def test_shipped_file_has_the_eight_regions(self):
        self.assertEqual([r[0] for r in regions.REGIONS], ["Baltic", "Black Sea", "Eastern Mediterranean",
                         "Iceland / N. Atlantic", "Alaska", "Northern Scandinavia", "Central Europe", "Central Florida"])
        self.assertIn(classify.HOTSPOT, regions.KINDS)  # the kind that changes labels must be accepted

    def test_a_good_entry_loads(self):
        self.assertEqual(self.load([self.GOOD]), [("Taiwan Strait", 24.0, 119.5, "interference hotspot")])

    def test_bad_entries_name_the_problem(self):
        cases = [
            ([{**self.GOOD, "why": "interference hot spot"}], "why must be one of"),  # a typo would skip the hotspot rule
            ([self.GOOD, self.GOOD], "used twice"),
            ([{**self.GOOD, "lat": 91}], "lat must be -90 to 90"),
            ([{**self.GOOD, "lon": "119.5"}], "must be numbers"),
            ([{**self.GOOD, "lat": True}], "must be numbers"),
            ([{k: v for k, v in self.GOOD.items() if k != "why"}], "exactly these fields"),
            ([{**self.GOOD, "name": " "}], "name must be some text"),
            ([], "non-empty list"),
            ("[{,}]", "not valid JSON"),
        ]
        for entries, message in cases:
            with self.subTest(message=message), self.assertRaisesRegex(ValueError, message):
                self.load(entries)

    def test_an_added_region_leaves_the_demo_day_unchanged(self):
        before, _ = demo.simulate()
        extra = regions.REGIONS + [("Taiwan Strait", 24.0, 119.5, "interference hotspot")]
        with mock.patch.object(demo, "REGIONS", extra):
            after, _ = demo.simulate()
        self.assertTrue(any(s["region"] == "Taiwan Strait" for s in after))
        self.assertEqual([s for s in after if s["region"] != "Taiwan Strait"], before)  # same planes, same labels


if __name__ == "__main__":
    unittest.main()
