# Ionosphere-X

![Ionosphere-X with its globe showing the simulated solar flare at 11 UTC](docs/banner.png)

[![tests](https://github.com/DaltonCarde/ionosphere-x/actions/workflows/tests.yml/badge.svg)](https://github.com/DaltonCarde/ionosphere-x/actions/workflows/tests.yml)

**Jamming, or the sun?** Ionosphere-X compares aircraft GPS quality with space weather to help explain where and when degraded signals appear.

Aircraft broadcast how confident they are in their navigation solution. Ionosphere-X checks those reports against each aircraft’s history, nearby aircraft and NOAA space weather. It groups the results by region so you can follow a change from a single hour to a full week.

**[Explore the simulated demo](https://daltoncarde.github.io/ionosphere-x/)** · [How it works](#how-it-works) · [Reading the dashboard](#the-map)

![Black Sea regional map and hourly timeline during the simulated solar flare](docs/demo.png)

*The demo uses simulated data. At 11 UTC, four sunlit regions are flagged during an M2.7 flare. The Black Sea also shows local interference at other hours.*

> Phase 4 includes the poller, diary, per-aircraft baselines, neighbor checks, classifier and offline dashboard. See [PRD.md](PRD.md).

## Quick start

Needs Python 3.10+. No extra packages.

```powershell
python -m ionosphere_x.poll            # one snapshot of every region (also saved to data/)
python -m ionosphere_x.poll --every 30 # keep going, one snapshot every 30 minutes
python -m ionosphere_x.webmap          # rebuild data/map.html by hand (polls do it for you)
python -m ionosphere_x.webmap --demo   # data/demo_map.html from simulated data, no polling needed
python -m unittest discover tests      # offline self-tests (GitHub Actions runs them on every push)
```

An adsb.lol key is optional. If you have one, put it in the `ADSBLOL_API_KEY` environment variable, never in code.

## How it works

| Part | File | Job |
|------|------|-----|
| Fetcher | `ionosphere_x/fetch.py` | The only part that uses the internet: adsb.lol aircraft near a point, NOAA X-ray flux and Kp index |
| Processor | `ionosphere_x/process.py` | Keeps fresh, direct ADS-B positions; marks GPS as degraded when `NIC < 7` or `NACp < 8`; turns X-ray flux into a flare class (A/B/C/M/X) |
| Neighbors and baselines | `ionosphere_x/process.py` | Labels each low plane by the planes within 50 nm: **shared** (2+ neighbors low too), **lone** (neighbors fine) or **no neighbors** (coverage gap). A plane that is lone-low in at least 80% of 3+ sightings over 7 days is **equipment** and left out |
| Diary | `ionosphere_x/history.py` | Appends each region snapshot to `data/YYYY-MM-DD.jsonl` (git-ignored; no call signs) and reads the last 7 days back |
| Classifier | `ionosphere_x/classify.py` | Labels each region from its confirmed drops, the 30-minute peak X-ray, Kp, whether the sun is up there, and what the other regions show (rules below) |
| Output | `ionosphere_x/poll.py` | Polls each region, prints a report, saves the diary and `data/events.jsonl` (every non-Normal label), rebuilds the map, and stays inside the free daily quota |
| Map | `ionosphere_x/webmap.py` + `web/template.html` | Turns the last 7 days of diary into `data/map.html`: one offline page with Globe, Map and Analytics |

## Reading the report

| Column | Meaning |
|--------|---------|
| Planes | Usable direct ADS-B positions in the 250 nm circle |
| Degraded / Share | Planes with `NIC < 7` or `NACp < 8`, and their share |
| Confirmed | Degraded planes with at least 2 low neighbors within 50 nm, minus known equipment planes: the number to trust |
| Equip | Degraded planes the diary already knows as broken boxes |
| Label | The region's classification (rules below) |

The equipment list needs history, so it stays near empty for the first day or so of polling. At night, few planes fly over some hotspots, so many drops are **no neighbors**: that means "can't tell", not "fine".

### Labels

| # | Label | When (first match wins) |
|---|-------|------|
| 0 | **Normal** | Fewer than 3 confirmed drops in the region |
| - | **Unclassified** | Drops, but NOAA space weather could not be read: no guessing |
| 1 | **Solar Flare** | Peak X-ray M1.0 or higher in the last 30 min, the sun is up over the region's center, and a daylit region that is *not* a jamming hotspot has drops too |
| 2 | **Geomagnetic Storm** | Kp 6 or higher, the region is at 55 degrees latitude or more, and a high-latitude region that is *not* a jamming hotspot has drops too |
| 3 | **Localized Interference** | Any other drops: space weather is quiet, or it doesn't fit this place and time (an M flare while the region is in darkness) |

The *not a jamming hotspot* check matters: the Black Sea and Eastern Mediterranean are jammed almost daily, and without it that jamming would be blamed on the sun whenever a flare happens. Real flares and storms hit wide areas, so they also show up in aurora zones or control regions. Solar Flare and Geomagnetic Storm are rare, so expect Normal and Localized Interference most days.

## The map

Open `data/map.html` in a browser. The entire dashboard runs from this one file, including the Earth imagery, region data and charts. Opening it makes no requests to adsb.lol: the map code never loads the fetcher, and a test builds the map with the network switched off. Every poll rebuilds it.

The simulated version opens from `data/demo_map.html`. `--demo` builds it from `ionosphere_x/demo.py`: made-up planes that go through the real neighbor check and classifier, with a label saying the data is simulated.

### Globe

Drag the globe to rotate it. Select a pin to inspect a region, or choose **Explore affected regions** to open the flagged region with the highest degraded share. The globe reports the selected hour.

![Globe showing the four sunlit regions flagged during the simulated flare](docs/globe.png)

### World and regional map

Choose **Regions → World map** to compare all watched regions. **This hour** is the percentage of degraded sightings in the selected hour. The adjacent rate covers the available part of the rolling window. For example, at 11 UTC the demo has 12 hours available. In the Black Sea, 72 of 140 sightings degraded that hour (51.4%), compared with 312 of 1,376 across the window (22.7%).

![World overview comparing hourly and rolling percentages for the eight demo regions](docs/world.png)

- **Layers** lets you choose 6 hours, 24 hours or 7 days and toggle the heatmap, labels or night shading. The map shows the hours actually included.
- Each dot represents a 1° cell. A sighting is one aircraft in one poll. A dashed circle means fewer than five sightings, too few to calculate a reliable rate. Select a cell to see its counts.
- The region marker reflects the latest available classification in the window. A high degraded share alone does not determine that classification. The amber path tracks where the Sun will be overhead over the next six hours.
- Select a region to see its trend, the breakdown by cause and the worst hour in the window. Equipment counts are shown separately. Select its pin again for a closer look.

<details><summary>Black Sea close-up</summary>

![Black Sea zoom showing one-degree cells, nearby cities and degraded sightings by cause](docs/zoom.png)

</details>

### Analytics and playback

Use the comparison menu to plot a region against all watched regions. Select a point on the chart to change the hour. **Event timeline** shows X-ray flux, Kp and individual region events. Select an event to open its region and hour.

![Hourly degraded sightings in the Black Sea and across all regions in the simulated demo](docs/analytics.png)

- Use the left and right arrows to step through hours, Space to play or pause, and Escape on the map to return to World view. Reduced motion disables automatic playback and pulses.
- **Export** saves the current globe, map or comparison chart as a PNG, or copies a text summary. The dashboard contains aggregate sightings and region totals. It omits aircraft IDs and call signs.
- The demo is labeled **Simulated data**. A diary more than two hours behind shows **Not live**. When you stay at the latest hour, the local diary page reloads every five minutes while idle.
- A link can select a region and time. For example, append `#view=Black+Sea&win=24&hour=2026-03-20T11` to the demo address.

[View the mobile dashboard](docs/mobile.png)

## Watched regions

Known interference hotspots (Baltic, Black Sea, Eastern Mediterranean), aurora zones (Iceland, Alaska, northern Scandinavia), and quiet control regions (Central Europe, Central Florida). Each one is a 250 nm circle, the largest the API allows.

The list lives in [`ionosphere_x/regions.json`](ionosphere_x/regions.json). To watch another place, add one line:

```json
{"name": "Taiwan Strait", "lat": 24.0, "lon": 119.5, "why": "interference hotspot"}
```

`why` must be `interference hotspot`, `aurora zone` or `quiet control`. Hotspots matter to the labels: drops there never count as proof of a solar flare or storm. The file is checked on every run, and a mistake (a misspelled `why`, a name used twice, a latitude past 90) stops with a message naming the region. More regions mean more requests per poll, so the shortest `--every` interval grows to stay inside the free daily limit.

## Data sources and credits

- **Aircraft:** [adsb.lol](https://adsb.lol), community-run, data under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Keyless use is limited to 500 requests a day per IP, so the poller refuses to poll faster than that budget allows.
- **Space weather:** [NOAA Space Weather Prediction Center](https://www.swpc.noaa.gov/) JSON feeds (US government, public domain): GOES X-ray flux and the planetary Kp index.
- **Map outline:** [Natural Earth](https://www.naturalearthdata.com/) 1:110m land (public domain), rounded to 0.01 degree in `web/land.json`. City and sea label positions (about 250 places worldwide, so added regions get names too) are hand-placed in `web/template.html`.
- **Earth imagery** adapted from NASA Earth Observatory’s [Blue Marble](https://science.nasa.gov/earth/earth-observatory/blue-marble-next-generation/base-topography/) and [Black Marble](https://science.nasa.gov/earth/earth-observatory/earth-at-night/maps/).
- **Interface icons** by [Lucide](https://lucide.dev/). License text is embedded in the template.

Coverage depends on volunteer receivers, so a region with few planes is a gap in coverage, not proof that the sky is clean.

## Roadmap

1. Phase 1: poller and text report (done)
2. Phase 2: save snapshots, per-plane baselines, neighbor comparison (done)
3. Phase 3: space weather vs. interference classifier with an event log (done)
4. Phase 4: offline web map with a heatmap and event timeline (now)

## License

MIT for the code. The data keeps its own license (see above).
