"""Offline tests for the Phase 4 map. Run: python -m unittest discover tests"""
import io
import json
import socket
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from datetime import datetime, timezone
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest import mock

from ionosphere_x import demo, fetch, history, poll, process, regions, webmap

REGIONS = [("Black Sea", 44.0, 34.0, "interference hotspot"), ("Central Florida", 28.5, -81.4, "quiet control")]


def snap(time, region, planes, label="Normal", kp=2.0):
    return {"time": time, "region": region, "label": label, "xray_peak": 3e-7, "kp": kp, "planes": planes}


def ac(lat, lon, drop=None):
    p = {"hex": "abc123", "lat": lat, "lon": lon, "nic": 0 if drop else 8, "nac_p": 0 if drop else 10}
    return {**p, "drop": drop} if drop else p


class Grid(unittest.TestCase):
    def test_degraded_sightings_split_by_cause(self):
        box = {**ac(44.2, 33.1, "lone"), "hex": "box1"}
        snaps = [
            snap("2026-12-16T11:05:00Z", "Black Sea", [ac(44.7, 33.2, "shared"), ac(44.1, 33.9, "shared"), box, ac(45.0, 33.0)],
                 label="Solar Flare"),
            snap("2026-12-16T11:40:00Z", "Black Sea", [ac(44.7, 33.2, "lone")], label="Localized Interference"),
            snap("2026-12-16T12:10:00Z", "Central Florida", [ac(28.5, -81.4, "lone")]),
        ]
        data = webmap.build_data(snaps, [], REGIONS, equipment={"box1"})
        self.assertEqual(data["causes"], [[0, 0, 2, 1, 0, 0, 1], [1, 1, 0, 0, 0, 1, 0]])
        for (_, _, n, bad), (*_, flare, local, storm, quiet, equip) in zip(data["region_hours"], data["causes"]):
            self.assertEqual(bad, flare + local + storm + quiet + equip)  # every degraded sighting has one cause

    def test_hour_range_fills_gaps(self):
        self.assertEqual(webmap.hour_range("2026-12-15T23", "2026-12-16T01"),
                         ["2026-12-15T23", "2026-12-16T00", "2026-12-16T01"])

    def test_planes_land_in_one_degree_squares(self):
        snaps = [
            snap("2026-12-16T01:17:39Z", "Black Sea", [ac(44.7, 33.2), ac(44.1, 33.9, "shared"), ac(45.0, 33.0)]),
            snap("2026-12-16T03:10:00Z", "Central Florida", [ac(28.5, -81.4, "lone")]),
        ]
        data = webmap.build_data(snaps, [], REGIONS)
        self.assertEqual(data["hours"], ["2026-12-16T01", "2026-12-16T02", "2026-12-16T03"])
        self.assertEqual(data["cells"], [[0, 44, 33, 2, 1], [0, 45, 33, 1, 0], [2, 28, -82, 1, 1]])  # west: floor
        self.assertEqual(data["region_hours"], [[0, 0, 3, 1], [2, 1, 1, 1]])
        self.assertEqual(data["min_planes"], 5)

    def test_polls_carry_space_weather_and_labels(self):
        snaps = [snap("2026-12-16T01:17:39Z", "Black Sea", [], "Localized Interference", kp=6.3),
                 snap("2026-12-16T01:17:39Z", "Central Florida", [])]
        polls = webmap.build_data(snaps, [], REGIONS)["polls"]
        self.assertEqual(len(polls), 1)
        self.assertEqual((polls[0]["kp"], polls[0]["xray"], polls[0]["h"]), (6.3, 3e-7, 0))
        self.assertEqual(polls[0]["labels"], {"Black Sea": "Localized Interference", "Central Florida": "Normal"})

    def test_events_outside_the_diary_window_are_dropped(self):
        events = [
            {"time": "2026-12-16T01:17:39Z", "region": "Black Sea", "label": "Localized Interference", "confirmed": 4},
            {"time": "2026-11-01T00:00:00Z", "region": "Black Sea", "label": "Solar Flare", "confirmed": 9},
        ]
        data = webmap.build_data([snap("2026-12-16T01:17:39Z", "Black Sea", [])], events, REGIONS)
        self.assertEqual(data["events"], [{"t": "2026-12-16T01:17:39Z", "h": 0, "region": "Black Sea",
                                           "label": "Localized Interference", "confirmed": 4}])

    def test_no_plane_ids_reach_the_page(self):
        data = webmap.build_data([snap("2026-12-16T01:17:39Z", "Black Sea", [ac(44.7, 33.2)])], [], REGIONS)
        self.assertNotIn("abc123", json.dumps(data))

    def test_empty_diary_still_builds(self):
        data = webmap.build_data([], [], REGIONS)
        self.assertEqual((data["hours"], data["cells"], data["polls"]), ([], [], []))


class Page(unittest.TestCase):
    def test_data_cannot_break_out_of_the_script_tag(self):
        html = webmap.render({"x": "</script><script>alert(1)</script>", "y": "<!--<script>", "z": "/*LAND*/null"},
                             [], "<script>/*DATA*/null;/*LAND*/null</script>")
        self.assertEqual(html.count("</script>"), 1)
        self.assertNotIn("<!--", html)
        self.assertIn('"z":"/*LAND*/null"', html)  # data that looks like a marker stays data

    def test_page_never_writes_html_from_data(self):
        template = (webmap.WEB_DIR / "template.html").read_text(encoding="utf-8")
        for risky in ("innerHTML", "outerHTML", "insertAdjacentHTML", "document.write"):
            self.assertNotIn(risky, template)

    def test_template_without_markers_is_refused(self):
        with self.assertRaises(ValueError):
            webmap.render({}, [], "<p>no markers</p>")

    def test_page_links_to_nothing_outside(self):
        template = (webmap.WEB_DIR / "template.html").read_text(encoding="utf-8")
        # no CDN, no tiles, no fonts: works offline, leaks nothing
        for outside in ("://", "@import", "src=", "href=", "url("):
            self.assertNotIn(outside, template)

    def test_land_outline_is_lon_lat_rings(self):
        land = json.loads((webmap.WEB_DIR / "land.json").read_text(encoding="utf-8"))
        self.assertGreater(len(land), 100)
        self.assertTrue(all(-180 <= lon <= 180 and -90 <= lat <= 90 for ring in land for lon, lat in ring))


class Demo(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snaps, cls.events = demo.simulate()

    def labels(self, region):
        return {e["label"] for e in self.events if e["region"] == region}

    def test_demo_tells_the_jamming_and_flare_story(self):
        self.assertIn("Localized Interference", self.labels("Black Sea"))
        flare = {e["region"] for e in self.events if e["label"] == "Solar Flare"}
        self.assertIn("Central Europe", flare)
        self.assertNotIn("Central Florida", flare)  # 11:00 UTC is night in Florida: the flare can't reach it
        self.assertGreater(sum(c[6] for c in webmap.build_data(self.snaps, self.events,
            equipment=process.equipment_hexes(self.snaps))["causes"]), 0)  # broken boxes are found
        self.assertNotIn("Alaska", flare)

    def test_demo_is_the_same_every_time(self):
        self.assertEqual(demo.simulate()[1], self.events)

    def test_demo_map_is_marked_simulated_and_leaves_the_real_map_alone(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = webmap.write_map(Path(tmp), simulated=True)
            self.assertEqual(out.name, "demo_map.html")
            self.assertFalse((Path(tmp) / webmap.MAP_FILE).exists())
            self.assertIn("Simulated demo data, not real observations", out.read_text(encoding="utf-8"))


class NoInternet(unittest.TestCase):
    def test_map_builds_with_the_network_switched_off(self):
        def refuse(*args, **kwargs):
            raise AssertionError("the map tried to use the network")

        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(socket.socket, "connect", refuse), mock.patch.object(urllib.request, "urlopen", refuse):
            folder = Path(tmp)
            history.save(snap("2026-12-16T01:17:39Z", "Black Sea", [ac(44.7, 33.2, "shared")]), folder)
            history.log_event({"time": "2026-12-16T01:17:39Z", "region": "Black Sea",
                               "label": "Localized Interference", "confirmed": 3}, folder)
            out = webmap.write_map(folder, now=datetime(2026, 12, 16, 2, tzinfo=timezone.utc))
            html = out.read_text(encoding="utf-8")
        self.assertIn('"label":"Localized Interference"', html)
        self.assertNotIn("/*DATA*/null", html)

    def test_map_code_never_loads_the_fetcher(self):
        check = "import sys, ionosphere_x.webmap; print('ionosphere_x.fetch' in sys.modules)"
        result = subprocess.run([sys.executable, "-c", check], capture_output=True, text=True, check=True,
                                cwd=Path(__file__).resolve().parent.parent)
        self.assertEqual(result.stdout.strip(), "False")

    def test_a_broken_map_never_stops_polling(self):
        with mock.patch.object(fetch, "space_weather", side_effect=urllib.error.URLError("offline")), \
                mock.patch.object(fetch, "aircraft_near", return_value=[]), \
                mock.patch.object(history, "load", return_value=[]), \
                mock.patch.object(history, "save"), mock.patch.object(poll.time, "sleep"), \
                mock.patch.object(webmap, "write_map", side_effect=TypeError("bad diary line")), \
                redirect_stdout(io.StringIO()), redirect_stderr(io.StringIO()) as err:
            poll.poll_once()  # must not raise
        self.assertIn("Could not update the map", err.getvalue())

    def test_region_radius_matches_the_fetcher(self):
        self.assertEqual(regions.RADIUS_NM, fetch.MAX_RADIUS_NM)


if __name__ == "__main__":
    unittest.main()
