# Ionosphere-X

**Live GPS-health radar for the world's airspace, lined up against space weather.**

Airliners broadcast how sure they are of their own GPS position (`NIC` and `NACp`) many times a second. When GPS gets jammed, or when a solar storm scrambles the upper atmosphere, those numbers drop. Ionosphere-X watches those numbers in hotspot regions around the world, puts live NOAA space weather next to them, keeps a diary of every poll, and checks each drop against the plane's own history and its neighbors, so a broken GPS box on one plane isn't mistaken for jamming. Next it sorts real drops into **space weather** or **local interference**.

> Status: Phase 2. Poller, diary, per-plane baselines and neighbor checks work; the classifier and the map are next. See [PRD.md](PRD.md).

## Quick start

Needs Python 3.10+. No extra packages.

```powershell
python -m ionosphere_x.poll            # one snapshot of every region (also saved to data/)
python -m ionosphere_x.poll --every 30 # keep going, one snapshot every 30 minutes
python -m unittest discover tests      # offline self-tests
```

An adsb.lol key is optional. If you have one, put it in the `ADSBLOL_API_KEY` environment variable, never in code.

## How it works

| Part | File | Job |
|------|------|-----|
| Fetcher | `ionosphere_x/fetch.py` | The only part that uses the internet: adsb.lol aircraft near a point, NOAA X-ray flux and Kp index |
| Processor | `ionosphere_x/process.py` | Keeps fresh, direct ADS-B positions; marks GPS as degraded when `NIC < 7` or `NACp < 8`; turns X-ray flux into a flare class (A/B/C/M/X) |
| Neighbors and baselines | `ionosphere_x/process.py` | Labels each low plane by the planes within 50 nm: **shared** (2+ neighbors low too), **lone** (neighbors fine) or **no neighbors** (coverage gap). A plane that is lone-low in at least 80% of 3+ sightings over 7 days is **equipment** and left out |
| Diary | `ionosphere_x/history.py` | Appends each region snapshot to `data/YYYY-MM-DD.jsonl` (git-ignored; no call signs) and reads the last 7 days back |
| Output | `ionosphere_x/poll.py` | Polls each region, prints a report, saves the diary, and stays inside the free daily quota |

## Reading the report

| Column | Meaning |
|--------|---------|
| Planes | Usable direct ADS-B positions in the 250 nm circle |
| Degraded / Share | Planes with `NIC < 7` or `NACp < 8`, and their share |
| Confirmed | Degraded planes with at least 2 low neighbors within 50 nm, minus known equipment planes: the number to trust |
| Equip | Degraded planes the diary already knows as broken boxes |

The equipment list needs history, so it stays near empty for the first day or so of polling. At night, few planes fly over some hotspots, so many drops are **no neighbors**: that means "can't tell", not "fine".

## Watched regions

Known interference hotspots (Baltic, Black Sea, Eastern Mediterranean), aurora zones (Iceland, Alaska, northern Scandinavia), and quiet control regions (Central Europe, Central Florida). Each one is a 250 nm circle, the largest the API allows. The list lives in `ionosphere_x/poll.py`.

## Data sources and credits

- **Aircraft:** [adsb.lol](https://adsb.lol), community-run, data under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Keyless use is limited to 500 requests a day per IP, so the poller refuses to poll faster than that budget allows.
- **Space weather:** [NOAA Space Weather Prediction Center](https://www.swpc.noaa.gov/) JSON feeds (US government, public domain): GOES X-ray flux and the planetary Kp index.

Coverage depends on volunteer receivers, so a region with few planes is a gap in coverage, not proof that the sky is clean.

## Roadmap

1. Phase 1: poller and text report (done)
2. Phase 2: save snapshots, per-plane baselines, neighbor comparison (now)
3. Phase 3: space weather vs. interference classifier
4. Phase 4: local web map with a heatmap and live alerts

## License

MIT for the code. The data keeps its own license (see above).
