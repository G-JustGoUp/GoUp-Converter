#!/usr/bin/env python3
"""GoUp Converter tests: python tests/test_converter.py (from places/converter)"""
import struct
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import fitparse  # noqa: E402
from goupconverter import routes, sessions as mi  # noqa: E402


def test_hr_matches_watch():
    # same vector as hrPackerFormat in source/tests/MacStoreTests.mc
    want = [72] * 3 + [73] * 2 + [76] * 13 + [0] * 5 + [74]
    assert mi.unpack_hr("/1803b/1C0D/0005/1A01") == want


def test_line_from_watch():
    # written by the simulator (sessionSavedForMac)
    line = ("V1|6b101ec7|3600,0,0,,,,,0,88,88,35,35,130,55,,1,,1.0.5,0|"
            "0,0,0,0,F,L,0,-1,0;0,0,0,0,X,B,0,-1,1;0,0,0,0,S,B,0,-1,1|")
    s = mi.parse_line(line)
    assert s["start"] == 0x6b101ec7 and s["tz"] == 3600 and s["out_temp"] == 13.0
    assert [a["result"] for a in s["attempts"]] == ["Flash", "Fell", "Sent"]
    assert [a["grade"] for a in s["attempts"]] == ["VB"] * 3 and s["attempts"][0]["ended_by"] == "Landing"


def make_set(d):
    table, offs = bytearray(), {}

    def ref(text):
        if text not in offs:
            offs[text] = len(table)
            raw = text.encode() + b"\0"
            table.extend(struct.pack(">H", len(raw)) + raw)
        return offs[text]

    def val(v):
        if isinstance(v, bool):
            return bytes([9, int(v)])
        if isinstance(v, int):
            return b"\x01" + struct.pack(">i", v)
        return b"\x03" + struct.pack(">I", ref(v))

    body = b"\x0b" + struct.pack(">I", len(d)) + b"".join(val(k) + val(v) for k, v in d.items())
    return b"\xab\xcd\xab\xcd" + struct.pack(">I", len(table)) + bytes(table) + b"\xda\x7a\xda\x7a" + struct.pack(">I", len(body)) + body


def test_settings_file():
    d = {"gradeScale": 0, "motionDebug": False, "jg1": "V1|a|b", "jg2": ""}
    assert mi.parse_set(make_set(d)) == d


def test_settings_written_like_the_watch():
    d = {"gradeScale": 0, "levelGrade": "5", "motionDebug": False, "jg1": "V1|a|x\nV1|b|y", "jg2": ""}
    raw = make_set(d)
    assert mi.write_set(d) == raw
    d["jg1"] = "V1|b|y"                       # one session imported
    assert mi.parse_set(mi.write_set(d)) == d


def test_build_with_routes():
    hr = "/1C05" + "b" * 30 + "/1E0A" + "M" * 40       # 76 bpm, rising, then steady
    line = ("V1|6b101ec7|3600,600,95,80,101,140,21,15,60,55,20,30,85,70,12,0,Boulderhaus,1.0.5,620|"
            "10,250,36,5,X,L,52,-1,0;120,300,151,5,S,B,0,12,0;300,180,319,6,F,L,31,-1,1;400,400,441,7,X,B,0,-1,2|" + hr)
    s = mi.parse_line(line)
    data, rows = routes.convert(mi.build(s, identity=(1, 4375, 1234567890)))
    f = fitparse.FitFile(data)
    f.parse()
    fid = next(f.get_messages("file_id")).get_values()
    assert fid["serial_number"] == 1234567890 and fid["garmin_product"] == 4375
    ses = next(f.get_messages("session")).get_values()
    assert ses["sub_sport"] in ("bouldering", 69) and ses["avg_heart_rate"] == 101 and ses["place"] == "Boulderhaus"
    laps = [m.get_values() for m in f.get_messages("lap")]
    assert [l["result"] for l in laps] == ["Fell", "Sent", "Flash", "Fell"]
    assert [(r["grade"], r["tries"], r["completed"]) for r in rows] == [("6A", 2, True), ("6A+", 1, True), ("6B", 1, False)]
    assert mi.local_name(s) == "2026-12-02-14-36-07.fit"          # local start time, as the watch names files
    climbs = [v for v in (m.get_values() for m in f.get_messages() if m.name == "unknown_312") if v.get("unknown_0") == 9]
    assert [(c["unknown_69"], c["unknown_70"]) for c in climbs] == [(9, 7), (9, 8), (9, 9)]   # Font 6A, 6A+, 6B


def test_v_scale_routes():
    # Garmin's V-scale (code 8, "VERMIN" in Connect): VB = 0, V0 = 1 ... V4 = 5
    line = ("V1|6b101ec7|3600,300,60,40,90,120,10,5,,,,,,,,1,Gym,1.0.5,300|"
            "10,100,20,4,X,B,0,-1,0;30,100,40,4,S,B,0,-1,0;60,100,70,5,F,L,40,-1,1|")
    s = mi.parse_line(line)
    data, rows = routes.convert(mi.build(s, identity=(1, 4375, 1)))
    f = fitparse.FitFile(data)
    climbs = [v for v in (m.get_values() for m in f.get_messages() if m.name == "unknown_312") if v.get("unknown_0") == 9]
    summ = next(v for v in (m.get_values() for m in f.get_messages() if m.name == "unknown_313") if v.get("unknown_0") == 9)
    assert [r["grade"] for r in rows] == ["V3", "V4"]
    assert [(c["unknown_69"], c["unknown_70"]) for c in climbs] == [(8, 4), (8, 5)]
    assert summ["unknown_54"] == 8 and summ["unknown_55"] == 5


# ---- import safety: a session leaves the watch only when its activity file is there ----

LINE = ("V1|6b101ec7|3600,600,95,80,101,140,21,15,60,55,20,30,85,70,12,0,Boulderhaus,1.0.5,620|"
        "10,250,36,5,X,L,52,-1,0;120,300,151,5,S,B,0,12,0|/1C05bbbb")


class FakeWatch:
    """A watch in memory. fail_write: 'activity' (copy silently lost), 'corrupt'
    (copy damaged), 'settings' (writing the settings file raises)."""

    def __init__(self, fail_write=None):
        self.files = {"/GARMIN/Apps/SETTINGS/GBUD3543.SET": make_set({"gradeScale": 0, "jg1": LINE, "jg2": ""})}
        self.fail = fail_write

    def list(self, folder):
        return [(p.rsplit("/", 1)[1], len(d)) for p, d in self.files.items() if p.rsplit("/", 1)[0] == folder]

    def read(self, path):
        return self.files[path]

    def write(self, folder, name, data):
        if self.fail == "settings" and folder.endswith("SETTINGS") and b"V1|" not in data:
            raise OSError("USB error")
        if self.fail == "activity" and folder.endswith("Activity"):
            return
        if self.fail == "corrupt" and folder.endswith("Activity"):
            data = data[:-1] + b"\0"
        self.files[f"{folder}/{name}"] = data

    def delete(self, path):
        del self.files[path]


def run_with(watch):
    from goupconverter import core
    with tempfile.TemporaryDirectory() as tmp:
        core.data_dir = lambda: Path(tmp)
        try:
            core.run(watch, log=lambda *_: None)
            err = None
        except RuntimeError as e:
            err = str(e)
        imported = (Path(tmp) / "imported.json").read_text() if (Path(tmp) / "imported.json").exists() else "[]"
        backups = list((Path(tmp) / "backups").glob("*")) if (Path(tmp) / "backups").exists() else []
    settings = mi.parse_set(watch.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"])
    return settings["jg1"], imported, err, backups


def test_import_clears_only_confirmed_sessions():
    jg1, imported, err, backups = run_with(FakeWatch())
    assert jg1 == "" and "6b101ec7" in imported and err is None and len(backups) == 1


def test_lost_copy_keeps_session():
    w = FakeWatch("activity")
    jg1, imported, err, _ = run_with(w)
    assert jg1 == LINE and imported == "[]" and not any("Activity" in p for p in w.files)


def test_damaged_copy_keeps_session():
    jg1, imported, err, _ = run_with(FakeWatch("corrupt"))
    assert jg1 == LINE and imported == "[]"


def test_failed_settings_write_restores_original():
    w = FakeWatch("settings")
    jg1, imported, err, backups = run_with(w)
    assert jg1 == LINE and "put back" in err and len(backups) == 1



def test_event_log():
    line = ("V1|6b101ec7|3600,600,95,80,101,140,21,15,60,55,20,30,85,70,12,0,Gym,1.0.1,620|"
            "10,250,36,5,X,L,52,-1,0|/1C05bbbb|10,C,;14,I,32/280/99;36,A,52;37,D,X;55,V,X;76,K,")
    s = mi.parse_line(line)
    assert s["events"][1] == (14, "I", "32/280/99")
    t = mi.timeline(s)
    assert "impact 3.2 g judged as caught (free fall 280 ms, arm posture 0.99)" in t
    assert "auto-stop, landing 5.2 g" in t and "BACK: still climbing (false stop)" in t
    old = mi.parse_line(line.rsplit("|", 1)[0])           # before 1.0.2: no events part
    assert old["events"] == [] and "no event log" in mi.timeline(old)


def test_max_g():
    line = ("V1|6b101ec7|3600,600,95,80,101,140,21,15,60,55,20,30,85,70,12,0,Gym,1.0.1,620,123|"
            "10,250,36,5,X,L,52,-1,0|/1C05bbbb|")
    s = mi.parse_line(line)
    assert s["max_g"] == 12.3 and "max 12.3 g" in mi.timeline(s)


def test_motion():
    # same vector as motionPackerFormat in source/tests/ConverterTests.mc
    m = mi.unpack_motion("7~2l4~41")
    assert m == [(0.75, 3)] * 3 + [(8.25, 3)] + [(0.75, 0)] * 5 + [(0.0, 1)]
    assert mi.motion_note(m) == "10 s of motion, biggest jolt 8.2 g at +3 s, arm down from +4 s"
    line = ("V1|6b101ec7|3600,600,95,80,101,140,21,15,60,55,20,30,85,70,12,0,Gym,1.0.1,620,83|"
            "10,250,36,5,X,B,0,-1,0,7~2l4~41|/1C05bbbb|10,C,;36,B,")
    s = mi.parse_line(line)
    assert len(s["attempts"][0]["motion"]) == 10 and "biggest jolt 8.2 g at +3 s" in mi.timeline(s)


def test_late_landing_event():
    assert mi.describe("A", "61/late") == ("auto-stop, landing 6.1 g (late: first judged as caught, "
                                           "then the arm hung down, still)")
    assert mi.describe("A", "52") == "auto-stop, landing 5.2 g"

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
