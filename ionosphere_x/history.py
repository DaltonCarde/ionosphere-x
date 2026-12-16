"""The plane diary: one JSON line per region per poll, in data/YYYY-MM-DD.jsonl (git-ignored),
plus data/events.jsonl with every non-Normal label."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BASELINE_DAYS = 7  # how far back a plane's history counts


EVENTS_FILE = "events.jsonl"  # only the non-Normal labels: small enough to read by eye


def _append(path, record):
    path.parent.mkdir(exist_ok=True)
    with open(path, "a+b") as f:
        if f.seek(0, 2):  # file not empty: make sure a half-written last line can't swallow this one
            f.seek(-1, 2)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write((json.dumps(record, separators=(",", ":")) + "\n").encode("utf-8"))


def save(snapshot, data_dir=DATA_DIR):
    """Append one region snapshot ({'time': ISO UTC, 'region', 'planes', ...}) to that day's file."""
    _append(data_dir / f"{snapshot['time'][:10]}.jsonl", snapshot)


def log_event(event, data_dir=DATA_DIR):
    """Append one labeled event ({'time', 'region', 'label', ...}) to the event log."""
    _append(data_dir / EVENTS_FILE, event)


def _read(path):
    """Yield each JSON line of a file, skipping (and reporting) lines that can't be read."""
    with open(path, encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            try:
                yield json.loads(line)
            except json.JSONDecodeError:
                # e.g. a line cut short when the computer shut down mid-write
                print(f"Skipped unreadable line {path.name}:{number}", file=sys.stderr)


def load(days=BASELINE_DAYS, data_dir=DATA_DIR, today=None):
    """Yield saved snapshots from the last `days` days, one at a time (a week can be tens of MB)."""
    today = today or datetime.now(timezone.utc).date()
    for n in range(days):
        path = data_dir / f"{today - timedelta(days=n)}.jsonl"
        if path.exists():
            yield from _read(path)


def load_events(data_dir=DATA_DIR):
    """Yield every logged event (nothing if no event has happened yet)."""
    path = data_dir / EVENTS_FILE
    if path.exists():
        yield from _read(path)
