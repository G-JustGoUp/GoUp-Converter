"""GoUp Converter sessions: JustGoUp's settings file, its session lines, and the
activity file built from one session (format: docs/save-for-mac.md in the app repo).

In GoUp Converter mode the watch saves no Garmin activity: each session is one
line of text in JustGoUp's hidden settings fields jg1-jg5, in the plain settings
file GARMIN/Apps/SETTINGS/<name>.SET.
"""
import datetime
import struct
from pathlib import Path

from . import fit as gr

SKELETON = Path(__file__).with_name("skeleton.fit")
SKELETON_ROPE = Path(__file__).with_name("skeleton-higher.fit")   # recorded by JustGoHigher (make_skeleton.py)
HR_ALPHA = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz+/"
FONT = ["3", "4", "4+", "5", "5+", "6A", "6A+", "6B", "6B+", "6C", "6C+", "7A", "7A+", "7B", "7B+",
        "7C", "7C+", "8A", "8A+", "8B", "8B+", "8C", "8C+", "9A"]
VSCALE = ["VB"] + [f"V{i}" for i in range(18)]
HEAD = ["tz", "active", "climb", "kcal", "avg_hr", "max_hr", "ae10", "an10", "bb_start", "bb_end",
        "stress_start", "stress_end", "out_temp10", "humidity", "wrist10", "scale", "place", "version", "elapsed",
        "max_g10"]
KEYS = ("jg1", "jg2", "jg3", "jg4", "jg5")          # JustGoUp (bouldering): "V1" lines
ROPE_KEYS = ("jh1", "jh2", "jh3", "jh4", "jh5")     # JustGoHigher (rope climbing): "R1" lines
# JustGoHigher's grade scales (its Grades.mc), by the scale number in the session line
FRENCH = ["3", "4a", "4b", "4c", "5a", "5a+", "5b", "5b+", "5c", "5c+",
          "6a", "6a+", "6b", "6b+", "6c", "6c+", "7a", "7a+", "7b", "7b+", "7c", "7c+",
          "8a", "8a+", "8b", "8b+", "8c", "8c+", "9a", "9a+", "9b", "9b+", "9c"]
UIAA = ["3", "4-", "4", "4+", "5-", "5", "5+", "6-", "6", "6+", "7-", "7", "7+",
        "8-", "8", "8+", "9-", "9", "9+", "10-", "10", "10+", "11-", "11", "11+", "12-", "12"]
YDS = ["5.5", "5.6", "5.7", "5.8", "5.9"] + [f"5.{n}{x}" for n in range(10, 16) for x in "abcd"]
ROPE_HEAD = HEAD[:-1] + ["metres10"]
STYLES = {"L": "Lead", "T": "Top-rope", "A": "Auto-belay"}
ROPE_OFFSET = 10      # "scale" of a JustGoHigher session in the dashboards: 10 + its own scale number


def rope_grades(scale, circuits=None):
    return {0: FRENCH, 1: UIAA, 2: YDS}.get(scale, circuits or [])


def sport_of(line):
    """"climb" for a JustGoHigher session line, "boulder" for JustGoUp's."""
    return "climb" if line.startswith("R1") else "boulder"


def keys_for(sport):
    return ROPE_KEYS if sport == "climb" else KEYS


# ---- the watch's settings file ----

def parse_set(b):
    """Connect IQ settings file -> {key: value}. A table of strings (marker abcdabcd),
    then the values (marker da7ada7a); strings are referenced by their offset."""
    if b[:4] != b"\xab\xcd\xab\xcd":
        raise ValueError("not a settings file")
    n = struct.unpack(">I", b[4:8])[0]
    table = b[8:8 + n]
    p = 8 + n
    if b[p:p + 4] != b"\xda\x7a\xda\x7a":
        raise ValueError("no data section")
    p += 8

    def string(off):
        ln = struct.unpack(">H", table[off:off + 2])[0]
        return table[off + 2:off + 2 + ln].rstrip(b"\0").decode("utf-8", "replace")

    def value(p):
        t = b[p]
        if t == 0:
            return None, p + 1
        if t == 1:
            return struct.unpack(">i", b[p + 1:p + 5])[0], p + 5
        if t == 2:
            return struct.unpack(">f", b[p + 1:p + 5])[0], p + 5
        if t == 3:
            return string(struct.unpack(">I", b[p + 1:p + 5])[0]), p + 5
        if t == 9:
            return bool(b[p + 1]), p + 2
        if t == 0x0B:
            cnt = struct.unpack(">I", b[p + 1:p + 5])[0]
            p += 5
            d = {}
            for _ in range(cnt):
                k, p = value(p)
                v, p = value(p)
                d[k] = v
            return d, p
        raise ValueError(f"settings value type {t} at {p}")

    return value(p)[0]


def write_set(d):
    """{key: value} -> settings file bytes, the inverse of parse_set: strings go
    into the table in the order they are written, each once."""
    table, offs = bytearray(), {}

    def ref(text):
        if text not in offs:
            offs[text] = len(table)
            raw = text.encode() + b"\0"
            table.extend(struct.pack(">H", len(raw)) + raw)
        return offs[text]

    def val(v):
        if v is None:
            return b"\x00"
        if isinstance(v, bool):
            return bytes([9, int(v)])
        if isinstance(v, int):
            return b"\x01" + struct.pack(">i", v)
        if isinstance(v, float):
            return b"\x02" + struct.pack(">f", v)
        if isinstance(v, str):
            return b"\x03" + struct.pack(">I", ref(v))
        if isinstance(v, dict):
            return b"\x0b" + struct.pack(">I", len(v)) + b"".join(val(k) + val(x) for k, x in v.items())
        raise ValueError(f"can't write settings value {v!r}")

    body = val(d)
    return (b"\xab\xcd\xab\xcd" + struct.pack(">I", len(table)) + bytes(table)
            + b"\xda\x7a\xda\x7a" + struct.pack(">I", len(body)) + body)


# ---- one session line ----

def unpack_hr(s):
    """Packed heart rate -> one value per second (0 = no reading)."""
    out, prev, i = [], 0, 0
    two = lambda k: HR_ALPHA.index(s[k]) * 64 + HR_ALPHA.index(s[k + 1])
    while i < len(s):
        if s[i] == "/" and i + 5 > len(s):
            break                                         # cut off on the watch
        if s[i] == "/":
            v, run = two(i + 1), two(i + 3)
            i += 5
        else:
            k = HR_ALPHA.index(s[i])
            v, run = prev + k // 9 - 3, k % 9 + 1
            i += 1
        out += [v] * run
        prev = v
    return out


POSTURE = ("arm down", "level", "raised", "arm up")


def unpack_motion(s):
    """Motion string -> one (peak g, posture 0-3) per second of the attempt."""
    out, i = [], 0
    while i < len(s):
        k = HR_ALPHA.index(s[i])
        n = 1
        if i + 2 < len(s) + 1 and s[i + 1:i + 2] == "~":
            n = HR_ALPHA.index(s[i + 2]) + 1
            i += 3
        else:
            i += 1
        out += [(k // 4 * 0.75, k % 4)] * n
    return out


def unpack_pressure(s):
    """Pressure string (since JustGoUp 1.0.4) -> one air pressure in Pa per second (None = no reading)."""
    out, i, last = [], 0, None
    while i < len(s):
        c = s[i]
        if c == "!":
            last = (HR_ALPHA.index(s[i + 1]) << 12) + (HR_ALPHA.index(s[i + 2]) << 6) + HR_ALPHA.index(s[i + 3])
            out.append(last)
            i += 4
            continue
        n = 1
        if s[i + 1:i + 2] == "~":
            n = HR_ALPHA.index(s[i + 2]) + 1
            i += 3
        else:
            i += 1
        for _ in range(n):
            if c == ".":
                out.append(None)
            else:
                last += HR_ALPHA.index(c) - 32
                out.append(last)
    return out


def height_note(press):
    """'highest 3.9 m above the start at +12 s, back to 0.2 m at +20 s' (12 Pa is about 1 m)."""
    vals = [(i, p) for i, p in enumerate(press) if p is not None]
    if len(vals) < 2:
        return ""
    p0 = vals[0][1]
    h = [(i, (p0 - p) / 12.0) for i, p in vals]
    top = max(h, key=lambda x: x[1])
    note = f"height: highest {top[1]:.1f} m above the start at +{top[0]} s"
    return note + f", {h[-1][1]:.1f} m at the end (+{h[-1][0]} s)"


def motion_note(motion):
    """'biggest jolt 8.3 g at +3 s, arm down from +4 s' for one attempt."""
    if not motion:
        return ""
    big = max(range(len(motion)), key=lambda i: motion[i][0])
    note = f"{len(motion)} s of motion, biggest jolt {motion[big][0]:.1f} g at +{big} s"
    down = next((i for i in range(big + 1, len(motion) - 4) if all(m[1] == 0 for m in motion[i:i + 5])), None)
    return note + (f", arm down from +{down} s" if down is not None else "")


PIECE = 14900    # JustGoUp's CONV_PIECE: text per piece of a long session
PROJECT_COLOURS = ["Yellow", "Green", "Orange", "Blue", "Red", "Purple", "Pink", "White", "Black"]   # JustGoUp's PROJ_NAMES


def join_pieces(lines):
    """JustGoUp 1.0.4+ stores a session longer than a settings field as its line's
    start plus pieces "V1+|<id>|<n>|<text>" (n = 2, 3) in the next fields. Returns
    ([(line, complete)], orphan pieces). complete is False when a piece is missing
    (overwritten on the watch) or the line was cut at the watch's limit."""
    heads, pieces = [], {}
    for ln in lines:
        if ln.startswith(("V1+|", "R1+|")):
            try:
                _, sid, n, text = ln.split("|", 3)
                pieces.setdefault(sid, {})[int(n)] = text
            except ValueError:
                continue
        else:
            heads.append(ln)
    out = []
    for ln in heads:
        bits = ln.split("|", 2)
        got = pieces.pop(bits[1], {}) if len(bits) > 1 else {}
        n, full = 2, ln
        while n in got:
            full += got.pop(n)
            n += 1
        cut = bool(got) or (len(full) >= PIECE and len(full) % PIECE == 0)
        out.append((full, not cut))
    return out, sum(len(v) for v in pieces.values())


FIELD_MAX = 15000  # JustGoUp's CONV_FIELD_MAX: characters per settings field


def replace_line(settings, sid, line):
    """settings with session sid's line replaced by line, split into pieces the way
    JustGoUp does: each piece where the old one was, extra pieces right after the
    last one. ValueError if the session isn't there or a field would get too long."""
    if len(line) <= FIELD_MAX:
        chunks = [line]
    else:
        chunks = [line[:PIECE]] + [f"{line[:2]}+|{sid}|{n}|{line[at:at + PIECE]}"
                                   for n, at in enumerate(range(PIECE, len(line), PIECE), 2)]
    keys = keys_for(sport_of(line))
    fields = {k: [ln for ln in (settings.get(k) or "").split("\n") if ln] for k in keys}
    spots = {}                                        # piece number -> (field, position)
    for k in keys:
        for i, ln in enumerate(fields[k]):
            if piece_owner(ln) == sid:
                try:
                    spots[int(ln.split("|", 3)[2])] = (k, i)
                except ValueError:
                    pass
            elif piece_owner(ln) is None and ln.split("|", 2)[1:2] == [sid]:
                spots[1] = (k, i)
    if 1 not in spots:
        raise ValueError(f"session {sid} is not on the watch")
    gone = []
    for n, (k, i) in spots.items():
        if n <= len(chunks):
            fields[k][i] = chunks[n - 1]
        else:
            gone.append((k, i))
    for k, i in sorted(gone, reverse=True):
        del fields[k][i]
    last = max(n for n in spots if n <= len(chunks))       # the last piece that has a place
    k = spots[last][0]
    i = fields[k].index(chunks[last - 1])
    for extra in chunks[last:]:                            # a longer line: new pieces after it
        i += 1
        fields[k].insert(i, extra)
    new = dict(settings)
    for k in keys:
        text = "\n".join(fields[k])
        if len(text) > FIELD_MAX and len(text) > len(settings.get(k) or ""):
            raise ValueError("the corrected session doesn't fit in the watch's settings file")
        if text != "\n".join(ln for ln in (settings.get(k) or "").split("\n") if ln):
            new[k] = text
    return new


def piece_owner(line):
    """The session id a "V1+" / "R1+" piece belongs to, or None for a session's own line."""
    return line.split("|", 2)[1] if line.startswith(("V1+|", "R1+|")) and line.count("|") >= 2 else None


def parse_line(line, circuits=None):
    if line.startswith("R1|"):
        return parse_rope(line, circuits)
    parts = line.split("|")
    if parts[0] != "V1" or not 3 <= len(parts) <= 6:    # 6th part (events) since JustGoUp 1.0.2
        raise ValueError(f"unknown session line: {line[:40]}")
    parts += [""] * (6 - len(parts))                     # a line cut on the watch: what's left
    head = dict(zip(HEAD, parts[2].split(",")))
    num = lambda k: int(head[k]) if head.get(k) not in (None, "") else None
    scale = num("scale") or 0
    grades = FONT if scale == 0 else VSCALE if scale == 1 else (circuits or [])
    attempts = []
    for a in parts[3].split(";") if parts[3] else []:
        f = a.split(",")
        if len(f) < 9 or f[4] not in ("F", "S", "X"):
            continue                                      # cut off on the watch
        st, climb, end, g, res, by, land, hrr, prob = f[:9]
        motion_raw = f[9] if len(f) > 9 else ""
        motion = unpack_motion(motion_raw)                        # since JustGoUp 1.0.2
        pressure = unpack_pressure(f[10]) if len(f) > 10 else []  # since JustGoUp 1.0.4
        project = None                                            # since JustGoUp 1.0.7: "id.colour"
        if len(f) > 11 and "." in f[11]:
            pid, _, col = f[11].partition(".")
            if pid.isdigit() and col.isdigit():
                project = {"id": int(pid), "colour": PROJECT_COLOURS[int(col) % len(PROJECT_COLOURS)]}
        g = int(g)
        attempts.append({"start": int(st), "climb_ms": int(climb) * 100, "end": int(end),
                         "grade": grades[g] if 0 <= g < len(grades) else f"#{g}",
                         "result": {"F": "Flash", "S": "Sent", "X": "Fell"}[res],
                         "ended_by": "Landing" if by == "L" else "Button",
                         "landing_g": int(land) / 10, "hrr": int(hrr), "problem": int(prob), "motion": motion,
                         "motion_raw": motion_raw, "pressure": pressure, "project": project})
    tenth = lambda k: num(k) / 10 if num(k) is not None else None
    return {"id": parts[1], "start": int(parts[1], 16), "tz": num("tz") or 0,
            "active": num("active") or 0, "elapsed": num("elapsed") or num("active") or 0,
            "kcal": num("kcal"), "avg_hr": num("avg_hr"), "max_hr": num("max_hr"), "ae": tenth("ae10"),
            "an": tenth("an10"),            # JustGoUp's own estimate: apps can't read Garmin's
            "bb_start": num("bb_start"), "bb_end": num("bb_end"), "stress_start": num("stress_start"),
            "stress_end": num("stress_end"), "out_temp": tenth("out_temp10"), "humidity": num("humidity"),
            "wrist": tenth("wrist10"), "place": head.get("place") or "", "version": head.get("version"),
            "max_g": tenth("max_g10"), "sport": "boulder",
            "attempts": attempts, "hr": unpack_hr(parts[4]),
            "events": parse_events(parts[5]), "line": line}


def parse_rope(line, circuits=None):
    """A JustGoHigher session line (docs/mystuff-format.md in its repository) -> the same dict as
    parse_line, with "sport": "climb". Each climb is an attempt: result Flash / Sent / Fell (shown as
    Flashed / Sent / Tried), "problem" is its route number, plus height (m), falls, takes, rests,
    style and top_s (seconds to its highest point)."""
    parts = line.split("|")
    if parts[0] != "R1" or not 3 <= len(parts) <= 6:
        raise ValueError(f"unknown session line: {line[:40]}")
    parts += [""] * (6 - len(parts))
    head = dict(zip(ROPE_HEAD, parts[2].split(",")))
    num = lambda k: int(head[k]) if head.get(k) not in (None, "") else None
    tenth = lambda k: num(k) / 10 if num(k) is not None else None
    scale = num("scale") or 0
    grades = rope_grades(scale, circuits)
    climbs = []
    for a in parts[3].split(";") if parts[3] else []:
        f = a.split(",")
        if len(f) < 14 or f[4] not in ("F", "S", "T"):
            continue                                      # cut off on the watch
        st, climb, end, g, res, by, height, hrr, route, style, falls, rests, top, takes = f[:14]
        motion_raw = f[14] if len(f) > 14 else ""
        g = int(g)
        climbs.append({"start": int(st), "climb_ms": int(climb) * 100, "end": int(end),
                       "grade": grades[g] if 0 <= g < len(grades) else f"#{g}",
                       "result": {"F": "Flash", "S": "Sent", "T": "Fell"}[res],
                       "ended_by": "Lower-off" if by == "L" else "Button", "landing_g": 0.0,
                       "hrr": int(hrr), "problem": int(route), "motion": unpack_motion(motion_raw),
                       "motion_raw": motion_raw, "pressure": unpack_pressure(f[15]) if len(f) > 15 else [],
                       "project": None, "height": int(height) / 10, "falls": int(falls), "takes": int(takes),
                       "rests": int(rests), "style": STYLES.get(style, style), "top_s": int(top)})
    return {"id": parts[1], "start": int(parts[1], 16), "tz": num("tz") or 0,
            "active": num("active") or 0, "elapsed": num("elapsed") or num("active") or 0,
            "kcal": num("kcal"), "avg_hr": num("avg_hr"), "max_hr": num("max_hr"), "ae": tenth("ae10"),
            "an": tenth("an10"), "bb_start": num("bb_start"), "bb_end": num("bb_end"),
            "stress_start": num("stress_start"), "stress_end": num("stress_end"), "out_temp": tenth("out_temp10"),
            "humidity": num("humidity"), "wrist": tenth("wrist10"), "place": head.get("place") or "",
            "version": head.get("version"), "max_g": None, "metres": tenth("metres10") or 0.0,
            "rope_scale": scale, "sport": "climb",
            "attempts": climbs, "hr": unpack_hr(parts[4]), "events": parse_events(parts[5]), "line": line}


ROPE_EVENT_TEXT = {"S": "session starts", "C": "climb starts (left the ground)", "c": "climb started with START",
                   "A": "lowered off", "B": "stopped with START", "K": "BACK: still climbing (false stop)",
                   "X": "climb cancelled", "D": "result screen suggests", "R": "changed to", "V": "saved",
                   "G": "grade", "H": "route's grade changed, all its goes", "N": "next route",
                   "P": "session paused", "U": "resumed"}


def describe_rope(code, value):
    word = {"S": "Sent", "T": "Tried", "F": "Flashed"}
    if code in ("A", "B"):
        h, falls, rests, takes = (value.split("/") + ["0", "0", "0", "0"])[:4]
        return (f"{ROPE_EVENT_TEXT[code]}: highest {int(h or 0) / 10:.1f} m, {falls or 0} fall(s), "
                f"{takes or 0} take(s), {rests or 0} rest(s)")
    if code == "Y" or code == "S":
        return ("style " if code == "Y" else "session starts, style ") + STYLES.get(value, value)
    if code == "M":
        kind, rest = value[:1], value[1:].split("/")
        if kind == "f":
            ff, g, drop = (rest + ["0", "0", "0"])[:3]
            return f"fall: {ff} ms free fall, rope catch {int(g or 0) / 10:.1f} g, {int(drop or 0) / 10:.1f} m lower"
        if kind == "c":
            ff, g = (rest + ["0", "0"])[:2]
            return f"jump caught on the holds ({ff} ms free fall, {int(g or 0) / 10:.1f} g, no drop): not a fall"
        if kind == "k":
            return f"take: hung on the rope {rest[0]} s, then climbed on"
    if code in ("G", "H"):
        return f"{ROPE_EVENT_TEXT[code]} {value.replace('>', ' -> ')}"
    if code in ("D", "R", "V"):
        return f"{ROPE_EVENT_TEXT[code]} {word.get(value, value)}"
    return ROPE_EVENT_TEXT.get(code, code) + (f" {value}" if value else "")


EVENT_TEXT = {"C": "climb starts", "A": "auto-stop", "B": "stopped with the button",
              "K": "BACK: still climbing (false stop)", "I": "impact judged as caught",
              "G": "grade", "D": "Sent/Fell screen suggests", "R": "changed to", "T": "15 s reminder",
              "V": "saved", "X": "attempt cancelled", "N": "next boulder", "P": "session paused", "U": "resumed",
              "E": "START ignored (Sent/Fell screen had just opened)",
              "H": "boulder's grade changed, all its tries",
              "M": "end moved to a later fall"}


def parse_events(text):
    """'sec,code,value;...' -> [(sec, code, value)]"""
    out = []
    for e in text.split(";") if text else []:
        sec, code, value = (e.split(",", 2) + ["", ""])[:3]
        if sec.isdigit():                                 # the last one may be cut off
            out.append((int(sec), code, value))
    return out


def describe(code, value):
    word = {"S": "Sent", "X": "Fell", "F": "Flash"}
    if code == "A":
        g10, _, rule = (value or "0").partition("/")
        g = int(g10 or 0) / 10
        if rule == "still":  # JustGoUp 1.0.6+
            return f"auto-stop: landing {g:.1f} g first judged as caught, then 30 s without a move (climb ends at the impact)"
        if rule == "rest":   # JustGoUp 1.0.4+
            return "auto-stop: arm hung down without a move for 30 s (climb ends when the arm went down)"
        late = " (late: first judged as caught, then the arm hung down, still)" if rule == "late" else ""
        return (f"auto-stop, landing {g:.1f} g" if g else "auto-stop, stepped off (no impact)") + late
    if code == "I":
        peak, ff, post = (value.split("/") + ["", "", ""])[:3]
        posture = "unknown" if post in ("", "-999") else f"{int(post) / 100:.2f}"
        return f"impact {int(peak) / 10:.1f} g judged as caught (free fall {ff} ms, arm posture {posture})"
    if code == "G":
        return f"grade {value.replace('>', ' -> ')}"
    if code == "O":   # JustGoUp 1.0.7+: projects
        if value.startswith("+"):
            pid, _, col = value[1:].partition("/")
            colour = PROJECT_COLOURS[int(col) % len(PROJECT_COLOURS)] if col.isdigit() else "?"
            return f"new project {pid} ({colour})"
        if value.startswith("-"):
            return f"project {value[1:]} removed"
        return f"climbing project {value}"
    if code == "M":   # JustGoUp 1.0.6+
        return f"end moved to a later fall from the wall ({int(value or 0) / 10:.1f} g): the first stop was too early"
    if code == "H":   # JustGoUp 1.0.5+: Sent/Fell screen › Change grade
        return f"boulder's grade changed {value.replace('>', ' -> ')} (all its tries)"
    if code in ("D", "R", "V"):
        return f"{EVENT_TEXT[code]} {word.get(value, value)}"
    return EVENT_TEXT.get(code, code) + (f" {value}" if value else "")


def timeline(s):
    """Readable timeline of a session: one line per event, local clock time."""
    t0 = s["start"] + s["tz"]
    clock = lambda sec: datetime.datetime.fromtimestamp(t0 + sec, datetime.timezone.utc).strftime("%H:%M:%S")
    if s.get("sport") == "climb":
        return rope_timeline(s, clock)
    lines = [f"JustGoUp session {clock(0)}, {s['place'] or 'no place'}, version {s['version']}",
             f"{len(s['attempts'])} attempts, recorded {s['active'] // 60} min"
             + (f", max {s['max_g']:.1f} g" if s.get("max_g") else ""), ""]
    if not s["events"]:
        lines.append("(no event log: recorded by JustGoUp before 1.0.2)")
    for sec, code, value in s["events"]:
        lines.append(f"{clock(sec)}  {describe(code, value)}")
    notes = [(n, a) for n, a in enumerate(s["attempts"], 1) if a.get("motion") or a.get("pressure")]
    if notes:
        lines += ["", "Motion per attempt (seconds from the climb's start):"]
        lines += [f"  #{n} {clock(a['start'])} {a['grade']} {a['result']} ({a['ended_by'].lower()}): "
                  + "; ".join(x for x in (motion_note(a.get("motion")), height_note(a.get("pressure", []))) if x)
                  for n, a in notes]
    return "\n".join(lines) + "\n"


def rope_timeline(s, clock):
    lines = [f"JustGoHigher session {clock(0)}, {s['place'] or 'no place'}, version {s['version']}",
             f"{len(s['attempts'])} climbs, {s['metres']:.0f} m climbed, recorded {s['active'] // 60} min", ""]
    for sec, code, value in s["events"]:
        lines.append(f"{clock(sec)}  {describe_rope(code, value)}")
    if s["attempts"]:
        lines += ["", "Climbs:"]
        lines += [f"  #{n} {clock(a['start'])} {a['grade']} {a['style']} {RESULT_WORD[a['result']]} "
                  f"({a['ended_by'].lower()}): {a['height']:.1f} m, {a['climb_ms'] / 1000:.0f} s, "
                  f"{a['falls']} fall(s), {a['takes']} take(s)"
                  + (f"; {motion_note(a['motion'])}" if a.get("motion") else "")
                  for n, a in enumerate(s["attempts"], 1)]
    return "\n".join(lines) + "\n"


RESULT_WORD = {"Flash": "Flashed", "Sent": "Sent", "Fell": "Tried"}


# ---- building the activity file ----

def def_record(d, lt):
    """A definition record for layout d under local type lt (developer fields kept)."""
    flag = 0x20 if d["dv"] else 0
    out = bytearray([0x40 | flag | lt, 0, 0 if d["e"] == "<" else 1]) + struct.pack(d["e"] + "H", d["g"])
    out += bytes([len(d["fs"])]) + b"".join(bytes(f) for f in d["fs"])
    if d["dv"]:
        out += bytes([len(d["dv"])]) + b"".join(bytes(f) for f in d["dv"])
    return bytes(out)


def set_dev(rec, d, num, value):
    offs = gr.dev_offsets(d)
    if num not in offs or value is None:
        return
    o, size = offs[num]
    if isinstance(value, str):
        raw = value.encode()[:size - 1]
        rec[o:o + size] = raw + b"\0" * (size - len(raw))
    elif isinstance(value, float):
        struct.pack_into(d["e"] + "f", rec, o, value)
    else:
        struct.pack_into(d["e"] + {1: "B", 2: "H", 4: "I"}[size], rec, o, max(0, int(value)))


def watch_identity(data):
    """(manufacturer, product, serial) from any activity file the watch recorded."""
    hs, end, recs = gr.scan(data)
    for r in recs:
        if r[2] == "data" and r[3] == 0:
            offs = gr.field_offsets(r[5])
            get = lambda n: struct.unpack_from(r[5]["e"] + gr.FMT[offs[n][2]], data, r[0] + offs[n][0])[0] if n in offs else None
            return get(1), get(2), get(3)
    return None


def build(s, identity=None, template=None):
    """Session s -> a JustGoUp activity file like the watch would record (no routes
    yet). identity: (manufacturer, product, serial) of the watch."""
    b = template if template is not None else SKELETON.read_bytes()
    hs, end, recs = gr.scan(b)
    first_def = {}
    for r in recs:
        if r[2] == "def" and r[3] not in first_def:
            first_def[r[3]] = r[5]
    for g in (0, 20, 19, 18, 21, 34):
        if g not in first_def:
            raise ValueError(f"template has no message {g}")
    t0 = s["start"] - gr.FIT_EPOCH
    t_end = t0 + max(s["elapsed"], max((a["end"] for a in s["attempts"]), default=0) + 1)
    out = bytearray(b[:hs])
    lt = {0: 0, 23: 4, 21: 5, 20: 6, 19: 7, 18: 8, 34: 9}

    def emit(g, values, dev=None):
        rec = bytearray(gr.encode(first_def[g], lt[g], values))
        for num, v in (dev or {}).items():
            set_dev(rec, first_def[g], num, v)
        out.extend(rec)

    # file id: the watch from the template, created at the session start
    for r in recs:
        if r[2] == "data" and r[3] == 0:
            rec = bytearray(b[r[0]:r[1]])
            rec[0] = 0
            gr.set_field(rec, 0, r[5], 4, t0)
            if identity:
                for num, v in zip((1, 2, 3), identity):
                    if v is not None and num in gr.field_offsets(r[5]):
                        gr.set_field(rec, 0, r[5], num, v)
            out += def_record(r[5], 0) + rec
            break
    # JustGoUp's developer data id and field descriptions, as recorded
    for r in recs:
        if r[3] in (206, 207):
            out += b[r[0]:r[1]]
    for g in (21, 20, 19, 18, 34):
        out += def_record(first_def[g], lt[g])
    emit(21, {253: t0, 0: 0, 1: 0})                       # timer start

    # heart-rate records (when the value changes, at least every 10 s) and laps in time order
    events = []
    last, last_t = None, -99
    for i, hr in enumerate(s["hr"]):
        if hr and (hr != last or i - last_t >= 10):
            events.append((t0 + i, 0, hr))
            last, last_t = hr, i
    for n, a in enumerate(s["attempts"]):
        events.append((t0 + a["end"], 1, (n, a)))
    events.sort(key=lambda e: (e[0], e[1]))
    hr_at = s["hr"]
    for t, kind, v in events:
        if kind == 0:
            emit(20, {253: t, 3: v})
            continue
        n, a = v
        st, en = t0 + a["start"], t0 + a["end"]
        vals = [h for h in hr_at[a["start"]:a["end"] + 1] if h]
        ms = max(1000, (en - st) * 1000)
        emit(19, {253: en, 254: n, 0: 9, 1: 1, 2: st, 7: ms, 8: ms, 11: 0, 24: 0, 25: 31, 39: 68,
                  15: round(sum(vals) / len(vals)) if vals else None, 16: max(vals) if vals else None},
             {0: a["grade"], 1: a["result"], 7: a["ended_by"], 18: a["hrr"] if a["hrr"] >= 0 else 0,
              19: float(a["landing_g"]), 32: a["climb_ms"] / 1000.0})

    emit(21, {253: t_end, 0: 0, 1: 4})                    # timer stop
    sends = [a for a in s["attempts"] if a["result"] != "Fell"]
    emit(18, {253: t_end, 0: 8, 1: 1, 2: t0, 5: 31, 6: 68, 7: (t_end - t0) * 1000, 8: s["active"] * 1000,
              11: s["kcal"], 16: s["avg_hr"], 17: s["max_hr"], 24: round(s["ae"] * 10) if s["ae"] is not None else None,
              137: round(s["an"] * 10) if s.get("an") is not None else None,
              25: 0, 26: len(s["attempts"])},
         {2: len({a["problem"] for a in s["attempts"]}), 3: len(sends),
          4: sum(1 for a in s["attempts"] if a["result"] == "Flash"), 5: len(s["attempts"]),
          11: s["out_temp"], 12: s["humidity"], 17: s["wrist"],
          22: sum(1 for a in s["attempts"] if a["result"] == "Fell" and a["landing_g"] > 0),
          23: sum(1 for a in s["attempts"] if a["landing_g"] >= 8.0),
          25: s["bb_start"], 26: s["bb_end"], 27: s["stress_start"], 28: s["stress_end"], 31: s["place"]})
    emit(34, {253: t_end, 0: s["active"] * 1000, 1: 1, 2: 0, 3: 26, 4: 1, 5: t_end + s["tz"]})

    struct.pack_into("<I", out, 4, len(out) - hs)
    if hs == 14:
        struct.pack_into("<H", out, 12, gr.crc16(out[:12]))
    out += struct.pack("<H", gr.crc16(out))
    return bytes(out)


def heights(s):
    """{second from the session start: height above the ground in m} while climbing, from each
    climb's air pressure (its first reading is the ground; about 12 Pa per metre)."""
    out = {}
    for a in s["attempts"]:
        p = [x for x in a.get("pressure") or []]
        ground = next((x for x in p if x is not None), None)
        if ground is None:
            continue
        for i, x in enumerate(p):
            if x is not None:
                out[a["start"] + i] = max(0.0, (ground - x) / 12.0)
    return out


def build_rope(s, identity=None, template=None):
    """A JustGoHigher session -> an activity file like the watch would record: one lap per climb,
    a height chart, the session's totals (no routes yet: routes.convert adds them)."""
    b = template if template is not None else SKELETON_ROPE.read_bytes()
    hs, end, recs = gr.scan(b)
    first_def = {}
    for r in recs:
        if r[2] == "def" and r[3] not in first_def:
            first_def[r[3]] = r[5]
    for g in (0, 20, 19, 18, 21, 34):
        if g not in first_def:
            raise ValueError(f"template has no message {g}")
    t0 = s["start"] - gr.FIT_EPOCH
    t_end = t0 + max(s["elapsed"], max((a["end"] for a in s["attempts"]), default=0) + 1)
    out = bytearray(b[:hs])
    lt = {0: 0, 21: 5, 20: 6, 19: 7, 18: 8, 34: 9}

    def emit(g, values, dev=None):
        rec = bytearray(gr.encode(first_def[g], lt[g], values))
        for num, v in (dev or {}).items():
            set_dev(rec, first_def[g], num, v)
        out.extend(rec)

    for r in recs:
        if r[2] == "data" and r[3] == 0:
            rec = bytearray(b[r[0]:r[1]])
            rec[0] = 0
            gr.set_field(rec, 0, r[5], 4, t0)
            if identity:
                for num, v in zip((1, 2, 3), identity):
                    if v is not None and num in gr.field_offsets(r[5]):
                        gr.set_field(rec, 0, r[5], num, v)
            out += def_record(r[5], 0) + rec
            break
    for r in recs:
        if r[3] in (206, 207):
            out += b[r[0]:r[1]]
    for g in (21, 20, 19, 18, 34):
        out += def_record(first_def[g], lt[g])
    emit(21, {253: t0, 0: 0, 1: 0})

    # records: heart rate when it changes (at least every 10 s), and every second of a climb with its height
    hts = heights(s)
    events, last, last_t = [], None, -99
    for i in range(max(len(s["hr"]), max(hts, default=-1) + 1)):
        hr = s["hr"][i] if i < len(s["hr"]) else 0
        if i in hts or (hr and (hr != last or i - last_t >= 10)):
            events.append((t0 + i, 0, (hr or None, hts.get(i, 0.0))))
            if hr:
                last, last_t = hr, i
    for n, a in enumerate(s["attempts"]):
        events.append((t0 + a["end"], 1, (n, a)))
    events.sort(key=lambda e: (e[0], e[1]))
    for t, kind, v in events:
        if kind == 0:
            emit(20, {253: t, 3: v[0]}, {25: float(v[1])})
            continue
        n, a = v
        st, en = t0 + a["start"], t0 + a["end"]
        vals = [h for h in s["hr"][a["start"]:a["end"] + 1] if h]
        ms = max(1000, (en - st) * 1000)
        emit(19, {253: en, 254: n, 0: 9, 1: 1, 2: st, 7: ms, 8: ms, 11: 0, 24: 0, 25: 31, 39: 68,
                  15: round(sum(vals) / len(vals)) if vals else None, 16: max(vals) if vals else None},
             {0: a["grade"], 1: RESULT_WORD[a["result"]], 2: a["style"], 3: float(a["height"]),
              4: a["climb_ms"] / 1000.0, 5: a["falls"], 6: a["rests"], 27: a["takes"],
              7: a["ended_by"], 9: a["hrr"] if a["hrr"] >= 0 else 0})

    emit(21, {253: t_end, 0: 0, 1: 4})
    att = s["attempts"]
    routes_n = len({a["problem"] for a in att})
    emit(18, {253: t_end, 0: 8, 1: 1, 2: t0, 5: 31, 6: 68, 7: (t_end - t0) * 1000, 8: s["active"] * 1000,
              11: s["kcal"], 16: s["avg_hr"], 17: s["max_hr"], 24: round(s["ae"] * 10) if s["ae"] is not None else None,
              137: round(s["an"] * 10) if s.get("an") is not None else None, 25: 0, 26: len(att)},
         {10: routes_n, 11: sum(1 for a in att if a["result"] != "Fell"),
          12: sum(1 for a in att if a["result"] == "Flash"), 13: len(att),
          15: float(sum(a["height"] for a in att)), 16: sum(a["falls"] for a in att),
          28: sum(a["takes"] for a in att), 24: float(max((a["height"] for a in att), default=0.0)),
          17: s["place"], 18: s["out_temp"], 19: s["humidity"],
          20: s["bb_start"], 21: s["bb_end"], 22: s["stress_start"], 23: s["stress_end"]})
    emit(34, {253: t_end, 0: s["active"] * 1000, 1: 1, 2: 0, 3: 26, 4: 1, 5: t_end + s["tz"]})

    struct.pack_into("<I", out, 4, len(out) - hs)
    if hs == 14:
        struct.pack_into("<H", out, 12, gr.crc16(out[:12]))
    out += struct.pack("<H", gr.crc16(out))
    return bytes(out)


def build_any(s, identity=None):
    return build_rope(s, identity) if s.get("sport") == "climb" else build(s, identity)


def local_name(s):
    t = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc)
    return t.strftime("%Y-%m-%d-%H-%M-%S") + ".fit"


