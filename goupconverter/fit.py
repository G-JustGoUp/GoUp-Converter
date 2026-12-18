"""FIT file basics: reading records, writing records, CRC. No dependencies."""
import struct

FONT_IDX = {"3": 3, "4": 4, "4+": 5, "5": 6, "5+": 6, "6A": 7, "6A+": 8, "6B": 9, "6B+": 10,
            "6C": 11, "6C+": 12, "7A": 13, "7A+": 14, "7B": 15, "7B+": 16, "7C": 17, "7C+": 18,
            "8A": 19, "8A+": 20, "8B": 21, "8B+": 22, "8C": 23, "8C+": 24, "9A": 25}
V_IDX = {"VB": 0, **{f"V{i}": i + 1 for i in range(18)}}
# Garmin's grading scale codes (climb split field 69, summary field 54), as Connect names them
SCALE_FONT, SCALE_V = 9, 8      # "FONT", "VERMIN"; 5 = "EWBANK" (routes)
FIT_EPOCH = 631065600
INVALID = {0x00: 0xFF, 0x01: 0x7F, 0x02: 0xFF, 0x83: 0x7FFF, 0x84: 0xFFFF, 0x85: 0x7FFFFFFF,
           0x86: 0xFFFFFFFF, 0x88: None, 0x8C: 0}
FMT = {0x00: "B", 0x01: "b", 0x02: "B", 0x83: "h", 0x84: "H", 0x85: "i", 0x86: "I", 0x88: "f", 0x8C: "I"}
CLIMB, REST = 9, 10


# Rope grades (JustGoHigher): FIT profile 21.217 climb_grading_scale 0 YDS, 1 UIAA, 2 French, and each
# scale's grade values. Grades Garmin doesn't have (French 5a+, 5b+, 5c+, 9b+, 9c) take the one below.
SCALE_YDS, SCALE_UIAA, SCALE_FRENCH = 0, 1, 2
FRENCH_IDX = {"3": 2, "4a": 3, "4b": 4, "4c": 5, "5a": 6, "5a+": 6, "5b": 7, "5b+": 7, "5c": 8, "5c+": 8,
              "6a": 9, "6a+": 10, "6b": 11, "6b+": 12, "6c": 13, "6c+": 14, "7a": 15, "7a+": 16, "7b": 17,
              "7b+": 18, "7c": 19, "7c+": 20, "8a": 21, "8a+": 22, "8b": 23, "8b+": 24, "8c": 25, "8c+": 26,
              "9a": 27, "9a+": 28, "9b": 29, "9b+": 29, "9c": 29}
UIAA_IDX = {g: i for i, g in enumerate(["1", "2", "3", "4-", "4", "4+", "5-", "5", "5+", "6-", "6", "6+",
                                         "7-", "7", "7+", "8-", "8", "8+", "9-", "9", "9+", "10-", "10", "10+",
                                         "11-", "11", "11+", "12-"])}
UIAA_IDX["12"] = UIAA_IDX["12-"]
YDS_IDX = {**{f"5.{n}": n - 1 for n in range(5, 10)},                    # 5.5 = 4 ... 5.9 = 8
           **{f"5.{n}{x}": 10 + (n - 10) * 5 + k for n in range(10, 16) for k, x in enumerate("abcd")}}


def rope_difficulty(grade, scale):
    """(Garmin scale code, grade value) for a JustGoHigher grade on its scale (0 French, 1 UIAA, 2 YDS);
    (French, None) for a gym colour."""
    g = (grade or "").strip()
    if scale == 1:
        return SCALE_UIAA, UIAA_IDX.get(g)
    if scale == 2:
        return SCALE_YDS, YDS_IDX.get(g)
    return SCALE_FRENCH, FRENCH_IDX.get(g.lower())


def difficulty(grade):
    """(Garmin scale code, grade index) for a Font or V grade; (Font, None) otherwise
    (gym colours: no grade Garmin knows)."""
    g = (grade or "").strip().upper()
    if g in V_IDX:
        return SCALE_V, V_IDX[g]
    return SCALE_FONT, FONT_IDX.get(g)


# Split / split summary layouts for files that have none (fields this tool writes;
# sizes and base types as in Garmin's own Bouldering files)
SPLIT_DEF = {"g": 312, "e": "<", "dv": [], "fs": [
    (253, 4, 0x86), (1, 4, 0x86), (2, 4, 0x86), (9, 4, 0x86), (27, 4, 0x86), (28, 4, 0x86), (70, 4, 0x86),
    (254, 2, 0x84), (0, 1, 0x00), (11, 1, 0x00), (12, 1, 0x00), (15, 1, 0x02), (16, 1, 0x02),
    (69, 1, 0x00), (71, 1, 0x00), (107, 1, 0x02), (108, 1, 0x02), (109, 1, 0x02)]}
SUMM_DEF = {"g": 313, "e": "<", "dv": [], "fs": [
    (253, 4, 0x86), (4, 4, 0x86), (13, 4, 0x86), (55, 4, 0x86), (79, 4, 0x86), (254, 2, 0x84), (3, 2, 0x84),
    (58, 2, 0x84), (59, 2, 0x84), (0, 1, 0x00), (10, 1, 0x02), (11, 1, 0x02), (54, 1, 0x00)]}


def definition_bytes(d, lt):
    out = bytearray([0x40 | lt, 0, 0]) + struct.pack("<H", d["g"]) + bytes([len(d["fs"])])
    for f in d["fs"]:
        out += bytes(f)
    return bytes(out)


def crc16(data, crc=0):
    tab = [0x0000, 0xCC01, 0xD801, 0x1400, 0xF001, 0x3C00, 0x2800, 0xE401,
           0xA001, 0x6C00, 0x7800, 0xB401, 0x5000, 0x9C01, 0x8801, 0x4400]
    for byte in data:
        for nib in (byte & 0xF, byte >> 4):
            tmp = tab[crc & 0xF]
            crc = (crc >> 4) & 0x0FFF
            crc = crc ^ tmp ^ tab[nib]
    return crc


def scan(b):
    """Raw records: (start, end, kind, global, local, definition) in file order."""
    hs = b[0]
    end = hs + struct.unpack("<I", b[4:8])[0]
    p, defs, out = hs, {}, []
    while p < end:
        s = p
        h = b[p]
        p += 1
        if h & 0x80:                                   # compressed timestamp data
            lt = (h >> 5) & 3
            p += defs[lt]["size"]
            out.append((s, p, "data", defs[lt]["g"], lt, defs[lt]))
            continue
        lt = h & 15
        if h & 0x40:
            e = "<" if b[p + 1] == 0 else ">"
            g = struct.unpack(e + "H", b[p + 2:p + 4])[0]
            n = b[p + 4]
            p += 5
            fs = [tuple(b[p + 3 * i:p + 3 * i + 3]) for i in range(n)]
            p += 3 * n
            dv = []
            if h & 0x20:
                nd = b[p]
                p += 1
                dv = [tuple(b[p + 3 * i:p + 3 * i + 3]) for i in range(nd)]
                p += 3 * nd
            d = {"g": g, "e": e, "fs": fs, "dv": dv, "size": sum(f[1] for f in fs) + sum(x[1] for x in dv)}
            defs[lt] = d
            out.append((s, p, "def", g, lt, d))
        else:
            d = defs[lt]
            p += d["size"]
            out.append((s, p, "data", d["g"], lt, d))
    return hs, end, out


def field_offsets(d):
    off, o = {}, 1
    for num, size, bt in d["fs"]:
        off[num] = (o, size, bt)
        o += size
    return off


def encode(d, lt, values):
    """A data record for definition d (local type lt) from {field: value}; missing = invalid."""
    e = d["e"]
    out = bytearray([lt])
    for num, size, bt in d["fs"]:
        v = values.get(num)
        if bt == 0x07:
            raw = (v or "").encode()[:size - 1]
            out += raw + b"\0" * (size - len(raw))
            continue
        f = FMT.get(bt)
        if f is None or size % struct.calcsize(f):
            out += b"\xff" * size
            continue
        count = size // struct.calcsize(f)
        if v is None:
            inv = INVALID[bt]
            out += (b"\xff" * size) if inv is None else struct.pack(e + f * count, *([inv] * count))
        else:
            out += struct.pack(e + f * count, *([v] + [INVALID[bt] or 0] * (count - 1)))
    for _num, size, _ in d["dv"]:
        out += b"\xff" * size
    return bytes(out)


def set_field(b, rec_start, d, num, value):
    o, size, bt = field_offsets(d)[num]
    struct.pack_into(d["e"] + FMT[bt], b, rec_start + o, value)


def fit_ts(dt):
    import datetime
    return int(dt.replace(tzinfo=datetime.timezone.utc).timestamp()) - FIT_EPOCH


def dev_offsets(d):
    """Developer field number -> (offset in record, size); they follow the normal fields."""
    o = 1 + sum(f[1] for f in d["fs"])
    out = {}
    for num, size, _idx in d["dv"]:
        out[num] = (o, size)
        o += size
    return out


def put_str(rec, d, num, text):
    o, size = dev_offsets(d)[num]
    raw = text.encode()[:size - 1]
    rec[o:o + size] = raw + b"\0" * (size - len(raw))


def local_hm(ts):
    import datetime
    return datetime.datetime.fromtimestamp(ts + FIT_EPOCH).strftime("%H:%M")
