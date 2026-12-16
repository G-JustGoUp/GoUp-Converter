"""Test data for trying JustDashboards by hand: varied bouldering sessions, all marked TEST.

    python3 server/test_data.py ~/JustDashboards-test            # write the sessions
    GOUP_DATA_DIR=~/JustDashboards-test python3 run.py             # the app on them (your real data untouched)
    python3 server/test_data.py ~/JustDashboards-test --web        # also a test Sync2Stuff user on justdostuff.eu,
                                                                   # then opens its web page
    python3 server/test_data.py ~/JustDashboards-test --delete-web # delete that user and its uploads

The test user's sync ID starts with 7e57 ("test"); its keys are in <folder>/sync-test.json.
"""
import datetime
import json
import random
import secrets
import sys
import urllib.request
import webbrowser
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from goupconverter import sessions, syncrecord  # noqa: E402

A = sessions.HR_ALPHA
SITE = "https://justdostuff.eu"
GYMS = ["TEST Boulderhaus Nord", "TEST Kletterhalle Süd", "TEST Outdoor Block"]


def two(v):
    return A[v // 64] + A[v % 64]


def hr_series(rng, secs, tries):
    """Absolute runs: resting ~95, up to 150-175 on the wall."""
    out, t, wall = "", 0, {s: s + c for s, c, *_ in tries}
    while t < secs:
        on = any(s <= t < e for s, e in wall.items())
        v = rng.randint(140, 175) if on else rng.randint(85, 110)
        run = min(10, secs - t)
        out += "/" + two(v) + two(run)
        t += run
    return out


def session(rng, start, n, level, gym, hr=True, scale=0, project=None):
    grades = sessions.FONT if scale == 0 else sessions.VSCALE
    t, tries, events = 60, [], []
    for i in range(n):
        g = max(0, min(len(grades) - 1, level + rng.choice([-3, -2, -1, -1, 0, 0, 0, 1])))
        climb = rng.randint(15, 90) if rng.random() > .05 else rng.randint(95, 130)    # a few over 1:30
        res = rng.choices("FSX", [3, 2, 4] if g < level else [1, 2, 6])[0]
        by = "L" if rng.random() < .8 else "B"
        land = rng.randint(15, 70)
        motion = "".join(rng.choice(A[:16]) + "~" + A[rng.randint(0, 9)] for _ in range(3))
        proj = f"{project}.{project % 6}" if project and i == 0 else ""
        tries.append((t, climb, g, res, by, land, motion, proj))
        events.append(f"{t},C,")
        if by == "L":
            events.append(f"{t + climb // 1},A,{land}")
        t += climb + rng.randint(180, 720)      # rests: sessions of about 1-4 hours
    secs = t + 60
    kcal = secs // 10
    avg, mx = (rng.randint(105, 125), rng.randint(160, 185)) if hr else ("", "")
    head = [0 if start.month in (11, 12, 1, 2) else 3600, secs, sum(c for _, c, *_ in tries) * 10, kcal,
            avg, mx, rng.randint(20, 40) if hr else "", rng.randint(5, 25) if hr else "",
            rng.randint(50, 95), rng.randint(20, 50), rng.randint(15, 40), rng.randint(20, 60),
            rng.randint(-20, 250), rng.randint(30, 90), rng.randint(300, 345), scale, gym, "1.0.8", secs + 30,
            rng.randint(30, 110)]
    att = ";".join(f"{s},{c * 10},{s + c + 2},{g},{r},{b},{l},{rng.randint(5, 30) if hr else 0},{i},{m},,{p}"
                   for i, (s, c, g, r, b, l, m, p) in enumerate(tries))
    sid = format(int(start.timestamp()), "x")
    return f"V1|{sid}|{','.join(map(str, head))}|{att}|{hr_series(rng, secs, tries) if hr else ''}|{';'.join(events)}"


def make(folder):
    rng = random.Random(7)
    folder = Path(folder).expanduser()
    keep = folder / "sessions"
    keep.mkdir(parents=True, exist_ok=True)
    day = datetime.datetime.now().replace(hour=18, minute=0, second=0, microsecond=0) - datetime.timedelta(days=150)
    ids, level = [], 6                                     # 6B+ rising to about 7A
    while day < datetime.datetime.now() - datetime.timedelta(days=1):
        level += rng.random() < .15
        gym = rng.choices(GYMS, [5, 3, 1])[0]
        line = session(rng, day, rng.randint(10, 26), min(level, 11), gym,
                       hr=rng.random() > .15,                  # some sessions without heart rate
                       project=rng.choice([None, None, 1, 2]))
        sid = line.split("|")[1]
        (keep / f"{sid}.json").write_text(json.dumps({"line": line, "family": "fenix", "circuits": None}))
        ids.append(sid)
        day += datetime.timedelta(days=rng.choice([2, 3, 3, 4, 7, 10]), hours=rng.randint(-2, 2))
    (folder / "imported.json").write_text(json.dumps(sorted(ids)))
    print(f"{len(ids)} TEST bouldering sessions in {folder}")
    return folder


def call(method, path, body=None, sync=None):
    req = urllib.request.Request(SITE + path, method=method, data=None if body is None else json.dumps(body).encode(),
                                 headers={"Content-Type": "application/json", "User-Agent": "JustDashboards-test",
                                          **({"X-Sync-Id": sync["sync_id"], "X-Write-Key": sync["write_key"]}
                                             if sync else {})})
    with urllib.request.urlopen(req, timeout=20) as r:
        return json.loads(r.read() or b"{}")


def web(folder, delete=False):
    f = folder / "sync-test.json"
    if delete:
        if f.exists():
            print(call("DELETE", "/api/account", sync=json.loads(f.read_text())))
            f.unlink()
        return
    if f.exists():
        sync = json.loads(f.read_text())
    else:
        sync = {"sync_id": "7e57" + secrets.token_hex(14), "write_key": secrets.token_hex(32),
                "share": {k: k not in ("stress", "skin_temp") for k in syncrecord.TOGGLES}}
        call("POST", "/api/register", {**sync, "consent": "2026-12-16"})
        f.write_text(json.dumps(sync))
    n = 0
    for p in sorted((folder / "sessions").glob("*.json")):
        s = sessions.parse_line(json.loads(p.read_text())["line"])
        call("PUT", f"/api/sessions/boulder/{s['id']}",
             syncrecord.build(s, ("garmin", "fenix 7 TEST", 1234567890), sync["share"]), sync)
        n += 1
    print(f"uploaded {n} sessions as test user {sync['sync_id']}")
    url = call("POST", "/api/login-code", sync=sync)["url"]
    print("opening", url)
    webbrowser.open(url)


if __name__ == "__main__":
    folder = make(sys.argv[1]) if "--delete-web" not in sys.argv else Path(sys.argv[1]).expanduser()
    if "--web" in sys.argv or "--delete-web" in sys.argv:
        web(folder, delete="--delete-web" in sys.argv)
