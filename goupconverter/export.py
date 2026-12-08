"""Export: every imported session as CSV (one row per attempt, for spreadsheets)
and JSON (sessions with their attempts). Built from the session lines the
converter keeps after each import (data folder, sessions/*.json); nothing is
sent anywhere."""
import csv
import datetime
import json
import time
from pathlib import Path

from . import sessions

CSV_COLUMNS = ["date", "session_start", "place", "attempt", "boulder", "grade", "result", "ended_by",
               "start_s", "climb_s", "landing_g", "hr_avg", "hr_max", "hr_recovery", "project"]


def load(state):
    """Parsed sessions kept in the data folder, oldest first."""
    out = []
    for f in sorted((Path(state) / "sessions").glob("*.json")):
        try:
            out.append(sessions.parse_line(json.loads(f.read_text())["line"]))
        except (ValueError, KeyError, IndexError):
            continue                                  # a record this version can't read
    return sorted(out, key=lambda s: s["start"])


def _local(s):
    return datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc)


def _hr(s, a):
    vals = [h for h in s["hr"][a["start"]:a["end"] + 1] if h]
    return (round(sum(vals) / len(vals)), max(vals)) if vals else (None, None)


def attempts(s):
    """One dict per attempt, in the CSV's columns."""
    t = _local(s)
    rows = []
    for n, a in enumerate(s["attempts"], 1):
        avg, mx = _hr(s, a)
        rows.append({"date": t.strftime("%Y-%m-%d"), "session_start": t.strftime("%H:%M"), "place": s["place"],
                     "attempt": n, "boulder": a["problem"] + 1, "grade": a["grade"], "result": a["result"],
                     "ended_by": a["ended_by"], "start_s": a["start"], "climb_s": round(a["climb_ms"] / 1000, 1),
                     "landing_g": a["landing_g"] or None, "hr_avg": avg, "hr_max": mx,
                     "hr_recovery": a["hrr"] if a["hrr"] >= 0 else None,
                     "project": f'{a["project"]["colour"]} #{a["project"]["id"]}' if a.get("project") else None})
    return rows


def session_json(s):
    t = _local(s)
    return {"id": s["id"], "date": t.strftime("%Y-%m-%d"), "start": t.strftime("%H:%M"), "place": s["place"],
            "app_version": s["version"], "active_min": round(s["active"] / 60), "calories": s["kcal"],
            "avg_hr": s["avg_hr"], "max_hr": s["max_hr"],
            "training_effect": {"aerobic": s["ae"], "anaerobic": s.get("an")}, "max_g": s["max_g"],
            "attempts": [{k: v for k, v in r.items() if k not in ("date", "session_start", "place")}
                         for r in attempts(s)]}


def write(state, out_dir=None):
    """Writes goup-<date-time>.csv and .json; returns their paths (None if nothing to export)."""
    found = load(state)
    if not found:
        return None
    out = Path(out_dir) if out_dir else Path(state) / "exports"
    out.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d-%H%M%S")
    csv_path, json_path = out / f"goup-{stamp}.csv", out / f"goup-{stamp}.json"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for s in found:
            w.writerows(attempts(s))
    json_path.write_text(json.dumps([session_json(s) for s in found], ensure_ascii=False, indent=1), encoding="utf-8")
    return csv_path, json_path
