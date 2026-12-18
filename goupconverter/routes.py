"""One climb route per boulder: rebuilds Garmin's climb records from JustGoUp's laps.

Garmin Connect builds Total Routes, Max Difficulty and Climb Time from "climb
split" records (FIT message 312, plus a 313 summary), which only Garmin's own
climbing activity writes. This rebuilds them from JustGoUp's laps: one climb
split per boulder (its attempts, grade, Completed / Attempted), rest splits in
between, one lap per attempt; everything else is copied byte for byte.
"""
import struct

import fitparse

from .fit import (CLIMB, REST, crc16, definition_bytes, dev_offsets, difficulty, encode, field_offsets, fit_ts,
                  local_hm, put_str, rope_difficulty, scan, set_field, SPLIT_DEF, SUMM_DEF)

RESULTS = {"Flash": "Flash", "Sent": "Sent", "Fell": "Fell",             # JustGoUp's lap results
           "Flashed": "Flash", "Tried": "Fell"}                          # JustGoHigher's


def convert(data, place=None, join=(), same=(), sets=(), boulders=None, rope_scale=None):
    """A JustGoUp session file -> (the same session with one climb route per
    boulder, [route rows]). join / same / sets: corrections, see tools/garmin_routes.py.
    boulders: JustGoUp's boulder number of each attempt; without it, boulders are
    guessed (a new one after a send, on a Flash or on a new grade).
    rope_scale: a JustGoHigher session (its grade scale, 0 French, 1 UIAA, 2 YDS, 3 colours): one route
    per climb, graded on that scale, and the file stays indoor (rope) climbing."""
    rope = rope_scale is not None
    if rope:
        boulders = None
    class Args:
        pass
    args = Args()
    args.place, args.join, args.same, args.set = place, list(join), list(same), list(sets)
    b = bytearray(data)
    ff = fitparse.FitFile(bytes(data))

    laps = [m.get_values() for m in ff.get_messages("lap")]
    hr = [(fit_ts(m.get_value("timestamp")), m.get_value("heart_rate"))
          for m in ff.get_messages("record") if m.get_value("heart_rate")]
    session = next(ff.get_messages("session")).get_values()
    t_start = fit_ts(session["start_time"])
    t_end = t_start + int(round(session["total_elapsed_time"]))

    # attempts = laps with a result; group consecutive attempts into boulders
    attempts = []
    for i, lap in enumerate(laps):
        res = RESULTS.get(lap.get("result"))
        if res:
            s = fit_ts(lap["start_time"])
            # since 1.0.2 the lap runs until START saves the result: climb_time is the climb
            ct = lap.get("climb_time")
            ms = int(round((ct if ct else lap["total_timer_time"]) * 1000))
            attempts.append({"lap": i, "grade": lap.get("grade") or "", "sent": res != "Fell", "flash": res == "Flash",
                             "start": s, "end": s + ms // 1000, "ms": ms,
                             "kcal": lap.get("total_calories") or 0})
    # --join: an attempt stopped by mistake continues into the next one
    merged = {}   # lap index of the kept attempt -> lap index of the attempt joined into it
    for spec in args.join:
        hm, _, res = spec.partition("=")
        i = next((k for k, a in enumerate(attempts) if local_hm(a["start"]) == hm), None)
        if i is None or i + 1 >= len(attempts):
            raise ValueError(f"--join {spec}: no attempt starting at {hm} followed by another")
        a, nxt = attempts[i], attempts[i + 1]
        merged[a["lap"]] = (nxt["lap"], res or None)
        a["end"] = nxt["end"]
        a["ms"] = (nxt["start"] - a["start"]) * 1000 + nxt["ms"]
        a["kcal"] += nxt["kcal"] + sum(laps[k].get("total_calories") or 0 for k in range(a["lap"] + 1, nxt["lap"]))
        res = res or laps[nxt["lap"]].get("result")
        a["sent"], a["flash"] = res != "Fell", res == "Flash"
        a["result"] = res
        del attempts[i + 1]
    # --set: a result that was saved before it could be changed
    for spec in args.set:
        hm, _, res = spec.partition("=")
        a = next((x for x in attempts if local_hm(x["start"]) == hm), None)
        if a is None or res not in ("Sent", "Flash", "Fell"):
            raise ValueError(f"--set {spec}: no attempt starting at {hm}, or result not Sent/Flash/Fell")
        a["sent"], a["flash"], a["result"] = res != "Fell", res == "Flash", res
        merged.setdefault(a["lap"], None)
    same = []
    for spec in args.same:
        x, _, y = spec.partition("-")
        same.append((x, y))

    def same_group(a):
        hm = local_hm(a["start"])
        return next((k for k, (x, y) in enumerate(same) if x <= hm <= y), None)

    numbers = list(boulders) if boulders is not None and len(boulders) == len(attempts) else None
    if rope:
        numbers = list(range(len(attempts)))          # every climb is a route of its own in Garmin Connect
    boulders = []
    for k, a in enumerate(attempts):
        cur = boulders[-1] if boulders else None
        if numbers is not None:                       # the watch's own boulder numbers
            if cur is None or numbers[k] != numbers[k - 1]:
                cur = {"grade": a["grade"], "sent": False, "att": [], "same": None}
                boulders.append(cur)
            cur["att"].append(a)
            cur["sent"] = cur["sent"] or a["sent"]
            continue
        grp = same_group(a)
        if grp is not None and cur is not None and cur.get("same") == grp:
            cur["att"].append(a)
            cur["sent"] = cur["sent"] or a["sent"]
            continue
        # a new boulder: after a send, on a Flash (always a first try) or a new grade
        if cur is None or grp is not None or cur.get("same") is not None or cur["sent"] or a["flash"] or cur["grade"] != a["grade"]:
            cur = {"grade": a["grade"], "sent": False, "att": [], "same": grp}
            boulders.append(cur)
        cur["att"].append(a)
        cur["sent"] = cur["sent"] or a["sent"]

    def hr_stats(a, z):
        v = [h for t, h in hr if a <= t <= z]
        return (round(sum(v) / len(v)), max(v)) if v else (None, None)

    # climb splits (one per boulder) and rest splits between them
    splits = []
    cursor = t_start
    for bo in boulders:
        s, z = bo["att"][0]["start"], bo["att"][-1]["end"]
        if s > cursor:
            splits.append({"type": REST, "start": cursor, "end": s})
        ms = sum(a["ms"] for a in bo["att"])
        scale_diff = rope_difficulty(bo["grade"], rope_scale) if rope else difficulty(bo["grade"])
        splits.append({"type": CLIMB, "start": s, "end": z, "timer": ms, "kcal": sum(a["kcal"] for a in bo["att"]),
                       "scale": scale_diff[0], "diff": scale_diff[1],
                       "result": 3 if bo["sent"] else 2,
                       "grade": bo["grade"], "tries": len(bo["att"])})
        cursor = z
    if t_end > cursor:
        splits.append({"type": REST, "start": cursor, "end": t_end})
    for sp in splits:
        sp.setdefault("timer", (sp["end"] - sp["start"]) * 1000)
        sp.setdefault("kcal", 0)
        sp["hr"] = hr_stats(sp["start"], sp["end"])

    def split_records(d, lt):
        out = bytearray()
        for n, sp in enumerate(splits):
            v = {253: sp["end"] - 1 if sp["end"] > sp["start"] else sp["end"], 254: n, 0: sp["type"],
                 1: max((sp["end"] - sp["start"]) * 1000, sp["timer"]), 2: sp["timer"], 9: sp["start"], 27: sp["end"],
                 28: sp["kcal"], 11: 31, 12: 68 if rope else 69, 107: 127, 108: 127, 109: 127}
            if sp["hr"][0] is not None:
                v[15], v[16] = sp["hr"]
            if sp["type"] == CLIMB:
                v[69] = sp["scale"]
                v[71] = sp["result"]
                if sp["diff"] is not None:
                    v[70] = sp["diff"]
            out += encode(d, lt, v)
        return out

    def summary_records(d, lt):
        out = bytearray()
        for n, typ in enumerate((CLIMB, REST)):
            ss = [sp for sp in splits if sp["type"] == typ]
            if not ss:
                continue
            hrs = [sp["hr"] for sp in ss if sp["hr"][0] is not None]
            tot = sum(sp["timer"] for sp in ss)
            v = {253: t_start, 254: n, 0: typ, 3: len(ss), 4: tot, 13: sum(sp["kcal"] for sp in ss), 79: t_start}
            if hrs:
                v[10] = round(sum(h[0] * sp["timer"] for h, sp in zip(hrs, ss)) / max(1, tot))
                v[11] = max(h[1] for h in hrs)
            if typ == CLIMB:
                # the session's scale: the one most of its routes use
                scales = [sp["scale"] for sp in ss]
                scale = max(set(scales), key=scales.count)
                diffs = [sp["diff"] for sp in ss if sp["diff"] is not None and sp["result"] == 3 and sp["scale"] == scale]
                if diffs:
                    v[55] = max(diffs)
                v[54] = scale
                v[59] = sum(1 for sp in ss if sp["result"] == 3)
                v[58] = sum(1 for sp in ss if sp["result"] == 2)
            out += encode(d, lt, v)
        return out

    hs, end, recs = scan(b)
    lap_data = [r for r in recs if r[2] == "data" and r[3] == 19]
    split_data = [r for r in recs if r[2] == "data" and r[3] == 312]
    summ_data = [r for r in recs if r[2] == "data" and r[3] == 313]
    sess_data = [r for r in recs if r[2] == "data" and r[3] == 18]
    if len(lap_data) != len(laps) or len(sess_data) != 1 or bool(split_data) != bool(summ_data):
        raise ValueError("unexpected file layout: %d laps / %d decoded, %d splits, %d summaries"
                 % (len(lap_data), len(laps), len(split_data), len(summ_data)))

    keep_laps = {a["lap"] for a in attempts}
    lap_by_index = {lap_data.index(r): r for r in lap_data}
    new_index = {lap_i: n for n, lap_i in enumerate(sorted(keep_laps))}
    out = bytearray(b[:hs])
    last_def = {}
    for r in recs:
        s, z, kind, g, lt, d = r
        chunk = bytearray(b[s:z])
        if kind == "data" and g == 19:
            i = lap_data.index(r)
            if i not in keep_laps:
                continue
            set_field(chunk, 0, d, 254, new_index[i])
            if i in merged and merged[i] is None:
                put_str(chunk, d, 1, next(x for x in attempts if x["lap"] == i)["result"])
            elif i in merged:
                nxt, res = merged[i]
                a = next(x for x in attempts if x["lap"] == i)
                set_field(chunk, 0, d, 7, a["ms"])
                set_field(chunk, 0, d, 8, a["ms"])
                set_field(chunk, 0, d, 11, a["kcal"])
                hrs = [h for t, h in hr if a["start"] <= t <= a["end"]]
                if hrs:
                    set_field(chunk, 0, d, 15, round(sum(hrs) / len(hrs)))
                    set_field(chunk, 0, d, 16, max(hrs))
                # how it ended and the landing come from the joined attempt
                rn = lap_by_index[nxt]
                nb = b[rn[0]:rn[1]]
                for num, (o, size) in dev_offsets(d).items():
                    if laps[nxt] is not None and num != 0 and num != 1:
                        chunk[o:o + size] = nb[o:o + size]
                put_str(chunk, d, 1, a["result"])
        elif kind == "data" and g == 312:
            if r is not split_data[0]:
                continue
            chunk = split_records(d, lt)
        elif kind == "data" and g == 313:
            if r is not summ_data[0]:
                continue
            chunk = summary_records(d, lt)
        elif kind == "data" and g == 18 and rope:
            set_field(chunk, 0, d, 26, len(keep_laps))
            done = [sp for sp in splits if sp["type"] == CLIMB and sp["result"] == 3 and sp["diff"] is not None]
            if done and 14 in dev_offsets(d):                  # JustGoHigher's hardest_grade
                put_str(chunk, d, 14, max(done, key=lambda sp: sp["diff"])["grade"])
            if place and 17 in dev_offsets(d):
                put_str(chunk, d, 17, place)
        elif kind == "data" and g == 18:
            set_field(chunk, 0, d, 26, len(keep_laps))
            # JustGoUp's own totals, recounted the same way as the routes
            dv = dev_offsets(d)
            climbs = [sp for sp in splits if sp["type"] == CLIMB]
            totals = {2: len(climbs), 3: sum(1 for sp in climbs if sp["result"] == 3),
                      4: sum(1 for bo in boulders if bo["att"][0]["flash"]), 5: len(attempts)}
            for num, val in totals.items():
                if num in dv:
                    struct.pack_into(d["e"] + "H", chunk, dv[num][0], val)
            done = [sp for sp in climbs if sp["result"] == 3 and sp["diff"] is not None]
            if done and 6 in dv:
                put_str(chunk, d, 6, max(done, key=lambda sp: sp["diff"])["grade"])
            if args.place and 31 in dv:
                put_str(chunk, d, 31, args.place)
        # JustGoUp records indoor climbing (older versions cardio / rock climbing);
        # with real routes the file can be bouldering
        if kind == "data" and not rope:
            off = field_offsets(d)
            for gg, sport_f, sub_f in ((18, 5, 6), (19, 25, 39), (12, 0, 1), (312, 11, 12)):   # session, lap, sport, split
                if g == gg:
                    for fn, val in ((sport_f, 31), (sub_f, 69)):
                        if fn in off and off[fn][2] in (0x00, 0x02):
                            struct.pack_into("B", chunk, off[fn][0], val)
        if kind == "def":
            last_def[lt] = bytes(chunk)
        if r is sess_data[0] and not split_data:
            # no climb splits in the file (cardio): add definitions and records
            # before the session, then restore the local type they borrowed
            for gdef in (SPLIT_DEF, SUMM_DEF):
                out += definition_bytes(gdef, 15)
                out += split_records(gdef, 15) if gdef["g"] == 312 else summary_records(gdef, 15)
            if 15 in last_def:
                out += last_def[15]
        out += chunk
    out += b[end:-2] if len(b) > end + 2 else b""      # nothing normally between data and CRC
    size = len(out) - hs
    struct.pack_into("<I", out, 4, size)
    if hs == 14:
        struct.pack_into("<H", out, 12, crc16(out[:12]))
    out += struct.pack("<H", crc16(out))
    fitparse.FitFile(bytes(out)).parse()          # checks the CRC and the layout
    rows = [{"start": local_hm(sp["start"]), "grade": sp["grade"], "completed": sp["result"] == 3,
             "tries": sp["tries"], "seconds": sp["timer"] // 1000, "avg_hr": sp["hr"][0], "max_hr": sp["hr"][1],
             "kcal": sp["kcal"]} for sp in splits if sp["type"] == CLIMB]
    return bytes(out), rows
