"""The session record Sync2Stuff uploads to justdostuff.eu (from 0.3.6).

Always included (core): date, times, every try (grade, result, climb time, landing, motion), the watch model.
Each other kind of data is a top-level key, uploaded only while its Sync2Stuff toggle is on; the server
drops it too if its toggle is off (web/public/api/lib.php JDS_CATEGORIES). Never uploaded: the watch's
serial number."""
import datetime

TOGGLES = {                      # record key -> name on the Sync2Stuff screen (all off until turned on)
    "heart_rate": "Heart rate",
    "body_battery": "Body Battery",
    "stress": "Stress",
    "location": "Location",
    "atmospheric": "Atmospheric Info",
    "skin_temp": "Skin temperature",
}


def build(s, identity=None, share=None, family=None):
    """s: a parsed session (sessions.parse_line). identity: (manufacturer, product, serial) or None;
    family: the watch family the app noted at import ("fenix", ...). share: {toggle key: bool}; missing = off."""
    on = lambda k: bool((share or {}).get(k))
    day = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc).date()
    rec = {
        "format": 1, "id": s["id"], "date": day.isoformat(), "start": s["start"], "tz": s["tz"],
        "active": s["active"], "elapsed": s["elapsed"], "max_g": s["max_g"], "app_version": s["version"],
        "tries": [{k: a[k] for k in ("start", "climb_ms", "end", "grade", "result", "ended_by", "landing_g",
                                     "problem", "motion_raw", "project")} for a in s["attempts"]],
        "events": s["events"],
    }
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
