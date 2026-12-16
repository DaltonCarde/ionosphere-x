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

## Classification (Phase 3)
| Pattern | Label |
|---------|-------|
| One plane low over and over, neighbors fine | Plane equipment (filtered out) |
| Many planes in one region low, other regions fine, space weather quiet | Local interference |
| Low readings across the daylit side during an M/X flare | Solar (flare) |
| Low readings at high latitudes while Kp >= 6 | Geomagnetic (aurora zone) |

## Baseline filtering (Phase 2, built)
- **Diary:** every poll appends one JSON line per region to `data/YYYY-MM-DD.jsonl`: time, X-ray class, Kp, and each usable plane's `hex`, position, altitude, `nic`, `nac_p` (no call signs). Roughly 30 KB a poll at night, a few MB a day.
- **Neighbor label** (same poll, within 50 nm) for each degraded plane: **shared** if at least 2 neighbors are degraded too, **lone** if not, **no neighbors** if fewer than 2 planes are nearby (a coverage gap).
- **Equipment:** over the last 7 days, a plane with at least 3 sightings that was *lone*-low in at least 80% of them. "Low while everyone nearby is fine" is a broken box; "low while everyone nearby is low" (a daily route through jamming) never counts.
- **Confirmed** = shared drops from planes not on the equipment list. This is the number Phase 3 will classify.
- Known limit: a neighbor that is itself a known equipment plane still counts as low. It only matters if two broken boxes fly within 50 nm of a third low plane.

## Architecture
```
ionosphere_x/
  fetch.py     internet only: adsb.lol + NOAA, quota-aware
  process.py   pure functions: usable, degraded, region summary, flare class
  history.py   the diary: save/load data/YYYY-MM-DD.jsonl
  poll.py      command line: regions, quota budget, text report, saves the diary
tests/         offline tests (no network)
data/          the diary (git-ignored)
web/           local map (Phase 4)
```

## Phases
1. **Poller + report** (done)
2. **History:** save snapshots, per-plane baselines, neighbor comparison (done)
3. **Classifier:** the table above, with an event log
4. **Map:** local web page, heatmap grid, live alerts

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
- Should the map be a static HTML file or a small local server?
