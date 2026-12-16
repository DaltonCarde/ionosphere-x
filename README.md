# Ionosphere-X

[![tests](https://github.com/DaltonCarde/ionosphere-x/actions/workflows/tests.yml/badge.svg)](https://github.com/DaltonCarde/ionosphere-x/actions/workflows/tests.yml)

![Ionosphere-X: Jamming, or the sun? GPS health of the world's airspace, lined up against space weather](docs/banner.png)

**Live GPS-health radar for the world's airspace, lined up against space weather.**

Airliners broadcast how sure they are of their own GPS position (`NIC` and `NACp`) many times a second. When GPS gets jammed, or when a solar storm scrambles the upper atmosphere, those numbers drop. Ionosphere-X watches those numbers in hotspot regions around the world, puts live NOAA space weather next to them, keeps a diary of every poll, and checks each drop against the plane's own history and its neighbors, so a broken GPS box on one plane isn't mistaken for jamming. Then it labels each region **Solar Flare**, **Geomagnetic Storm**, **Localized Interference** or **Normal**.

> Status: Phase 4. Poller, diary, per-plane baselines, neighbor checks, classifier and an offline map all work. See [PRD.md](PRD.md).

![Ionosphere-X map: a status strip, a world heatmap with the night side shaded, a region list, and an event timeline showing Black Sea jamming and an M2.7 solar flare](docs/demo.png)

*The map, built from **simulated** demo data (`python -m ionosphere_x.webmap --demo`): a day of Black Sea jamming plus an M2.7 solar flare at 11:00 UTC. The flare is labeled only in sunlit regions; Florida and Alaska, in darkness, stay Normal.*

**[Try the live demo map in your browser](https://daltoncarde.github.io/ionosphere-x/)**: the same simulated day, nothing to install.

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
| Map | `ionosphere_x/webmap.py` + `web/template.html` | Turns the last 7 days of diary into `data/map.html`: one offline page with the heatmap and the event timeline |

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

Open `data/map.html` in any browser (double-click it). It is one self-contained file: no server, no map tiles, no outside scripts, and **no adsb.lol requests**. The map code never loads the fetcher, and a test builds the map with the network switched off. Every poll rebuilds it, and an open page reloads itself every 5 minutes.

![Zoomed in on the Black Sea: see-through red squares over the coastline, cities such as Odesa, Sevastopol and Istanbul, sea names, a 100 nm scale bar and latitude/longitude at the edges](docs/zoom.png)

*Click a region to zoom in (simulated demo data shown).*

- **At a glance:** one sentence names the worst flagged region, and a strip shows the X-ray class, Kp, regions flagged and the degraded share at the selected hour.
- **Heatmap:** 1-degree squares stepping from gray to red by the share of degraded sightings. Squares with fewer than 5 sightings (one plane in one poll) are dashed gray: no coverage, not a clean sky. Region circles take the color of their latest label, and flagged ones pulse.
- **Night side:** the half of the Earth in darkness at the selected hour is shaded with a soft twilight edge, and the point under the sun is marked with a dashed path for the next 6 hours, so you can see why a flare only hits sunlit regions and which ones it will reach next.
- **Causes:** a card splits the degraded sightings in the window by the label their region had at that poll (solar flare, local interference, storm, no event), with planes on the equipment list counted apart. A link jumps to the worst hour in the window.
- **Views and time:** a World view framed to fit the watched regions (when the sun is outside the frame, its marker waits at the nearer edge) plus one zoom button per region (zoomed in, the squares turn see-through with the coastline drawn over them, and the map shows the region name, big cities, seas, a scale bar and latitude/longitude at the edges); a time slider, a 6 h / 24 h / 7 day window, and Play. A region list beside the map repeats the numbers as text, with each region's usual level over the whole diary and a red "2.1× usual" when the window runs well above it. Hover or tap for details. Pulses, fades and Play switch off if your system asks for reduced motion.
- **Old data warning:** if the last poll is more than 2 hours old, an amber line says the map is not live, so a stopped poller can't pass for a quiet sky.
- **Share and keys:** Export PNG saves the map with a caption; Copy summary copies the one-line finding with the X-ray and Kp numbers. Left and Right arrows step one hour, Space plays or pauses, Esc returns to the World view.
- **Event timeline:** the X-ray peak and Kp over time, then one row per region with a colored block for every event in `data/events.jsonl`. Click a block to jump the map there.
- **Privacy:** the page only holds squares and region totals, never plane ids or call signs.
- **Links:** add `#view=Black+Sea&win=24&hour=2026-03-20T11` to the file's address to open a region, window and hour directly.
- **Demo:** `--demo` writes `data/demo_map.html` from `ionosphere_x/demo.py`: made-up planes that go through the real neighbor check and classifier, with a banner saying the data is simulated.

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

Coverage depends on volunteer receivers, so a region with few planes is a gap in coverage, not proof that the sky is clean.

## Roadmap

1. Phase 1: poller and text report (done)
2. Phase 2: save snapshots, per-plane baselines, neighbor comparison (done)
3. Phase 3: space weather vs. interference classifier with an event log (done)
4. Phase 4: offline web map with a heatmap and event timeline (now)

## License

MIT for the code. The data keeps its own license (see above).
