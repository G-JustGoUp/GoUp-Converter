"""The session record Sync2Stuff uploads to JustDoStuff.eu (from 0.3.6).

Always included (core): date, times, every try (grade, result, climb time, landing, motion), the watch model.
Each other kind of data is a top-level key, uploaded only while its Sync2Stuff toggle is on; the server
drops it too if its toggle is off (web/public/api/lib.php JDS_CATEGORIES). Never uploaded: the watch's
serial number.

From 0.3.7 the record also carries "source": the session as the app keeps it (the watch's session line,
with every field whose toggle is off blanked by strip_line), so a recovery code can bring it back to a new
computer exactly (sync2stuff.restore). The server blanks the same fields (lib.php jds_strip_line)."""
import datetime

TOGGLES = {                      # record key -> name on the Sync2Stuff screen (all off until turned on)
    "heart_rate": "Heart rate",
    "body_battery": "Body Battery",
    "stress": "Stress",
    "location": "Location",
    "atmospheric": "Atmospheric Info",
    "skin_temp": "Skin temperature",
}


# Session line fields (sessions.HEAD, the attempt fields) that belong to a toggle
LINE_HEAD = {"heart_rate": (3, 4, 5, 6, 7), "body_battery": (8, 9), "stress": (10, 11), "atmospheric": (12, 13),
             "skin_temp": (14,), "location": (16,)}
TRY_HRR, TRY_PRESSURE = 7, 10
ROPE_TRY_PRESSURE = 15          # JustGoHigher ("R1" lines): air pressure is the climb's 16th field


def strip_line(line, share=None):
    """The session line with every field whose toggle is off blanked (heart-rate series and recovery after
    each try: heart_rate; air pressure per try: atmospheric; see LINE_HEAD). Same as lib.php jds_strip_line."""
    on = lambda k: bool((share or {}).get(k))
    parts = line.split("|")
    press = ROPE_TRY_PRESSURE if line.startswith("R1|") else TRY_PRESSURE
    if len(parts) > 2:
        head = parts[2].split(",")
        for k, ix in LINE_HEAD.items():
            if not on(k):
                for i in ix:
                    if i < len(head):
                        head[i] = ""
        parts[2] = ",".join(head)
    if len(parts) > 3 and parts[3]:
        tries = [a.split(",") for a in parts[3].split(";")]
        for f in tries:
            if not on("heart_rate") and len(f) > TRY_HRR:
                f[TRY_HRR] = "0"
            if not on("atmospheric") and len(f) > press:
                f[press] = ""
        parts[3] = ";".join(",".join(f) for f in tries)
    if len(parts) > 4 and not on("heart_rate"):
        parts[4] = ""
    return "|".join(parts)


def build(s, identity=None, share=None, family=None, circuits=None):
    """s: a parsed session (sessions.parse_line). identity: (manufacturer, product, serial) or None;
    family: the watch family the app noted at import ("fenix", ...). share: {toggle key: bool}; missing = off."""
    on = lambda k: bool((share or {}).get(k))
    day = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc).date()
    rec = {
        "format": 1, "id": s["id"], "date": day.isoformat(), "start": s["start"], "tz": s["tz"],
        "active": s["active"], "elapsed": s["elapsed"], "max_g": s["max_g"], "app_version": s["version"],
        "tries": [{k: a[k] for k in ("start", "climb_ms", "end", "grade", "result", "ended_by", "landing_g",
                                     "problem", "motion_raw", "project")} for a in s["attempts"]],
        "events": s["events"], "sport": s.get("sport", "boulder"),
        "source": {"line": strip_line(s["line"], share), "family": family, "circuits": circuits},
    }
    if s.get("sport") == "climb":                      # JustGoHigher: each climb's rope data
        for t, a in zip(rec["tries"], s["attempts"]):
            t.update({k: a[k] for k in ("height", "falls", "takes", "rests", "style", "top_s")})
        rec["metres"] = s["metres"]
    if identity:
        rec["watch"] = {"manufacturer": identity[0], "product": identity[1]}   # identity[2], the serial, stays here
    if family and "watch" not in rec:
        rec["watch"] = {"family": family}
    if on("heart_rate"):
        rec["heart_rate"] = {"avg": s["avg_hr"], "max": s["max_hr"], "kcal": s["kcal"], "aerobic": s["ae"],
                             "anaerobic": s["an"], "series": s["hr"], "recovery": [a["hrr"] for a in s["attempts"]]}
    if on("body_battery"):
        rec["body_battery"] = {"start": s["bb_start"], "end": s["bb_end"]}
    if on("stress"):
        rec["stress"] = {"start": s["stress_start"], "end": s["stress_end"]}
    if on("location"):
        rec["location"] = {"place": s["place"]}
    if on("atmospheric"):
        rec["atmospheric"] = {"out_temp": s["out_temp"], "humidity": s["humidity"],
                              "pressure": [a["pressure"] for a in s["attempts"]]}
    if on("skin_temp"):
        rec["skin_temp"] = {"wrist": s["wrist"]}
    return rec
