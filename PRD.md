# Ionosphere-X: product outline

## Problem
GPS jamming and spoofing hit airliners every day, and big solar storms can degrade GPS too. Public maps such as gpsjam.org show *where* aircraft GPS was bad, but not *why*. Nobody lines the drops up live against space weather.

## Goal
A local-first, open-source tool that:
1. watches aircraft GPS health (`NIC`, `NACp`) in hotspot, aurora, and control regions worldwide,
2. shows live space weather (GOES X-ray flux, Kp index) next to it, and
3. labels each drop as **solar/geomagnetic**, **local interference**, or **plane equipment** (a false alarm).

## Users
- Aviation and radio hobbyists who want to know why GPS went bad
- Space-weather watchers who want to see real-world effects
- People reviewing the code on GitHub (clean, tested, documented)

## Non-goals
- Finding or tracking particular people or private aircraft
- Locating jammers precisely (only regions)
- Paid data, cloud hosting, or accounts

## Data sources
| Source | What | Limit |
|--------|------|-------|
| adsb.lol `/v2/point/{lat}/{lon}/{nm}` | Live aircraft within 250 nm, including `nic`, `nac_p`, `type`, `seen_pos` | 500 requests/day keyless; `429` + `Retry-After` when over |
| adsb.lol daily archive (ODbL) | Whole-day history, GitHub releases `adsblol/globe_history_YYYY` | About 3.3 GB a day (checked Dec 2026): not used; baselines come from our own diary |
| NOAA SWPC `json/goes/primary/xrays-1-day.json` | X-ray flux each minute | None stated |
| NOAA SWPC `products/noaa-planetary-k-index.json` | Kp every 3 hours | None stated |

## Definitions
- **Usable position:** `type` starts with `adsb` (direct ADS-B, not MLAT or TIS-B), has a position, `nic` and `nac_p`, was seen within 60 s, and is airborne (on-ground planes are skipped: buildings block GPS).
- **Degraded:** `NIC < 7` (containment radius 0.2 nm or more) or `NACp < 8` (error 0.05 nm or more).
- **Flare class:** from 0.1-0.8 nm flux: A < 1e-7 <= B < 1e-6 <= C < 1e-5 <= M < 1e-4 <= X.

## Classification (Phase 3, built)
Each poll, every region gets one label (`ionosphere_x/classify.py`). Plane equipment is already removed by the baseline filter below.

| # | Label | When (first match wins) |
|---|-------|------|
| 0 | **Normal** | Fewer than 3 confirmed drops in the region |
| - | **Unclassified** | Drops, but NOAA space weather could not be read: no guessing |
| 1 | **Solar Flare** | Peak X-ray M1.0 or higher in the last 30 min, the sun is up over the region's center, and a daylit region that is *not* a jamming hotspot has drops too |
| 2 | **Geomagnetic Storm** | Kp 6 or higher, the region is at 55 degrees latitude or more, and a high-latitude region that is *not* a jamming hotspot has drops too |
| 3 | **Localized Interference** | Any other drops: space weather is quiet, or it doesn't fit this place and time (an M flare while the region is in darkness) |

- **Hotspot check:** a space-weather label needs drops outside the jamming hotspots too, so everyday Black Sea / Eastern Mediterranean jamming during a flare stays Localized Interference.
- **Peak, not latest:** the flare test uses the highest 0.1-0.8 nm flux in the last 30 min, so a flare between two polls isn't missed.
- **Daylight:** sun elevation above 0 at the region's center (NOAA solar-position formulas, stdlib `math`).
- **Order:** if a flare and a storm overlap in a daylit high-latitude region, Solar Flare wins.
- **Event log:** every non-Normal label is appended to `data/events.jsonl`; each diary line also carries its label.
- Known limit: 55 degrees is geographic latitude, a stand-in for the magnetic latitude where aurora really happens.

## Baseline filtering (Phase 2, built)
- **Diary:** every poll appends one JSON line per region to `data/YYYY-MM-DD.jsonl`: time, X-ray class, Kp, and each usable plane's `hex`, position, altitude, `nic`, `nac_p` (no call signs). Roughly 30 KB a poll at night, a few MB a day.
- **Neighbor label** (same poll, within 50 nm) for each degraded plane: **shared** if at least 2 neighbors are degraded too, **lone** if not, **no neighbors** if fewer than 2 planes are nearby (a coverage gap).
- **Equipment:** over the last 7 days, a plane with at least 3 sightings that was *lone*-low in at least 80% of them. "Low while everyone nearby is fine" is a broken box; "low while everyone nearby is low" (a daily route through jamming) never counts.
- **Confirmed** = shared drops from planes not on the equipment list. This is the number the classifier uses.
- Known limit: a neighbor that is itself a known equipment plane still counts as low. It only matters if two broken boxes fly within 50 nm of a third low plane.

## Architecture
```
ionosphere_x/
  fetch.py     internet only: adsb.lol + NOAA, quota-aware
  process.py   pure functions: usable, degraded, region summary, flare class
  classify.py  pure functions: sun elevation, 30-min X-ray peak, region labels
  history.py   the diary: save/load data/YYYY-MM-DD.jsonl, append/read data/events.jsonl
  regions.py   reads and checks the watched regions (no network code, so the map can use them)
  regions.json the watched regions: name, center and why, one line each
  webmap.py    builds data/map.html from the diary; never imports fetch.py
  demo.py      simulated day (Black Sea jamming + M2.7 flare) for --demo
  poll.py      command line: regions, quota budget, text report with labels, saves the diary
tests/         offline tests (no network); run by .github/workflows/tests.yml on every push
docs/          demo.png, the README screenshot of the demo map
data/          the diary, events.jsonl and map.html (git-ignored)
web/           template.html (the map page) and land.json (Natural Earth outline)
```

## Phases
1. **Poller + report** (done)
2. **History:** save snapshots, per-plane baselines, neighbor comparison (done)
3. **Classifier:** the table above, with an event log (done)
4. **Map:** local web page, heatmap grid, live alerts (done)
5. **Publish-ready:** GitHub Actions runs the tests on Python 3.10 and 3.12; `--demo` map and README screenshot (done)

## Map (Phase 4, built)
- **One offline file:** `python -m ionosphere_x.webmap` (and every poll) writes `data/map.html` with the data, the land outline and the code inside. It is swapped in whole, so a reloading page never sees half a file.
- **Zero requests:** `webmap.py` only reads `data/` and `web/`; tests check that it never loads `fetch.py`, that it builds with the network blocked, and that the page links to no outside address.
- **Heatmap:** per hour, 1-degree squares with sightings (one plane in one poll) and degraded; under 5 sightings is drawn as a coverage gap. Python does the heavy lifting, so a week of diary becomes a small table.
- **Timeline:** X-ray peak and Kp lines, plus one row per region with every `events.jsonl` entry; click to jump the map.
- **Access:** plain buttons and slider with visible focus; keyboard shortcuts (arrows, Space, Esc); a region list repeats the map's numbers as text; labels are written out, not color only; no animation under reduced motion; no sideways scroll at 375 px.
- Known limit: the heatmap shows raw degraded share, without removing known equipment planes (the diary doesn't store which were equipment at the time).

## Success
- The control regions read near 0% degraded on quiet days.
- At least one known hotspot shows a clear, repeating signal.
- A real M/X flare or Kp >= 6 storm gets labeled correctly once one happens.

## Risks
- **Quota:** 8 regions use 8 requests a poll, so keyless polling is about every 26 minutes at most. A free feeder or adhoc key raises this.
- **Coverage:** volunteer receivers are thin over some hotspots, so few planes can mean no coverage.
- **Rare solar effects:** aircraft GPS rarely degrades from space weather, so the solar label may stay empty for months.

## Open questions
- ~~Is the daily archive small enough to build baselines from?~~ No: about 3.3 GB a day for the whole world. Our own diary is enough.
- Are 50 nm and 2 neighbors right? Revisit once a week of diary exists.
- Is 3 confirmed drops too strict when night-time coverage is thin? Revisit with the same week of diary.
- ~~Should the map be a static HTML file or a small local server?~~ Static: `data/map.html` holds everything, so viewing it can never cost an API request, and with polls 26+ minutes apart a server would add nothing.
