"""Export: the sessions imported from the watch and not exported yet, as CSV
(one row per attempt, for spreadsheets) and JSON (sessions with their attempts).
Built from the session lines the converter keeps after each import (data
folder, sessions/*.json); exported ids are remembered in exported.json.
Nothing is sent anywhere."""
import csv
import datetime
import json
import time
from pathlib import Path

from . import sessions

CSV_COLUMNS = ["date", "session_start", "place", "attempt", "boulder", "grade", "result", "ended_by",
               "start_s", "climb_s", "landing_g", "hr_avg", "hr_max", "hr_recovery", "project",
               "sport", "style", "height_m", "falls", "takes"]          # the last five: JustGoHigher (boulder = route)


def load(state, skip=()):
    """Parsed sessions kept in the data folder, oldest first, without the ids in skip."""
    out = []
    for f in sorted((Path(state) / "sessions").glob("*.json")):
        if f.stem in skip:
            continue
        try:
            s = sessions.parse_line(json.loads(f.read_text())["line"])
        except (ValueError, KeyError, IndexError):
            continue                                  # a record this version can't read
        s["_record"] = f.stem
        out.append(s)
    return sorted(out, key=lambda s: s["start"])


def exported(state):
    """Ids already exported. Before 0.2.12 nothing was remembered: the ids in earlier
    export files count, so the first export after the update doesn't repeat them."""
    f = Path(state) / "exported.json"
    if f.exists():
        return set(json.loads(f.read_text()))
    done = set()
    for old in (Path(state) / "exports").glob("goup-*.json"):
        try:
            done |= {str(x["id"]) for x in json.loads(old.read_text(encoding="utf-8"))}
        except (ValueError, KeyError, TypeError):
            continue
    return done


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
                     "project": f'{a["project"]["colour"]} #{a["project"]["id"]}' if a.get("project") else None,
                     "sport": "rope" if s.get("sport") == "climb" else "bouldering", "style": a.get("style"),
                     "height_m": a.get("height"), "falls": a.get("falls"), "takes": a.get("takes")})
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
    """Writes goup-<date-time>.csv and .json with the sessions not exported yet; returns
    their paths (None if there is nothing new) and remembers the exported ids."""
    done = exported(state)
    found = load(state, skip=done)
    if not found:
        return None
    out = Path(out_dir) if out_dir else Path(state) / "exports"
    out.mkdir(parents=True, exist_ok=True)
    stamp, n = time.strftime("%Y-%m-%d-%H%M%S"), 1
    while (out / f"goup-{stamp}.json").exists():           # two exports in one second
        n += 1
        stamp = f"{stamp.split('_')[0]}_{n}"
    csv_path, json_path = out / f"goup-{stamp}.csv", out / f"goup-{stamp}.json"
    with open(csv_path, "w", newline="", encoding="utf-8") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        for s in found:
            w.writerows(attempts(s))
    json_path.write_text(json.dumps([session_json(s) for s in found], ensure_ascii=False, indent=1), encoding="utf-8")
    (Path(state) / "exported.json").write_text(json.dumps(sorted(done | {s["_record"] for s in found})))
    return csv_path, json_path, len(found)
