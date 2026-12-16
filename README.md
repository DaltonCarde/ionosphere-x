# Ionosphere-X

**Live GPS-health radar for the world's airspace, lined up against space weather.**

Airliners broadcast how sure they are of their own GPS position (`NIC` and `NACp`) many times a second. When GPS gets jammed, or when a solar storm scrambles the upper atmosphere, those numbers drop. Ionosphere-X watches those numbers in hotspot regions around the world, puts live NOAA space weather next to them, and (next phase) sorts each drop into **space weather** or **local interference**.

> Status: Phase 1 prototype. The poller works; the map and the classifier are next. See [PRD.md](PRD.md).

## Quick start

Needs Python 3.10+. No extra packages.

```powershell
python -m ionosphere_x.poll            # one snapshot of every region
python -m ionosphere_x.poll --every 30 # keep going, one snapshot every 30 minutes
python -m unittest discover tests      # offline self-tests
```

An adsb.lol key is optional. If you have one, put it in the `ADSBLOL_API_KEY` environment variable, never in code.

## How it works

| Part | File | Job |
|------|------|-----|
| Fetcher | `ionosphere_x/fetch.py` | The only part that uses the internet: adsb.lol aircraft near a point, NOAA X-ray flux and Kp index |
| Processor | `ionosphere_x/process.py` | Keeps fresh, direct ADS-B positions; marks GPS as degraded when `NIC < 7` or `NACp < 8`; turns X-ray flux into a flare class (A/B/C/M/X) |
| Output | `ionosphere_x/poll.py` | Polls each region, prints a report, and stays inside the free daily quota |

## Watched regions

Known interference hotspots (Baltic, Black Sea, Eastern Mediterranean), aurora zones (Iceland, Alaska, northern Scandinavia), and quiet control regions (Central Europe, Central Florida). Each one is a 250 nm circle, the largest the API allows. The list lives in `ionosphere_x/poll.py`.

## Data sources and credits

- **Aircraft:** [adsb.lol](https://adsb.lol), community-run, data under [ODbL 1.0](https://opendatacommons.org/licenses/odbl/1-0/). Keyless use is limited to 500 requests a day per IP, so the poller refuses to poll faster than that budget allows.
- **Space weather:** [NOAA Space Weather Prediction Center](https://www.swpc.noaa.gov/) JSON feeds (US government, public domain): GOES X-ray flux and the planetary Kp index.

Coverage depends on volunteer receivers, so a region with few planes is a gap in coverage, not proof that the sky is clean.

## Roadmap

1. Phase 1: poller and text report (now)
2. Phase 2: save snapshots, per-plane baselines, neighbor comparison
3. Phase 3: space weather vs. interference classifier
4. Phase 4: local web map with a heatmap and live alerts

## License

MIT for the code. The data keeps its own license (see above).
