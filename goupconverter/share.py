"""Share anonymised session data, to improve JustGoUp's landing detection.

Only when the user clicks "Help us with Stuff" and confirms, or turns on Settings › Share anonymised sessions automatically. What is sent, and why, is listed in
FIELDS (shown to the user before anything is sent). Never sent: dates and times,
time zone, gym or place, positions, the watch's serial number or any ID, heart
rate and every other health value, max G, grades, colour names.
"""
import json
import re
import urllib.request

ENDPOINT = "https://goup-collect.justgoup.workers.dev/share"
FORMAT = "goup-share-1"
# the activity type comes from each session ("boulder" JustGoUp, "climb" JustGoHigher): each sport's
# shares go to their own table on the receiver
MAX_BYTES = 60000          # the receiver accepts up to 64 KB per share
MAX_SESSIONS = 30

FIELDS = [
    ("Share format", "Checks the data comes from GoUp Converter, so junk is ignored."),
    ("Activity type (bouldering or rope climbing)", "Keeps each sport's data in its own table, so they never mix."),
    ("App version (JustGoUp, JustGoHigher)", "Shows whether a new version stops more reliably than the last."),
    ("Watch family (e.g. fēnix 7)", "Lets each watch generation get stop settings that fit its sensor."),
    ("Recorded minutes (rounded)", "Compares sessions fairly, e.g. wrong stops per hour of climbing."),
    ("Attempt start (seconds since START)", "Matches each stop to its climb, without dates or times."),
    ("Climb time", "Finds climbs where the watch missed your landing and kept running."),
    ("Ended by (landing / button)", "Shows how often the watch stopped by itself or you had to press."),
    ("Landing impact", "Tunes how hard a landing must be before the watch stops."),
    ("Result (flash / sent / fell)", "Teaches the watch how falls and top-outs feel different."),
    ("Boulder number in the session", "Tells new tries on a boulder from new boulders."),
    ("Motion per second (peak g, arm posture)", "Shows what your arm did around each stop: the key to fewer wrong stops."),
    ("Events: auto-stops, false stops, caught impacts", "Shows when the watch stopped too early or too late, to fix both."),
    ("Events: Sent/Fell choices, grade changed, pause", "Shows if the suggested Sent/Fell was right, to suggest better."),
    ("Rope climbing: height reached, falls, takes, rests, style", "Tunes how JustGoHigher tells falls and takes from rests, and when a climb starts and ends."),
]
NEVER = ("What we DO NOT collect: dates, times and time zone; gym, place and position; serial number or any ID; "
         "heart rate, calories, Training Effect and other health data; max G; grades and colour names.")


def family(model):
    """'fēnix 7 Pro Sapphire Solar' -> 'fēnix 7': the generation only."""
    m = (model or "").lower().replace("ē", "e")
    for pat, name in ((r"fenix\s*6", "fēnix 6"), (r"fenix\s*7", "fēnix 7"), (r"fenix\s*8", "fēnix 8"),
                      (r"enduro", "Enduro 2"), (r"quatix", "quatix"), (r"tactix", "tactix"),
                      (r"(forerunner|fr)\s*645", "Forerunner 645")):
        if re.search(pat, m):
            return name
    return "other"


def anonymise(s):
    """One parsed session -> only the fields in FIELDS."""
    if s.get("sport") == "climb":                    # rope: no landing; height, falls, takes, rests, style
        attempts = [[a["start"], round(a["climb_ms"] / 1000, 1), "lower-off" if a["ended_by"] == "Lower-off" else "button",
                     a["height"], a["result"].lower(), a["problem"], a.get("motion_raw", ""), a["falls"], a["takes"],
                     a["rests"], a["style"]] for a in s["attempts"]]
    else:
        attempts = [[a["start"], round(a["climb_ms"] / 1000, 1), "landing" if a["ended_by"] == "Landing" else "button",
                     a["landing_g"], a["result"].lower(), a["problem"], a.get("motion_raw", "")] for a in s["attempts"]]
    events = [[sec, code, "" if code in ("G", "H") else value] for sec, code, value in s["events"]]   # no grades
    return {"minutes": round(s["active"] / 60), "attempts": attempts, "events": events}


def build(records, app_version):
    """records: [{"session": parsed session, "family": "fēnix 7"}] -> list of shares (each under 64 KB)."""
    by_family = {}
    for r in records:
        key = (r["session"].get("sport", "boulder"), r["family"], r["session"].get("version") or app_version)
        by_family.setdefault(key, []).append(anonymise(r["session"]))
    shares = []
    for (sport, fam, ver), sess in by_family.items():
        chunk = []
        for one in sess:
            trial = chunk + [one]
            if chunk and (len(trial) > MAX_SESSIONS or
                          len(json.dumps({"format": FORMAT, "sport": sport, "app": ver, "watch": fam, "sessions": trial})) > MAX_BYTES):
                shares.append({"format": FORMAT, "sport": sport, "app": ver, "watch": fam, "sessions": chunk})
                chunk = [one]
            else:
                chunk = trial
        if chunk:
            shares.append({"format": FORMAT, "sport": sport, "app": ver, "watch": fam, "sessions": chunk})
    return shares


def send(share):
    data = json.dumps(share, ensure_ascii=False, separators=(",", ":")).encode()
    req = urllib.request.Request(ENDPOINT, data=data, method="POST",
                                 headers={"Content-Type": "application/json", "User-Agent": "GoUp-Converter"})
    with urllib.request.urlopen(req, timeout=30) as r:
        return r.status
