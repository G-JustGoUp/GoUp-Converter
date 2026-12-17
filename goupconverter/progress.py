"""Progress: the imported sessions week by week, and every project's tries across
sessions. Reads the sessions kept at import (sessions/<id>.json in the data folder),
with the corrections made in Edit sessions."""
import datetime
import json
import statistics
import tkinter as tk
from pathlib import Path
from tkinter import ttk

from . import core, edits, sessions
from .theme import BG, FG, FIELD, MUTED, SELECT

SCALE_NAMES = {0: "Font", 1: "V", 2: "circuit", 10: "French", 11: "UIAA", 12: "YDS", 13: "circuit"}
SPORTS = ("boulder", "climb")          # JustGoUp, JustGoHigher: each has its own dashboards


def load(state=None, sport="boulder"):
    """Every imported session of one sport ("boulder": JustGoUp, "climb": JustGoHigher), oldest first:
    parse_line's dict plus "scale" (JustGoHigher's: sessions.ROPE_OFFSET + its own) and, per attempt,
    "g" (the grade's index on that scale)."""
    if sport == "all":
        return sorted((s for k in SPORTS for s in load(state, k)), key=lambda s: s["start"])
    state = Path(state or core.data_dir())
    out = []
    for f in sorted((state / "sessions").glob("*.json")) if (state / "sessions").exists() else []:
        try:
            rec = json.loads(f.read_text())
            if sessions.sport_of(rec["line"]) != sport:
                continue
            s = sessions.parse_line(rec["line"], rec.get("circuits"))
        except (ValueError, KeyError, IndexError):
            continue
        head = rec["line"].split("|")[2].split(",")
        s["scale"] = int(head[15]) if len(head) > 15 and head[15].isdigit() else 0
        _, fields = edits.split(rec["line"])
        if sport == "climb":
            s["scale"] += sessions.ROPE_OFFSET
            good = [f for f in fields if len(f) >= 14 and f[4] in ("F", "S", "T")]
        else:
            good = [f for f in fields if len(f) >= 9 and f[4] in ("F", "S", "X")]   # as parse_line keeps them
        for a, f in zip(s["attempts"], good):
            a["g"] = int(f[3])
        out.append(s)
    return sorted(out, key=lambda s: s["start"])


def day(s):
    return datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc).date()


def boulders_of(s):
    """[(attempts of one boulder)] in the order climbed."""
    out = []
    for a in s["attempts"]:
        if not out or out[-1][0]["problem"] != a["problem"]:
            out.append([])
        out[-1].append(a)
    return out


def _hardest(items):
    """'6C' or '6C · V4' (one per scale): the hardest of (scale, index, name)."""
    best = {}
    for scale, g, name in items:
        if scale not in best or g > best[scale][0]:
            best[scale] = (g, name)
    return " · ".join(best[k][1] for k in sorted(best)) or "–"


def hm(minutes):
    """90 -> "1h 30m", 45 -> "45m"."""
    m = round(minutes)
    return f"{m // 60}h {m % 60:02d}m" if m >= 60 else f"{m}m"


def wall_s(s):
    """Seconds on the wall in a session: every try's climb time."""
    return sum(a.get("climb_ms") or 0 for a in s["attempts"]) / 1000


def _row(group):
    bs = [(s, b) for s in group for b in boulders_of(s)]
    sent = [(s, b) for s, b in bs if any(a["result"] != "Fell" for a in b)]
    flashed = [(s, b) for s, b in bs if b[0]["result"] == "Flash"]
    return {"sessions": len(group), "boulders": len(bs), "sent": len(sent), "flashes": len(flashed),
            "tries": sum(len(b) for _, b in bs),
            "metres": round(sum(a.get("height") or 0 for s in group for a in s["attempts"])),
            "falls": sum(a.get("falls") or 0 for s in group for a in s["attempts"]),
            "takes": sum(a.get("takes") or 0 for s in group for a in s["attempts"]),
            "rate": round(100 * len(sent) / len(bs)) if bs else 0,
            "hardest": _hardest((s["scale"], b[0]["g"], b[0]["grade"]) for s, b in sent),
            "flash_grade": _hardest((s["scale"], b[0]["g"], b[0]["grade"]) for s, b in flashed),
            "minutes": round(sum(s["active"] for s in group) / 60),
            "wall": round(sum(wall_s(s) for s in group) / 60, 1)}


def weeks(all_sessions):
    """[{"week": Monday's date, ...row}] oldest first: sessions, boulders tried and sent,
    flashes, tries, send rate %, hardest send, hardest flash, minutes climbing."""
    groups = {}
    for s in all_sessions:
        d = day(s)
        groups.setdefault(d - datetime.timedelta(days=d.weekday()), []).append(s)
    return [{"week": w, **_row(g)} for w, g in sorted(groups.items())]


def summary(all_sessions, today=None):
    """Totals, plus the last 30 days (from the newest session or today)."""
    if not all_sessions:
        return None
    end = today or day(all_sessions[-1])
    recent = [s for s in all_sessions if (end - day(s)).days < 30]
    return {"all": _row(all_sessions), "recent": _row(recent)}


HISTORY_SESSIONS = 10        # JustGoUp's HISTORY_SESSIONS: sessions used to calculate your level


def levels(all_sessions):
    """Your level after each session, as JustGoUp calculates it (BoulderModel.autoLevel):
    the hardest grade flashed at least twice in your last 10 sessions on that grade
    scale, else the hardest single flash. [(grade index, name) or None], one per session."""
    history, out = {}, []
    for s in all_sessions:
        flashed = [(b[0]["g"], b[0]["grade"]) for b in boulders_of(s) if b[0]["result"] == "Flash"]
        h = history.setdefault(s["scale"], [])
        h.append(flashed)
        del h[:-HISTORY_SESSIONS]
        counts, names = {}, {}
        for g, name in (f for sess in h for f in sess):
            counts[g] = counts.get(g, 0) + 1
            names[g] = name
        twice = [g for g, n in counts.items() if n >= 2]
        best = max(twice) if twice else max(counts) if counts else None
        out.append((best, names[best]) if best is not None else None)
    return out


def projects(all_sessions):
    """Every project (JustGoUp 1.0.7+), newest tried first: place, colour, grade, tries,
    days tried, first day, sent day (None while not sent) and tries until the send."""
    found = {}
    for s in all_sessions:
        for a in s["attempts"]:
            p = a.get("project")
            if not p:
                continue
            key = (s["place"], p["id"])
            e = found.setdefault(key, {"id": project_id(*key), "place": s["place"] or "no place", "colour": p["colour"], "tries": 0,
                                       "days": [], "sent": None, "to_send": None})
            e["grade"] = a["grade"]                   # the latest grade given
            e["tries"] += 1
            if day(s) not in e["days"]:
                e["days"].append(day(s))
            if a["result"] != "Fell" and e["sent"] is None:
                e["sent"], e["to_send"] = day(s), e["tries"]
    out = list(found.values())
    for e in out:
        e["first"], e["last"] = e["days"][0], e["days"][-1]
    return sorted(out, key=lambda e: e["last"], reverse=True)


def project_id(place, pid):
    """A project's id for the dashboards: stable, and without the place in it (Location may be off on the web)."""
    import hashlib
    return hashlib.sha1(f"{place}|{pid}".encode()).hexdigest()[:12]


def project_detail(all_sessions, pid, top=None):
    """One project's own page: its numbers, then each session it was tried in, with every try
    (result, climb time, heart rate from 10 s before to 60 s after it, the drop in the 60 s after)
    and that session's Body Battery, stress, skin and air temperature. None if there's no such project."""
    p = next((x for x in projects(all_sessions) if x["id"] == pid), None)
    if not p:
        return None
    iso = lambda d: d.isoformat() if d else None
    days = []
    for s in sorted(all_sessions, key=lambda x: x["start"]):
        tries = [a for a in s["attempts"] if a.get("project") and project_id(s["place"], a["project"]["id"]) == pid]
        if not tries:
            continue
        hr, out = s["hr"], []
        for a in tries:
            end = a["start"] + max(1, a["climb_ms"] // 1000)
            seg = hr[max(0, a["start"] - 10):end + 60]
            on = [v for v in hr[a["start"]:end] if v]
            out.append({"result": "Tried" if a["result"] == "Fell" else "Sent", "grade": a["grade"],   # a project has tries and a send, no flash
                        "climb_s": round(a["climb_ms"] / 1000), "landing_g": a.get("landing_g"),
                        "hrr": a["hrr"] if a["hrr"] >= 0 else None,
                        "hr": seg if any(seg) else [], "hr_from": max(0, a["start"] - 10) - a["start"],
                        "hr_avg": round(sum(on) / len(on)) if on else None, "hr_max": max(on) if on else None})
        t = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc)
        days.append({"session": s["id"], "date": day(s).isoformat(), "time": f"{t:%H:%M}", "tries": out,
                     "bb": [s.get("bb_start"), s.get("bb_end")], "stress": [s.get("stress_start"), s.get("stress_end")],
                     "skin": s.get("wrist"), "air": s.get("out_temp"), "humidity": s.get("humidity")})
    return dict(p, days=days, first=iso(p["first"]), last=iso(p["last"]), sent=iso(p["sent"]), max_hr=top)


RANGES = (("1 month", 30), ("3 months", 91), ("6 months", 182), ("1 year", 365), ("All", None))


def in_range(all_sessions, days, today=None):
    """The sessions of the last days days (None: all)."""
    if days is None:
        return list(all_sessions)
    today = today or datetime.date.today()
    return [s for s in all_sessions if (today - day(s)).days < days]


def scale_grades(scale):
    """The grade names of a dashboard scale (colours: none)."""
    if scale >= sessions.ROPE_OFFSET:
        return sessions.rope_grades(scale - sessions.ROPE_OFFSET) if scale - sessions.ROPE_OFFSET < 3 else []
    return sessions.FONT if scale == 0 else sessions.VSCALE if scale == 1 else []


def grade_name(scale, g):
    names = scale_grades(scale)
    return names[g] if 0 <= g < len(names) else f"#{g}"


def _sent(b):
    return any(a["result"] != "Fell" for a in b)


def top_send(s):
    """(grade index, name) of the session's hardest send, or None."""
    return max(((b[0]["g"], b[0]["grade"]) for b in boulders_of(s) if _sent(b)), default=None)


def _main_scale(group):
    scales = [s["scale"] for s in group]
    return max(set(scales), key=scales.count) if scales else 0


def trends(all_sessions, today=None, recent_days=28, base_days=84):
    """Like Apple Fitness's Trends: the last recent_days against the base_days before them.
    [{"name", "now", "before", "better": True / False / None (about the same)}];
    [] while either stretch has fewer than 2 sessions."""
    today = today or datetime.date.today()
    recent = [s for s in all_sessions if 0 <= (today - day(s)).days < recent_days]
    base = [s for s in all_sessions if recent_days <= (today - day(s)).days < recent_days + base_days]
    if len(recent) < 2 or len(base) < 2:
        return []
    out = []

    def add(name, now, before, fmt, higher_is_better=True, flat=0.05):
        """higher_is_better None: only the direction counts (more isn't better or worse)."""
        if now is None or before is None:
            return
        if before == now or (before and abs(now - before) / abs(before) < flat):
            better, change = None, "same"
        else:
            change = "up" if now > before else "down"
            better = None if higher_is_better is None else (now > before) == higher_is_better
        out.append({"name": name, "now": fmt(now), "before": fmt(before), "better": better, "change": change,
                    "value": now, "prev": before})

    def per(group, days):
        r = _row(group)
        return {"weekly": len(group) / (days / 7), "rate": 100 * r["sent"] / r["boulders"] if r["boulders"] else 0,
                "flash": 100 * r["flashes"] / r["boulders"] if r["boulders"] else 0,
                "tries": r["tries"] / r["sent"] if r["sent"] else None,
                "minutes": sum(s["active"] for s in group) / 60 / len(group),
                "wall": sum(wall_s(s) for s in group) / 60 / len(group),
                "metres": r["metres"] / len(group)}
    n, b = per(recent, recent_days), per(base, base_days)
    add("Sessions a week", n["weekly"], b["weekly"], lambda v: f"{v:.1f}")
    add("Send rate", n["rate"], b["rate"], lambda v: f"{v:.0f} %")
    add("Flash rate", n["flash"], b["flash"], lambda v: f"{v:.0f} %")
    add("Tries per send", n["tries"], b["tries"], lambda v: f"{v:.1f}", higher_is_better=False)
    scale = _main_scale(recent)
    tops = lambda group: [t[0] for s in group if s["scale"] == scale for t in [top_send(s)] if t]
    tn, tb = tops(recent), tops(base)
    if tn and tb:
        add("Typical hardest send", statistics.median_low(tn), statistics.median_low(tb),
            lambda v: grade_name(scale, int(v)), flat=0)
    lv = levels(all_sessions)
    idx = {s["id"]: i for i, s in enumerate(all_sessions)}
    last_base = lv[idx[base[-1]["id"]]] if base[-1]["id"] in idx else None
    if lv[idx[recent[-1]["id"]]] and last_base:
        add("Your level", lv[idx[recent[-1]["id"]]][0], last_base[0], lambda v: grade_name(scale, int(v)), flat=0)
    add("Session duration", n["minutes"], b["minutes"], hm, higher_is_better=None)
    add("Time on the wall a session", n["wall"], b["wall"], hm, higher_is_better=None)
    if recent[0].get("sport") == "climb":
        add("Metres a session", n["metres"], b["metres"], lambda v: f"{v:.0f} m")
    return out


def trend_windows(all_sessions, days, today=None):
    """(recent days, days before) for time range days: the range against the same length
    before it; All (None): the newer half of your history against the older half."""
    if days is not None:
        return days, days
    today = today or datetime.date.today()
    span = (today - day(all_sessions[0])).days + 1 if all_sessions else 2
    return (span + 1) // 2, span // 2


def records(all_sessions):
    """All-time bests: [(record, value, date)]."""
    rows = [(s, _row([s])) for s in all_sessions]
    out = []

    def best(label, value, text, only=lambda r: True):
        c = [(value(r), s) for s, r in rows if only(r)]
        if c:
            v, s = max(c, key=lambda x: x[0])                  # the first time it was reached
            out.append((label, text(v), day(s)))
    what = "routes" if all_sessions and all_sessions[0].get("sport") == "climb" else "boulders"
    best(f"Most {what} sent in a session", lambda r: r["sent"], str)
    best(f"Most {what} flashed in a session", lambda r: r["flashes"], str)
    best(f"Most {what} tried in a session", lambda r: r["boulders"], str)
    best("Most climbs in a session" if what == "routes" else "Most tries in a session", lambda r: r["tries"], str)
    best(f"Best send rate (10+ {what})", lambda r: r["rate"], lambda v: f"{v} %", lambda r: r["boulders"] >= 10)
    best("Longest session", lambda r: r["minutes"], hm)
    best("Most time on the wall in a session", lambda r: r["wall"], hm)
    if all_sessions and all_sessions[0].get("sport") == "climb":
        best("Most metres climbed in a session", lambda r: r["metres"], lambda v: f"{v} m")
    for label, pick in (("Hardest send", top_send),
                        ("Hardest flash", lambda s: max(((b[0]["g"], b[0]["grade"]) for b in boulders_of(s)
                                                         if b[0]["result"] == "Flash"), default=None))):
        c = [(pick(s), s) for s in all_sessions if pick(s)]
        if c:
            (g, name), s = max(c, key=lambda x: x[0][0])
            out.append((label, name, day(s)))
    weeks_climbed = sorted({day(s) - datetime.timedelta(days=day(s).weekday()) for s in all_sessions})
    run, best_run, best_end = 1, 1, weeks_climbed[0] if weeks_climbed else None
    for a, b in zip(weeks_climbed, weeks_climbed[1:]):
        run = run + 1 if (b - a).days == 7 else 1
        if run > best_run:
            best_run, best_end = run, b
    if weeks_climbed:
        out.append(("Most weeks in a row with a session", f"{best_run} weeks", best_end))
    return out


def milestones(all_sessions):
    """First send and first flash of each grade, newest first: [(date, text)]."""
    seen, out = set(), []
    for s in all_sessions:
        for b in boulders_of(s):
            for kind, ok in (("send", _sent(b)), ("flash", b[0]["result"] == "Flash")):
                key = (kind, s["scale"], b[0]["g"])
                if ok and key not in seen:
                    seen.add(key)
                    out.append((day(s), s["scale"], b[0]["g"], f"First {b[0]['grade']} {kind}"))
    # a grade's first send matters only if it was harder than every earlier one
    keep, top = [], {}
    for d, scale, g, text in out:
        k = (text.split()[-1], scale)
        if g > top.get(k, -1):
            top[k] = g
            keep.append((d, text))
    return list(reversed(keep))


def pyramid(group):
    """Boulders per grade, hardest first: [{"grade", "flashed", "sent", "not_sent"}];
    sent = sent after one or more falls (the dashboard calls them Flashed, Sent and Tried)."""
    rows = {}
    for s in group:
        for b in boulders_of(s):
            r = rows.setdefault((s["scale"], b[0]["g"]), {"grade": b[0]["grade"], "flashed": 0, "sent": 0,
                                                          "not_sent": 0})
            r["flashed" if b[0]["result"] == "Flash" else "sent" if _sent(b) else "not_sent"] += 1
    return [rows[k] for k in sorted(rows, reverse=True)]


def spreads(group):
    """Climb time of every try per grade, easiest first: [{"grade", "n", "low" (10th percentile),
    "q1", "median", "q3", "high" (90th), "min", "max"}] in seconds."""
    times = {}
    for s in group:
        for a in s["attempts"]:
            times.setdefault((s["scale"], a["g"]), (a["grade"], []))[1].append(a["climb_ms"] / 1000)
    out = []
    for k in sorted(times):
        name, v = times[k]
        v.sort()
        q1, med, q3 = statistics.quantiles(v, n=4, method="inclusive") if len(v) > 1 else (v[0],) * 3
        deciles = statistics.quantiles(v, n=10, method="inclusive") if len(v) > 1 else (v[0],) * 9
        out.append({"grade": name, "n": len(v), "low": deciles[0], "q1": q1, "median": med, "q3": q3,
                    "high": deciles[-1], "min": v[0], "max": v[-1]})
    return out


ZONES = (0.5, 0.6, 0.7, 0.8, 0.9)      # heart-rate zones 1-5 from 50 % of max, as Garmin's defaults


def max_hr(all_sessions):
    """The highest heart rate recorded in any session: the zones are based on it."""
    return max((s["max_hr"] or max(s["hr"], default=0) for s in all_sessions), default=0) or None


def hr_row(s, top):
    """One session's heart rate: average and max, on the wall and between climbs, the drop
    in the 60 s after a try, minutes per zone (1-5) for a max of top; None without data."""
    hr = s["hr"]
    if not any(hr) and not s["avg_hr"] and s["bb_start"] is None and s["bb_end"] is None:
        return None                     # nothing to show (or heart rate and Body Battery are switched off)
    wall = set()
    for a in s["attempts"]:
        wall.update(range(a["start"], a["start"] + max(1, a["climb_ms"] // 1000)))
    on = [v for t, v in enumerate(hr) if v and t in wall]
    off = [v for t, v in enumerate(hr) if v and t not in wall]
    zones = [0] * 5
    for v in hr:
        if v and top:
            z = sum(1 for f in ZONES if v >= f * top)
            if z:
                zones[z - 1] += 1
    drops = [a["hrr"] for a in s["attempts"] if a["hrr"] >= 0]
    mean = lambda v: round(sum(v) / len(v)) if v else None
    return {"avg": s["avg_hr"] or mean([v for v in hr if v]), "max": s["max_hr"] or max(hr, default=None),
            "wall": mean(on), "rest": mean(off), "recovery": mean(drops),
            "zones": [round(z / 60) for z in zones], "ae": s["ae"], "an": s["an"],
            "bb": (s["bb_start"], s["bb_end"])}


# ---- everything the dashboard shows ------------------------------------------------

def trend_text(all_sessions, days, today=None):
    today = today or datetime.date.today()
    label = dict((d, l) for l, d in RANGES)[days]
    if days is not None:
        span = label.removeprefix("1 ")                     # "1 month" -> "month"
        return f"The last {span} compared with the {span} before"
    (new, old) = halves(all_sessions, today)
    return (f"{new} compared with {old}: your whole history, split into two equal halves")


def halves(all_sessions, today=None):
    """All's two compared spans, as dates: ("Since 10 Nov", "09 Oct–09 Nov")."""
    today = today or datetime.date.today()
    recent, _ = trend_windows(all_sessions, None, today)
    cut = today - datetime.timedelta(days=recent - 1)
    first, last = day(all_sessions[0]), cut - datetime.timedelta(days=1)
    return f"Since {cut:%d %b}", f"{first:%d %b}–{last:%d %b}"


def overview(all_sessions, today=None):
    """The whole history for the time-range brush: sessions per week (Monday), oldest first."""
    today = today or datetime.date.today()
    if not all_sessions:
        return []
    monday = lambda d: d - datetime.timedelta(days=d.weekday())
    weeks, w = {}, monday(day(all_sessions[0]))
    while w <= today:
        weeks[w] = 0
        w += datetime.timedelta(days=7)
    for s in all_sessions:
        weeks[monday(day(s))] = weeks.get(monday(day(s)), 0) + 1
    return [{"week": w.isoformat(), "sessions": n} for w, n in sorted(weeks.items())]


SPORT_NAMES = {"boulder": "Bouldering", "climb": "Rope climbing"}


def activities(group):
    """The activity list, newest first: one row per session, whatever its sport: type, total
    routes (boulders or routes), max difficulty (the hardest send, like Garmin Connect), date, gym."""
    out = []
    for s in sorted(group, key=lambda s: s["start"], reverse=True):
        r = _row([s])
        t = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc)
        out.append({"id": s["id"], "sport": s.get("sport", "boulder"), "type": SPORT_NAMES.get(s.get("sport", "boulder")),
                    "date": day(s).isoformat(), "time": f"{t:%H:%M}", "place": s["place"] or "",
                    "routes": r["boulders"], "sent": r["sent"], "hardest": r["hardest"], "minutes": r["minutes"]})
    return out


def session_detail(s, top=None):
    """One session's summary for its own page (an activity picked in the list): its numbers, each
    route (boulder or route) with its tries, and the heart rate every 10 s with the climbs marked."""
    r, h = _row([s]), hr_row(s, top)
    t = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc)
    rope = s.get("sport") == "climb"
    word = {"Flash": "Flashed", "Sent": "Sent", "Fell": "Tried"}
    routes = []
    for b in boulders_of(s):
        res = "Flashed" if b[0]["result"] == "Flash" else "Sent" if _sent(b) else "Tried"
        row = {"grade": b[-1]["grade"], "result": res, "tries": len(b), "start": b[0]["start"],
               "climb_s": round(sum(a["climb_ms"] for a in b) / 1000),
               "goes": [{"result": word[a["result"]], "climb_s": round(a["climb_ms"] / 1000), "start": a["start"],
                         **({"height": a["height"], "falls": a["falls"], "takes": a["takes"], "style": a["style"]}
                            if rope else {"landing_g": a["landing_g"], "ended_by": a["ended_by"]})} for a in b]}
        if rope:
            row.update(height=max(a["height"] for a in b), falls=sum(a["falls"] for a in b),
                       takes=sum(a["takes"] for a in b), style=b[-1]["style"])
        routes.append(row)
    hr = s["hr"]
    return {"id": s["id"], "sport": s.get("sport", "boulder"), "type": SPORT_NAMES.get(s.get("sport", "boulder")),
            "date": day(s).isoformat(), "time": f"{t:%H:%M}", "place": s["place"] or "", "version": s.get("version"),
            "minutes": r["minutes"], "wall": r["wall"], "routes": r["boulders"], "sent": r["sent"],
            "flashes": r["flashes"], "tries": r["tries"], "rate": r["rate"], "hardest": r["hardest"],
            "flash_grade": r["flash_grade"], "metres": r["metres"], "falls": r["falls"], "takes": r["takes"],
            "kcal": s.get("kcal"), "hr": dict(h, bb=list(h["bb"])) if h else None,
            "hr10": [max(hr[i:i + 10]) for i in range(0, len(hr), 10)] if any(hr) else [],
            "climbs": [[a["start"], a["start"] + max(1, a["climb_ms"] // 1000)] for a in s["attempts"]],
            "list": routes}


def all_rings(group, before, days, days_before):
    """The three rings with no sport chosen, for any kind of activity: active days a week (of 7),
    calories a week, and Body Battery used a session (start minus end); each with the stretch before."""
    def per(g, d):
        weeks = max(d, 1) / 7
        kcal = [x["kcal"] for x in g if x.get("kcal")]
        bb = [x["bb_start"] - x["bb_end"] for x in g if x.get("bb_start") is not None and x.get("bb_end") is not None]
        return {"days": len({day(x) for x in g}) / weeks, "kcal": sum(kcal) / weeks if kcal else None,
                "bb": sum(bb) / len(bb) if bb else None, "n": len(g)}
    return {"now": per(group, days), "before": per(before, days_before) if len(before) >= 2 else None}


def sports_with_data(state=None):
    """The sports that have imported sessions, in SPORTS order."""
    return [k for k in SPORTS if load(state, k)]


def dashboard_data(i, state=None, today=None, start=None, end=None, sport="boulder"):
    """Everything the dashboard shows for time range i (RANGES), ready for JSON; or, with start and
    end (ISO dates, from the brush), for those days, compared with as many days just before them.
    sport: "boulder" (JustGoUp), "climb" (JustGoHigher) or "all" (every activity: the list, the rings
    for any activity, time on the wall and heart rate)."""
    all_s = load(state, sport)
    label, days = RANGES[i]
    out = {"ranges": [l for l, _ in RANGES], "range": i, "has": bool(all_s), "sport": sport}
    if not all_s:
        return out
    today = today or datetime.date.today()
    iso = lambda d: d.isoformat() if d else None
    lv = dict(zip((s["id"] for s in all_s), levels(all_s)))
    if start and end:
        a, b = sorted((datetime.date.fromisoformat(start), datetime.date.fromisoformat(end)))
        span = (b - a).days + 1
        group = [s for s in all_s if a <= day(s) <= b]
        tr = trends(all_s, b, span, span)
        label, ttext = f"{a:%d %b %Y} – {b:%d %b %Y}", f"{a:%d %b}–{b:%d %b} compared with the {span} days before"
        out.update(range=None, start=iso(a), end=iso(b))
    else:
        group = in_range(all_s, days, today)
        recent, base = trend_windows(all_s, days, today)
        tr, ttext = trends(all_s, today, recent, base), trend_text(all_s, days, today)
    top = max_hr(all_s)
    out["activities"] = activities(group)
    if sport == "all":
        if start and end:
            n_days, recent, base, cut = span, span, span, a
        else:
            n_days = days if days is not None else (today - day(all_s[0])).days + 1
            recent, base = trend_windows(all_s, days, today)
            cut = today - datetime.timedelta(days=recent - 1)
        end_day = b if start and end else today
        now_g = [x for x in all_s if cut <= day(x) <= end_day]
        base_g = [x for x in all_s if cut - datetime.timedelta(days=base) <= day(x) < cut]
        out.update({"label": label, "since": iso(day(all_s[0])), "today": iso(today), "trend_text": ttext,
                    "halves": halves(all_s, today), "overview": overview(all_s, today), "max_hr": top,
                    "rings": dict(all_rings(now_g, base_g, recent, base), value=all_rings(group, [], n_days, 1)["now"]),
                    "by_sport": [dict(_row([x for x in group if x.get("sport") == k]), sport=k, name=SPORT_NAMES[k])
                                 for k in SPORTS if any(x.get("sport") == k for x in group)],
                    "summary": _row(group) if group else None, "sessions": []})
        for x in group:
            r, h = _row([x]), hr_row(x, top)
            out["sessions"].append({"id": x["id"], "sport": x.get("sport", "boulder"), "date": iso(day(x)),
                                    "place": x["place"] or "", "boulders": r["boulders"], "sent": r["sent"],
                                    "minutes": r["minutes"], "wall": r["wall"], "tries": r["tries"],
                                    "hr": dict(h, bb=list(h["bb"])) if h else None})
        return out
    scale = _main_scale(all_s)
    out.update({
        "label": label, "since": iso(day(all_s[0])), "today": iso(today),
        "overview": overview(all_s, today),
        "summary": _row(group) if group else None,
        "trends": tr, "trend_text": ttext,
        "halves": halves(all_s, today),
        "grades": len(scale_grades(scale)) or 24,
        "max_hr": top, "pyramid": pyramid(group), "spreads": spreads(group),
        "records": [{"name": n, "value": v, "date": iso(d)} for n, v, d in records(all_s)],
        "milestones": [{"date": iso(d), "text": t} for d, t in milestones(all_s)],
        "projects": [dict(p, days=[iso(d) for d in p["days"]], first=iso(p["first"]), last=iso(p["last"]),
                          sent=iso(p["sent"])) for p in projects(all_s)],
        "sessions": [],
    })
    for s in group:
        r, h, l = _row([s]), hr_row(s, top), lv[s["id"]]
        out["sessions"].append({
            "id": s["id"], "date": iso(day(s)), "place": s["place"] or "", "boulders": r["boulders"],
            "tries": r["tries"], "sent": r["sent"], "flashed": r["flashes"], "sent_late": r["sent"] - r["flashes"],
            "fell": r["tries"] - r["sent"], "tried": r["boulders"] - r["sent"], "rate": r["rate"], "hardest": r["hardest"],
            "flash_grade": r["flash_grade"], "minutes": r["minutes"], "wall": r["wall"],
            "metres": r["metres"], "falls": r["falls"], "takes": r["takes"],
            "level": l[1] if l else None, "level_g": l[0] if l else None,
            "hr": dict(h, bb=list(h["bb"])) if h else None})
    return out
