"""The plane diary: one JSON line per region per poll, in data/YYYY-MM-DD.jsonl (git-ignored)."""
import json
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
BASELINE_DAYS = 7  # how far back a plane's history counts


def save(snapshot, data_dir=DATA_DIR):
    """Append one region snapshot ({'time': ISO UTC, 'region', 'planes', ...}) to that day's file."""
    data_dir.mkdir(exist_ok=True)
    with open(data_dir / f"{snapshot['time'][:10]}.jsonl", "a+b") as f:
        if f.seek(0, 2):  # file not empty: make sure a half-written last line can't swallow this one
            f.seek(-1, 2)
            if f.read(1) != b"\n":
                f.write(b"\n")
        f.write((json.dumps(snapshot, separators=(",", ":")) + "\n").encode("utf-8"))


def load(days=BASELINE_DAYS, data_dir=DATA_DIR, today=None):
    """Yield saved snapshots from the last `days` days, one at a time (a week can be tens of MB)."""
    today = today or datetime.now(timezone.utc).date()
    for n in range(days):
        path = data_dir / f"{today - timedelta(days=n)}.jsonl"
        if not path.exists():
            continue
        with open(path, encoding="utf-8") as f:
            for number, line in enumerate(f, 1):
                try:
                    yield json.loads(line)
                except json.JSONDecodeError:
                    # e.g. a line cut short when the computer shut down mid-write
                    print(f"Skipped unreadable diary line {path.name}:{number}", file=sys.stderr)
