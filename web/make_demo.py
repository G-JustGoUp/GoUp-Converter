#!/usr/bin/env python3
"""Makes web/public/api/demo.json (served by GET /api/demo, 24 hours from the first open): made-up sessions for the demo of the web dashboards
(justdostuff.eu/d/app.html?demo), to show or design them without signing in. Nothing in it is real.

  python3 web/make_demo.py            (from the repository, with the app's requirements installed)
"""
import datetime
import json
import random
import sys
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from goupconverter import progress, sync2stuff  # noqa: E402
from goupconverter import sessions as mi  # noqa: E402

PLACE = "Stuff Climbing Gym"          # made up


def session(day, n, lo, hi, rnd, projects):
    start = int(datetime.datetime.combine(day, datetime.time(17, 30), datetime.timezone.utc).timestamp())
    att, t = [], 120
    for p in range(n):
        g, k = rnd.randint(lo, hi), rnd.choice([1, 1, 1, 2, 2, 3, 4])
        for j in range(k):
            sent = j == k - 1 and rnd.random() < .75
            res = ("Flash" if k == 1 else "Sent") if sent else "Fell"
            att.append({"problem": p, "g": g, "grade": mi.FONT[g], "result": res, "climb_ms": rnd.randint(12, 70) * 1000,
                        "start": t, "hrr": rnd.randint(12, 30), "landing_g": round(rnd.uniform(1.5, 3.5), 1),
                        "ended_by": "Landing", "project": None})
            t += rnd.randint(150, 300)
    for pid, colour, g, sends in projects:                   # the day's tries on each project
        for j in range(rnd.randint(2, 3)):
            last = sends and j == 1
            att.append({"problem": 90 + pid, "g": g, "grade": mi.FONT[g], "result": "Sent" if last else "Fell",
                        "climb_ms": rnd.randint(15, 65) * 1000, "start": t, "hrr": rnd.randint(14, 28),
                        "landing_g": round(rnd.uniform(1.8, 3.2), 1), "ended_by": "Landing",
                        "project": {"id": pid, "colour": colour}})
            t += rnd.randint(200, 320)
            if last:
                break
    hr = [rnd.randint(92, 108) for _ in range(t)]
    for a in att:
        on = a["climb_ms"] // 1000
        for s in range(a["start"], min(t, a["start"] + on + 45)):
            hr[s] = rnd.randint(140 + a["g"], 158 + a["g"]) if s < a["start"] + on else rnd.randint(108, 122)
    return {"id": format(start, "x"), "start": start, "tz": 3600, "scale": 0, "active": t, "elapsed": t, "max_g": 4.0,
            "attempts": att, "place": PLACE, "version": "1.0.8", "events": [], "hr": hr, "avg_hr": None, "max_hr": None,
            "ae": round(rnd.uniform(2, 3.5), 1), "an": round(rnd.uniform(.5, 2), 1), "kcal": rnd.randint(350, 650),
            "bb_start": rnd.randint(55, 85), "bb_end": rnd.randint(25, 50), "stress_start": rnd.randint(18, 35),
            "stress_end": rnd.randint(30, 50), "wrist": round(rnd.uniform(29.5, 32.5), 1),
            "out_temp": round(rnd.uniform(1, 9), 1), "humidity": rnd.randint(55, 85), "sport": "boulder"}


def rope_session(day, n, lo, hi, rnd):
    """A JustGoHigher session: routes on lead, top-rope or auto-belay, French grades."""
    start = int(datetime.datetime.combine(day, datetime.time(18, 0), datetime.timezone.utc).timestamp())
    att, t = [], 180
    for r in range(n):
        g, style = rnd.randint(lo, hi), rnd.choice(["Lead", "Lead", "Top-rope", "Auto-belay"])
        goes = rnd.choice([1, 1, 1, 2])
        for j in range(goes):
            falls = 0 if rnd.random() < .6 else rnd.randint(1, 2)
            takes = 0 if rnd.random() < .7 else 1
            top = rnd.random() < .8
            res = ("Flash" if j == 0 else "Sent") if top and not falls and not takes else ("Sent" if top else "Fell")
            res = "Flash" if res == "Sent" and j == 0 and not falls and not takes else res
            height = round(rnd.uniform(12, 18) if top else rnd.uniform(5, 12), 1)
            climb = rnd.randint(150, 420)
            att.append({"start": t, "climb_ms": climb * 1000, "end": t + climb, "g": g, "grade": mi.FRENCH[g],
                        "result": res, "ended_by": "Lower-off", "landing_g": 0.0, "hrr": rnd.randint(15, 35),
                        "problem": r, "motion": [], "motion_raw": "", "pressure": [], "project": None,
                        "height": height, "falls": falls, "takes": takes, "rests": takes, "style": style,
                        "top_s": climb - 30})
            t += climb + rnd.randint(300, 600)
    hr = [rnd.randint(88, 104) for _ in range(t)]
    for a in att:
        on = a["climb_ms"] // 1000
        for s in range(a["start"], min(t, a["start"] + on + 60)):
            hr[s] = rnd.randint(128 + a["g"], 150 + a["g"]) if s < a["start"] + on else rnd.randint(104, 118)
    return {"id": format(start, "x"), "start": start, "tz": 3600, "scale": mi.ROPE_OFFSET, "rope_scale": 0,
            "active": t, "elapsed": t, "max_g": None, "metres": round(sum(a["height"] for a in att), 1),
            "attempts": att, "place": PLACE, "version": "0.1.0", "events": [], "hr": hr, "avg_hr": None, "max_hr": None,
            "ae": round(rnd.uniform(2, 3.5), 1), "an": round(rnd.uniform(.3, 1.5), 1), "kcal": rnd.randint(400, 750),
            "bb_start": rnd.randint(55, 85), "bb_end": rnd.randint(20, 45), "stress_start": rnd.randint(18, 35),
            "stress_end": rnd.randint(30, 50), "wrist": round(rnd.uniform(29.5, 32.5), 1),
            "out_temp": round(rnd.uniform(1, 9), 1), "humidity": rnd.randint(55, 85), "sport": "climb"}


def rope_until(today):
    rnd, out = random.Random(11), []
    for k in range(18):                                     # about once a week, French 5c-7a
        day = today - datetime.timedelta(days=7 * (17 - k) + 2 + rnd.randint(0, 1))
        out.append(rope_session(day, rnd.randint(5, 8), 8 + k // 6, 12 + k // 5, rnd))
    return out


def sessions_until(today):
    rnd, out = random.Random(7), []
    for k in range(40):                                     # about two sessions a week, slowly harder
        day = today - datetime.timedelta(days=4 * (39 - k) + rnd.randint(0, 2))
        projects = []
        if 8 <= k <= 16 and k % 2 == 0:
            projects.append((1, "Red", 10, k == 16))         # 6C+, sent after five sessions
        if k >= 30 and k % 3 == 0:
            projects.append((2, "Blue", 12, False))         # 7A+, still open
        out.append(session(day, rnd.randint(7, 12), 3 + k // 12, 8 + k // 8, rnd, projects))
    return out


def main(today=None):
    today = today or datetime.date.today()
    by = {"boulder": sessions_until(today), "climb": rope_until(today)}
    by["all"] = sorted(by["boulder"] + by["climb"], key=lambda x: x["start"])
    share = dict.fromkeys(("heart_rate", "body_battery", "stress", "location", "atmospheric", "skin_temp"), True)
    with mock.patch.object(progress, "load", lambda state=None, sport="boulder": by.get(sport, [])):
        snap = sync2stuff.dashboard_snapshot(None, share)
    snap["demo"] = True
    out = ROOT / "web" / "public" / "api" / "demo.json"
    out.write_text(json.dumps(snap, separators=(",", ":")))
    print(f"{out.relative_to(ROOT)}: {len(by['boulder'])} bouldering and {len(by['climb'])} rope-climbing sessions, {len(snap['projects'])} projects, {out.stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()
