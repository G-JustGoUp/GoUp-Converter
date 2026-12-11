#!/usr/bin/env python3
"""GoUp Converter tests: python tests/test_converter.py (from places/converter)"""
import json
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
        original = core.data_dir
        core.data_dir = lambda: Path(tmp)
        try:
            core.run(watch, log=lambda *_: None)
            err = None
        except RuntimeError as e:
            err = str(e)
        finally:
            core.data_dir = original
        imported = (Path(tmp) / "imported.json").read_text() if (Path(tmp) / "imported.json").exists() else "[]"
        backups = list((Path(tmp) / "backups").glob("*")) if (Path(tmp) / "backups").exists() else []
    settings = mi.parse_set(watch.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"])
    return settings["jg1"], imported, err, backups


def test_import_clears_only_confirmed_sessions():
    jg1, imported, err, backups = run_with(FakeWatch())
    assert jg1 == "" and "6b101ec7" in imported and err is None and len(backups) == 1


class ZeroSizeWatch(FakeWatch):
    """Windows may report 0 for the size of every file on the watch."""
    def list(self, folder):
        return [(n, 0) for n, _ in super().list(folder)]


def test_sizes_reported_as_zero():
    jg1, imported, err, _ = run_with(ZeroSizeWatch())
    assert err is None, err
    assert jg1 == "" and "6b101ec7" in imported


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


def test_pressure():
    # same vector as pressurePackerFormat in source/tests/ConverterTests.mc
    p = mi.unpack_pressure("!OQWW~3!OPmZ.W")
    assert p == [100000] * 5 + [99952, 99955, None, 99955]
    assert mi.height_note(p) == "height: highest 4.0 m above the start at +5 s, 3.75 m at the end (+8 s)".replace("3.75", "3.8")
    line = ("V1|6b101ec7|3600,600,95,80,101,140,21,15,60,55,20,30,85,70,12,0,Gym,1.0.4,620,83|"
            "10,250,36,5,X,B,0,-1,0,7~2l4~41,!OQWW~3!OPmZ.W|/1C05bbbb|10,C,;36,B,")
    s = mi.parse_line(line)
    assert len(s["attempts"][0]["pressure"]) == 9 and "highest 4.0 m" in mi.timeline(s)
    assert "pressure" not in str(__import__("goupconverter.share", fromlist=["x"]).anonymise(s))


def test_late_landing_event():
    assert mi.describe("A", "61/late") == ("auto-stop, landing 6.1 g (late: first judged as caught, "
                                           "then the arm hung down, still)")
    assert mi.describe("A", "52") == "auto-stop, landing 5.2 g"


SHARE_LINE = ("V1|6b101ec7|3600,3720,95,800,121,178,32,15,60,55,20,30,85,70,12,1,Boulderhaus Darmstadt,1.0.4,7900,96|"
              "10,250,36,5,X,L,52,9,0,7~2l4~41;120,300,151,6,F,B,0,12,1,|/1C05bbbb|10,C,;14,I,32/280/99;36,A,52;"
              "60,G,V4>V5;61,N,;70,C,;76,K,")


def test_share_holds_only_approved_fields():
    from goupconverter import share
    s = mi.parse_line(SHARE_LINE)
    shares = share.build([{"session": s, "family": "fēnix 7"}], "x")
    text = json.dumps(shares, ensure_ascii=False)
    assert len(shares) == 1 and shares[0]["watch"] == "fēnix 7" and shares[0]["app"] == "1.0.4"
    sess = shares[0]["sessions"][0]
    assert set(sess) == {"minutes", "attempts", "events"} and sess["minutes"] == 62
    assert sess["attempts"][0] == [10, 25.0, "landing", 5.2, "fell", 0, "7~2l4~41"]
    assert [60, "G", ""] in sess["events"]                      # grade change kept, grades removed
    for secret in ("Darmstadt", "V4", "V5", "6b101ec7", "121", "178", "/1C05", "9.6"):
        assert secret not in text, secret                       # place, grades, id/date, HR, max G


def test_watch_family():
    from goupconverter import share
    assert share.family("fēnix 7 Pro Sapphire Solar") == "fēnix 7"
    assert share.family("fenix 8 - 47mm, AMOLED") == "fēnix 8"
    assert share.family("Forerunner 645 Music") == "Forerunner 645"
    assert share.family("tactix 7") == "tactix" and share.family("") == "other"


def test_unshared_and_marking():
    import os
    from goupconverter import core
    with tempfile.TemporaryDirectory() as tmp:
        os.environ["GOUP_DATA_DIR"] = tmp
        try:
            (Path(tmp) / "sessions").mkdir()
            (Path(tmp) / "sessions" / "6b101ec7.json").write_text(json.dumps({"line": SHARE_LINE, "family": "fēnix 7"}))
            first = core.unshared()
            core.mark_shared([r["id"] for r in first])
            assert len(first) == 1 and core.unshared() == []
        finally:
            del os.environ["GOUP_DATA_DIR"]

def split_like_watch(line, piece=14900, pieces_max=3):
    """What JustGoUp's Converter.add stores for a long line (source/Converter.mc)."""
    line = line[:piece * pieces_max]
    if len(line) <= 15000:
        return [line]
    sid = line.split("|")[1]
    return [line[:piece]] + [f"V1+|{sid}|{n}|{line[at:at + piece]}"
                             for n, at in enumerate(range(piece, len(line), piece), 2)]


def long_line(sid="6b101ec7"):
    """LINE with a long event log: about 31000 characters, 3 pieces."""
    events = ";".join(f"{i},C," for i in range(3000, 7000))
    return LINE.replace("6b101ec7", sid) + "|" + events


def test_long_session_pieces():
    line = long_line()
    stored = split_like_watch(line)
    assert len(stored) == 3 and stored[1].startswith("V1+|6b101ec7|2|")
    joined, orphans = mi.join_pieces(stored)
    assert joined == [(line, True)] and orphans == 0
    s = mi.parse_line(joined[0][0])
    assert len(s["events"]) == 4000 and len(s["attempts"]) == 2
    # piece 2 overwritten: the start of the session is still read, marked incomplete
    joined, _ = mi.join_pieces([stored[0], stored[2]])
    assert joined[0][1] is False and len(mi.parse_line(joined[0][0])["attempts"]) == 2
    # a piece whose session was overwritten is left over
    joined, orphans = mi.join_pieces([stored[2], "V1|6b200000|x|"])
    assert orphans == 1 and len(joined) == 1


def test_cut_line_still_reads():
    s = mi.parse_line(LINE[:LINE.index("/1C05") + 3])     # cut inside a heart-rate value
    assert len(s["attempts"]) == 2 and s["events"] == []
    s = mi.parse_line(LINE.split("|")[0] + "|" + LINE.split("|")[1] + "|" + LINE.split("|")[2] + "|10,250,3")
    assert s["attempts"] == []                             # cut inside the first attempt


def test_import_long_session_and_unknown_line():
    w = FakeWatch()
    stored = split_like_watch(long_line())
    orphan = "V1+|6b0000aa|2|leftover"
    w.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"] = make_set(
        {"gradeScale": 0, "jg1": stored[0] + "\nV9|future|format", "jg2": stored[1], "jg3": stored[2] + "\n" + orphan})
    jg1, imported, err, _ = run_with(w)
    assert err is None, err
    settings = mi.parse_set(w.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"])
    assert "6b101ec7" in imported
    assert settings["jg1"] == "V9|future|format"            # skipped, kept on the watch
    assert settings["jg2"] == "" and settings["jg3"] == ""   # pieces and the orphan removed


def test_training_effect_in_activity():
    import io
    s = mi.parse_line(LINE)
    data = mi.build(s)
    sess = next(m for m in fitparse.FitFile(io.BytesIO(data)).get_messages("session"))
    d = {f.name: f.value for f in sess}
    assert d["total_training_effect"] == 2.1 and d["total_anaerobic_training_effect"] == 1.5, d


def test_export_csv_and_json():
    import csv, io
    from goupconverter import export
    with tempfile.TemporaryDirectory() as tmp:
        assert export.write(tmp) is None                       # nothing imported yet
        (Path(tmp) / "sessions").mkdir()
        (Path(tmp) / "sessions" / "6b101ec7.json").write_text(json.dumps({"line": LINE, "family": "fēnix 7"}))
        c, j, _ = export.write(tmp)
        rows = list(csv.DictReader(io.StringIO(c.read_text())))
        data = json.loads(j.read_text())
    assert [r["result"] for r in rows] == ["Fell", "Sent"] and rows[0]["boulder"] == "1"
    assert list(rows[0]) == export.CSV_COLUMNS and rows[1]["climb_s"] == "30.0"
    assert data[0]["id"] == "6b101ec7" and len(data[0]["attempts"]) == 2 and data[0]["training_effect"]["aerobic"] == 2.1


def test_export_only_new_sessions():
    from goupconverter import export
    second = LINE.replace("6b101ec7", "6b2000aa", 1)
    with tempfile.TemporaryDirectory() as tmp:
        kept = Path(tmp) / "sessions"
        kept.mkdir()
        (kept / "6b101ec7.json").write_text(json.dumps({"line": LINE}))
        assert export.write(tmp)[2] == 1
        assert export.write(tmp) is None                       # nothing new
        (kept / "6b2000aa.json").write_text(json.dumps({"line": second}))
        c, j, n = export.write(tmp)
        assert n == 1 and [x["id"] for x in json.loads(j.read_text())] == ["6b2000aa"]
        # before 0.2.12 nothing was remembered: ids in earlier export files count as exported
        (Path(tmp) / "exported.json").unlink()
        assert export.exported(tmp) == {"6b101ec7", "6b2000aa"} and export.write(tmp) is None


def test_project_field_and_event():
    line = LINE.replace("12,0|", "12,0,,,3.1|")               # second attempt: project 3, Green
    s = mi.parse_line(line)
    assert s["attempts"][0]["project"] is None and s["attempts"][1]["project"] == {"id": 3, "colour": "Green"}
    assert mi.describe("O", "+3/1") == "new project 3 (Green)" and mi.describe("O", "3") == "climbing project 3"


def test_update_check():
    import io
    from unittest import mock
    from goupconverter import updater
    assert updater.parse("v0.10.0") > updater.parse("0.9.9") > updater.parse("0.2.3")
    rel = {"tag_name": "v9.0.0", "html_url": "https://example/rel", "assets": [
        {"name": "GoUp-Converter-9.0.0-windows.zip", "browser_download_url": "https://example/w.zip", "size": 5,
         "digest": "sha256:abc"},
        {"name": "GoUp-Converter-9.0.0-mac-arm64.zip", "browser_download_url": "https://example/a.zip", "size": 6,
         "digest": "sha256:def"},
        {"name": "GoUp-Converter-9.0.0-mac-intel.zip", "browser_download_url": "https://example/i.zip", "size": 7}]}

    def fake(body):
        return mock.patch("urllib.request.urlopen", lambda *a, **k: io.BytesIO(json.dumps(body).encode()))
    with fake(rel), mock.patch.object(updater, "asset_suffix", lambda: "-windows.zip"):
        info = updater.check()
        assert info["version"] == "9.0.0" and info["url"].endswith("w.zip") and info["sha256"] == "abc"
    with fake(rel), mock.patch.object(updater, "asset_suffix", lambda: "-mac-intel.zip"):
        assert updater.check()["sha256"] == ""
    with fake(dict(rel, tag_name="v0.0.1")), mock.patch.object(updater, "asset_suffix", lambda: "-windows.zip"):
        assert updater.check() is None                       # older than this version
    assert updater.installed_path() is None                  # not a packaged app: never replaces itself


def test_update_plan():
    from unittest import mock
    from goupconverter import updater
    assert updater.plan() is None                            # not a packaged app: download page
    for system, locked in (("darwin", "admin"), ("win32", "new")):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(updater.sys, "frozen", True, create=True), \
                mock.patch.object(updater.sys, "platform", system):
            app = Path(d) / "GoUp Converter.app"
            app.mkdir()
            with mock.patch.object(updater, "installed_path", lambda: app):
                assert updater.plan() == (app, "replace")
                with mock.patch.object(updater, "writable", lambda folder: False):
                    assert updater.plan()[1] == locked       # Mac: password prompt; Windows: user's folder
            with mock.patch.object(updater, "installed_path", lambda: None):   # place unknown or read-only
                target, how = updater.plan()
                assert how == "new" and target == updater.fallback_path() and "GoUp Converter" in str(target)


# a session: boulder 0 fell then sent; boulder 1 fell; boulder 2 flashed; boulder 3 fell (a project)
EDIT_LINE = ("V1|6b3000aa|3600,900,95,80,101,140,21,15,60,55,20,30,85,70,12,0,Boulderhaus,1.0.7,900|"
             "10,250,36,5,X,L,52,-1,0;120,300,151,5,S,B,0,12,0;200,100,211,6,X,L,40,-1,1;"
             "300,180,319,7,F,B,0,-1,2;400,90,410,8,X,L,30,-1,3,,,2.4|/1C05bbbb")


def test_edit_grade_result_merge_undo():
    from goupconverter import edits
    with tempfile.TemporaryDirectory() as tmp:
        now = lambda: mi.parse_line(edits.current(tmp, EDIT_LINE))["attempts"]
        assert edits.current(tmp, EDIT_LINE) == EDIT_LINE and not edits.edited(tmp, "6b3000aa")
        edits.apply(tmp, EDIT_LINE, edits.set_grade, 1, 9)                 # boulder 2 -> 6C
        assert [a["grade"] for a in now()] == ["6A", "6A", "6C", "6B", "6B+"]
        edits.apply(tmp, EDIT_LINE, edits.set_result, [2], True)           # its only try sent: a Flash
        assert now()[2]["result"] == "Flash"
        edits.apply(tmp, EDIT_LINE, edits.merge, 1, 2)                     # boulders 2 and 3 -> one
        a = now()
        assert [x["problem"] for x in a] == [0, 0, 1, 1, 2] and a[3]["grade"] == "6C"
        assert [x["result"] for x in a] == ["Fell", "Sent", "Flash", "Sent", "Fell"]   # 2nd try: no Flash
        edits.apply(tmp, EDIT_LINE, edits.set_result, [4], True)           # a project's first try: Sent
        assert now()[4]["result"] == "Sent"
        edits.apply(tmp, EDIT_LINE, edits.set_result, [0, 1], False)       # two tries, one step
        assert [x["result"] for x in now()][:2] == ["Fell", "Fell"]
        edits.undo(tmp, "6b3000aa")
        assert [x["result"] for x in now()][:2] == ["Fell", "Sent"]
        edits.undo(tmp, "6b3000aa")
        edits.undo(tmp, "6b3000aa")                                        # the merge is undone
        assert [x["problem"] for x in now()] == [0, 0, 1, 2, 3] and now()[3]["result"] == "Flash"
        try:
            edits.apply(tmp, EDIT_LINE, edits.merge, 2, 2)
            raise AssertionError("one boulder can't be merged")
        except ValueError:
            pass
        edits.reset(tmp, "6b3000aa")
        assert edits.current(tmp, EDIT_LINE) == EDIT_LINE
        # edits made for other data (the line on the watch is not the one edited) are ignored
        edits.apply(tmp, EDIT_LINE, edits.set_grade, 0, 3)
        other = EDIT_LINE.replace("10,250,36", "11,250,36")
        assert edits.current(tmp, other) == other


def test_routes_follow_boulder_numbers():
    from goupconverter import edits
    s = mi.parse_line(EDIT_LINE)
    nums = [a["problem"] for a in s["attempts"]]
    _, rows = routes.convert(mi.build(s), boulders=nums)
    assert len(rows) == 4 and [r["completed"] for r in rows] == [True, False, True, False]
    # two boulders in a row, same grade, neither sent: guessing makes them one route
    same = EDIT_LINE.replace("200,100,211,6,X", "200,100,211,5,X").replace("10,250,36,5,X", "10,250,36,5,X")
    same = same.replace("120,300,151,5,S", "120,300,151,5,X")
    s2 = mi.parse_line(same)
    assert len(routes.convert(mi.build(s2))[1]) == 3
    assert len(routes.convert(mi.build(s2), boulders=[a["problem"] for a in s2["attempts"]])[1]) == 4
    with tempfile.TemporaryDirectory() as tmp:
        edits.apply(tmp, EDIT_LINE, edits.merge, 0, 1)
        s3 = mi.parse_line(edits.current(tmp, EDIT_LINE))
        _, rows = routes.convert(mi.build(s3), boulders=[a["problem"] for a in s3["attempts"]])
    assert len(rows) == 3 and rows[0]["completed"]


def test_import_uses_edits():
    from goupconverter import core, edits
    watch = FakeWatch()
    with tempfile.TemporaryDirectory() as tmp:
        edits.apply(tmp, LINE, edits.set_result, [1], False)               # the send was a fall
        original = core.data_dir
        core.data_dir = lambda: Path(tmp)
        try:
            core.run(watch, log=lambda *_: None)
        finally:
            core.data_dir = original
        kept = json.loads((Path(tmp) / "sessions" / "6b101ec7.json").read_text())["line"]
    assert ",X,B," in kept and ",S," not in kept                            # export and share see the edit
    fit = next(d for p, d in watch.files.items() if p.startswith("/GARMIN/Activity/"))
    f = fitparse.FitFile(fit)
    assert [m.get_value("result") for m in f.get_messages("lap") if m.get_value("result")] == ["Fell", "Fell"]
    assert mi.parse_set(watch.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"])["jg1"] == ""   # imported and cleared

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)
