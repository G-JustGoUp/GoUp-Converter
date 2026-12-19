#!/usr/bin/env python3
"""JustDashboards tests: python tests/test_converter.py (from places/converter)"""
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
    assert shares[0]["sport"] == "boulder"                      # the receiver files it in the bouldering table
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


def test_sync_record_follows_the_toggles():
    from goupconverter import syncrecord
    s = mi.parse_line(SHARE_LINE)
    ident = ("garmin", "fenix7", 3412345678)
    off = syncrecord.build(s, ident, {})
    assert off["date"] and off["tries"] and off["watch"] == {"manufacturer": "garmin", "product": "fenix7"}
    assert not set(syncrecord.TOGGLES) & set(off)                  # everything optional is off by default
    assert "3412345678" not in json.dumps(off)
    on = syncrecord.build(s, ident, dict.fromkeys(syncrecord.TOGGLES, True))
    assert set(syncrecord.TOGGLES) <= set(on) and "3412345678" not in json.dumps(on)
    assert on["location"]["place"] == "Boulderhaus Darmstadt" and on["body_battery"] == {"start": 60, "end": 55}
    assert "pressure" not in json.dumps(off["tries"]) and "hrr" not in json.dumps(off["tries"])


def test_sync2stuff_uploads_only_what_changed():
    import hashlib
    from unittest import mock
    from goupconverter import sync2stuff
    tmp_path = Path(tempfile.mkdtemp())
    (tmp_path / "sessions").mkdir()
    (tmp_path / "sessions" / "6b101ec7.json").write_text(json.dumps({"line": SHARE_LINE, "family": "fenix"}))
    server, calls = {}, []

    def fake(method, path, s=None, body=None):
        calls.append((method, path))
        if path == "/api/sessions":
            return [{"sport": "boulder", "session_id": k, "sha256": hashlib.sha256(v).hexdigest()} for k, v in server.items()]
        if method == "PUT" and path.startswith("/api/sessions/"):
            server[path.rsplit("/", 1)[1]] = body
        return {}
    patch = mock.patch.object(sync2stuff, "_call", fake)
    patch.start()
    assert sync2stuff.sync(tmp_path) == 0 and not calls               # off: nothing leaves the computer
    sync2stuff.turn_on({"location": True}, tmp_path)
    assert calls[0][1] == "/api/register" and sync2stuff.settings(tmp_path)["on"]
    assert sync2stuff.sync(tmp_path) == 1 and sync2stuff.sync(tmp_path) == 0
    assert calls.count(("PUT", "/api/snapshot")) == 1                # web dashboards: once, then only when changed
    snap = sync2stuff.dashboard_snapshot(tmp_path, {"location": True})
    d = snap["sports"]["boulder"]["ranges"][4]
    assert d["off"] == ["Heart rate", "Body Battery"] and d["max_hr"] is None and d["sessions"][0]["place"]
    rec = json.loads(server["6b101ec7"])
    assert rec["location"] == {"place": "Boulderhaus Darmstadt"} and "heart_rate" not in rec
    sync2stuff.set_share({"location": True, "heart_rate": True}, tmp_path)
    assert sync2stuff.sync(tmp_path) == 1                                 # heart rate added: uploaded again
    sync2stuff.delete_all(tmp_path)
    after = sync2stuff.settings(tmp_path)
    assert calls[-1] == ("DELETE", "/api/account") and "sync_id" not in after
    assert not after["on"] and not any(after["share"].values())          # deleting turns every switch off
    patch.stop()


def test_sync_record_source_line_follows_the_toggles():
    from goupconverter import syncrecord
    off = syncrecord.strip_line(SHARE_LINE, {})
    s = mi.parse_line(off)
    assert s["avg_hr"] is None and s["bb_start"] is None and s["place"] == "" and not s["hr"]
    assert s["out_temp"] is None and s["wrist"] is None and all(a["hrr"] == 0 and not a["pressure"] for a in s["attempts"])
    assert s["active"] == 3720 and [a["grade"] for a in s["attempts"]] == [a["grade"] for a in mi.parse_line(SHARE_LINE)["attempts"]]
    assert syncrecord.strip_line(SHARE_LINE, dict.fromkeys(syncrecord.TOGGLES, True)) == SHARE_LINE
    rec = syncrecord.build(mi.parse_line(SHARE_LINE), share={"location": True}, family="fenix")
    assert "Boulderhaus" in rec["source"]["line"] and rec["source"]["family"] == "fenix"


def test_sync2stuff_recovery_code_restores_sessions():
    from unittest import mock
    from goupconverter import sync2stuff
    old, new = Path(tempfile.mkdtemp()), Path(tempfile.mkdtemp())
    (old / "sessions").mkdir()
    (old / "sessions" / "6b101ec7.json").write_text(json.dumps({"line": SHARE_LINE, "family": "fenix"}))
    server = {"files": {}, "recovery": None, "key": None}

    def fake(method, path, s=None, body=None):
        if path == "/api/register":
            server.update(recovery=body["recovery"], key=body["write_key"], id=body["sync_id"])
        elif s and s["write_key"] != server["key"]:
            raise sync2stuff.SyncError("401", 401)
        elif path == "/api/recover":
            if body["code"] != server["recovery"]:
                raise sync2stuff.SyncError("404", 404)
            server.update(recovery=sync2stuff.new_code(), key="b" * 64)
            return {"sync_id": server["id"], "write_key": server["key"], "recovery": server["recovery"], "share": {"location": True}}
        elif path == "/api/sessions":
            return [{"sport": "boulder", "session_id": k, "sha256": ""} for k in server["files"]]
        elif path.startswith("/api/sessions/") and method == "PUT":
            server["files"][path.rsplit("/", 1)[1]] = body
        elif path.startswith("/api/sessions/"):
            return json.loads(server["files"][path.rsplit("/", 1)[1]])
        return {}
    with mock.patch.object(sync2stuff, "_call", fake):
        sync2stuff.turn_on({"location": True}, old)
        sync2stuff.sync(old)
        code = sync2stuff.show_code(sync2stuff.settings(old)["recovery"])
        assert len(code) == 49 and sync2stuff.norm_code(code.lower().replace("-", " ")) == server["recovery"]
        sync2stuff.recover(code, new)
        assert sync2stuff.settings(new)["on"] and sync2stuff.settings(new)["share"]["location"]
        assert sync2stuff.restore(new) == (1, 0) and sync2stuff.restore(new) == (0, 0)
        back = json.loads((new / "sessions" / "6b101ec7.json").read_text())
        assert back["line"] == syncrecord_strip(SHARE_LINE, {"location": True}) and back["family"] == "fenix"
        assert "6b101ec7" in json.loads((new / "shared.json").read_text())   # never shared again
        try:
            sync2stuff.recover(code, Path(tempfile.mkdtemp()))                 # the old code no longer works
            raise AssertionError("old code worked")
        except sync2stuff.SyncError as e:
            assert e.status == 404
        try:
            sync2stuff.sync(old)                                               # nor the old computer's key
            raise AssertionError("old key worked")
        except sync2stuff.SyncError as e:
            assert e.status == 401
        for bad in ("", "1234", "IIII-LLLL-OOOO-UUUU-0000"):
            try:
                sync2stuff.norm_code(bad)
                raise AssertionError(bad)
            except sync2stuff.SyncError:
                pass


def syncrecord_strip(line, share):
    from goupconverter import syncrecord
    return syncrecord.strip_line(line, share)


def test_whats_new_shows_once_after_an_update():
    from goupconverter import whatsnew
    v = next(iter(whatsnew.NOTES))
    with tempfile.TemporaryDirectory() as d:
        assert whatsnew.pending(d, v) is None                   # fresh install: nothing was updated
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "imported.json").write_text("[]")            # an earlier version was used here
        (Path(d) / whatsnew.SEEN).write_text(list(whatsnew.NOTES)[1])
        w = whatsnew.pending(d, v)
        assert w["version"] == v and all(len(i) == 2 for i in w["items"])
        assert whatsnew.pending(d, v) is None                   # only once
        assert whatsnew.pending(d, "99.0.0") is None            # nothing newer with notes: nothing
    with tempfile.TemporaryDirectory() as d:
        (Path(d) / "imported.json").write_text("[]")            # from 0.3.4 (no record of what was seen)
        w = whatsnew.pending(d, "0.3.7")
        assert w["version"] == "0.3.5 to 0.3.7" and len(w["items"]) == sum(len(whatsnew.NOTES[v]) for v in ("0.3.5", "0.3.6", "0.3.7"))
        (Path(d) / whatsnew.SEEN).write_text("0.3.7")
        assert whatsnew.pending(d, "0.3.8")["version"] == "0.3.8"   # only what's newer than the last seen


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
                assert how == "new" and target == updater.fallback_path() and "JustDashboards" in str(target)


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


def test_edit_delete_and_split():
    from goupconverter import edits
    with tempfile.TemporaryDirectory() as tmp:
        now = lambda: mi.parse_line(edits.current(tmp, EDIT_LINE))["attempts"]
        edits.apply(tmp, EDIT_LINE, edits.delete, [2])                     # boulder 2's only try: it goes
        assert [x["problem"] for x in now()] == [0, 0, 1, 2] and len(now()) == 4
        edits.apply(tmp, EDIT_LINE, edits.delete, [0])                     # a phantom first try
        assert [x["result"] for x in now()] == ["Flash", "Flash", "Fell"]  # the send was the first real try
        edits.reset(tmp, "6b3000aa")
        edits.apply(tmp, EDIT_LINE, edits.split_boulder, 1)                # boulder 1 was two boulders
        a = now()
        assert [x["problem"] for x in a] == [0, 1, 2, 3, 4] and a[1]["result"] == "Flash"
        assert a[1]["grade"] == a[0]["grade"]
        edits.undo(tmp, "6b3000aa")
        assert edits.current(tmp, EDIT_LINE) == EDIT_LINE
        for edit, arg in ((edits.split_boulder, 0), (edits.delete, [0, 1, 2, 3, 4])):
            try:
                edits.apply(tmp, EDIT_LINE, edit, arg)
                raise AssertionError("should be refused")
            except ValueError:
                pass


def test_progress_weeks_and_projects():
    from goupconverter import progress
    with tempfile.TemporaryDirectory() as tmp:
        keep = Path(tmp) / "sessions"
        keep.mkdir()
        day2 = EDIT_LINE.replace("6b3000aa", "6b3d0000")                    # 8 days later, project sent
        day2 = day2.replace("400,90,410,8,X,L,30,-1,3,,,2.4", "400,90,410,8,S,B,0,-1,3,,,2.4")
        for ln in (EDIT_LINE, day2, LINE):
            (keep / f"{ln.split('|')[1]}.json").write_text(json.dumps({"line": ln, "family": "fenix"}))
        all_s = progress.load(tmp)
        assert len(all_s) == 3 and all_s[0]["attempts"][0]["g"] == 5
        w = progress.weeks(all_s)
        assert sum(r["sessions"] for r in w) == 3 and all(r["boulders"] >= r["sent"] for r in w)
        r = [r for r in w if r["week"] == progress.day(all_s[1]) - __import__("datetime").timedelta(
            days=progress.day(all_s[1]).weekday())][0]
        assert r["hardest"] in ("6B", "6B+") and r["rate"] <= 100
        p = progress.projects(all_s)
        assert len(p) == 1 and p[0]["tries"] == 2 and len(p[0]["days"]) == 2
        assert p[0]["sent"] == progress.day(all_s[-1]) or p[0]["sent"] is not None
        assert p[0]["to_send"] == 2
        assert progress.summary(all_s)["all"]["sessions"] == 3
        f = lambda g, name, res="Flash": {"g": g, "grade": name, "result": res, "problem": 0}
        sess = lambda *flashes: {"scale": 0, "attempts": [dict(a, problem=i) for i, a in enumerate(flashes)]}
        lv = progress.levels([sess(), sess(f(9, "6B")), sess(f(11, "6C"), f(9, "6B")),
                              sess(f(11, "6C", "Sent"))] + [sess()] * 9 + [sess(f(5, "6A"))])
        assert lv[:4] == [None, (9, "6B"), (9, "6B"), (9, "6B")]           # twice beats once
        assert lv[-1] == (5, "6A")                                          # older than 10 sessions: gone
        assert progress.load(Path(tmp) / "nothing") == [] and progress.summary([]) is None


def test_progress_dashboards():
    import datetime
    from goupconverter import progress
    f = lambda g, res="Flash", ms=30000: {"g": g, "grade": mi.FONT[g], "result": res, "climb_ms": ms}

    def sess(d, *boulders, minutes=90):
        att = [dict(a, problem=n) for n, tries in enumerate(boulders) for a in tries]
        start = int(datetime.datetime(2026, 1, 1, 18, tzinfo=datetime.timezone.utc).timestamp()) + d * 86400
        return {"id": format(start, "x"), "start": start, "tz": 0, "scale": 0, "active": minutes * 60,
                "attempts": att, "place": "Gym"}
    easy = [[f(5)], [f(6, "Fell"), f(6, "Sent")], [f(7, "Fell")]]
    hard = [[f(5)], [f(7)], [f(9, "Fell"), f(9, "Fell"), f(9, "Sent")], [f(10, "Fell")]]
    old = [sess(d, *easy) for d in (0, 7, 21, 35)]
    new = [sess(d, *hard) for d in (60, 63, 67, 70)]
    all_s = old + new
    today = datetime.date(2026, 1, 1) + datetime.timedelta(days=72)
    t = {x["name"]: x for x in progress.trends(all_s, today=today)}
    assert t["Sessions a week"]["better"] and t["Typical hardest send"]["now"] == "6C"
    assert t["Typical hardest send"]["before"] == "6A+" and t["Typical hardest send"]["better"]
    assert t["Tries per send"]["now"] == "2.0" and t["Tries per send"]["better"] is None   # 2.0 before too
    assert progress.trends(new[:1], today=today) == []                     # not enough sessions
    assert progress.trend_windows(all_s, 91) == (91, 91)
    hr_s = dict(sess(0, [f(5)], [f(6)]), hr=[100] * 60 + [150] * 60 + [175] * 30 + [0] * 10, avg_hr=None,
                max_hr=None, ae=2.5, an=None, bb_start=60, bb_end=40)
    hr_s["attempts"][0].update(start=60, climb_ms=60000, hrr=20)
    hr_s["attempts"][1].update(start=120, climb_ms=30000, hrr=-1)          # -1: no recovery measured
    assert progress.max_hr([hr_s]) == 175
    r = progress.hr_row(hr_s, 200)                                          # zones from 200 bpm
    assert r["zones"] == [1, 0, 1, 0, 0] and r["max"] == 175 and r["recovery"] == 20
    assert r["wall"] == 158 and r["rest"] == 100 and r["bb"] == (60, 40)
    # heart rate off in Sync2Stuff: Body Battery alone still gets a row, with no heart-rate numbers
    bb_only = progress.hr_row(dict(hr_s, hr=[], avg_hr=None), 200)
    assert bb_only["avg"] is None and bb_only["bb"] == (60, 40)
    assert progress.hr_row(dict(hr_s, hr=[], avg_hr=None, bb_start=None, bb_end=None), 200) is None
    assert progress.trend_windows(all_s, None, today) == (37, 36)          # 73 days: newer half, older half
    r = {label: (value, d) for label, value, d in progress.records(all_s)}
    assert r["Hardest send"] == ("6C", datetime.date(2026, 3, 2)) and r["Hardest flash"][0] == "6B"
    assert r["Most weeks in a row with a session"][0] == "2 weeks"
    assert progress.hm(80) == "1h 20m" and progress.hm(45) == "45m" and progress.hm(120) == "2h 00m"
    assert "Most time on the wall in a session" in r and r["Longest session"][0].endswith("m")
    m = [text for _, text in progress.milestones(all_s)]
    assert m[0] == "First 6C send" and m[-1] == "First 6A send" and "First 6A+ send" in m
    p = progress.pyramid(all_s)
    assert p[0] == {"grade": "6C+", "flashed": 0, "sent": 0, "not_sent": 4}
    assert [x["grade"] for x in p] == ["6C+", "6C", "6B", "6A+", "6A"]
    sp = progress.spreads(all_s)
    assert sp[0]["grade"] == "6A" and sp[0]["median"] == 30 and sp[0]["n"] == 8
    assert len(progress.in_range(all_s, 30, today)) == 4 and len(progress.in_range(all_s, None)) == 8


def test_edit_imported_session():
    """An imported session corrected from the dashboard: saved in the data folder."""
    from goupconverter import core, dashboard, updater
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp) / "sessions").mkdir()
        f = Path(tmp) / "sessions" / "6b3000aa.json"
        f.write_text(json.dumps({"line": EDIT_LINE, "family": "fenix"}))
        original, check, attached = core.data_dir, updater.check, core.watch_attached
        core.data_dir, updater.check, core.watch_attached = (lambda: Path(tmp)), (lambda: None), (lambda: None)
        try:
            api = dashboard.Api()
            assert api.edit_load_local("6b3000aa") == ""
            d = api.edit_do("6b3000aa", "split", [1])
            assert len(d["boulders"]) == 5 and d["unsaved"]
            assert "error" in api.edit_do("6b3000aa", "merge", [0, 0])
            assert api.edit_list()["local"] and api.edit_list()["unsaved"]
            assert api.edit_save() == ""
            saved = json.loads(f.read_text())["line"]
            assert saved != EDIT_LINE and [a["problem"] for a in mi.parse_line(saved)["attempts"]] == [0, 1, 2, 3, 4]
            assert not api.edit_list()["unsaved"]
            name = mi.local_name(mi.parse_line(saved))
            fit = Path(tmp) / "activities" / name                               # activity file rebuilt
            assert fit.exists() and len(routes.convert(mi.build(mi.parse_line(saved)), boulders=[0, 1, 2, 3, 4])[1]) == 5
            api.edit_do("6b3000aa", "undo", [])                                  # undo after saving
            assert api.edit_list()["unsaved"]
        finally:
            core.data_dir, updater.check, core.watch_attached = original, check, attached


def test_rebuild_activity_on_watch():
    """A corrected imported session whose file still waits on the watch: replaced there;
    a file no longer on the watch is only rebuilt on the computer; a failed write keeps the original."""
    from goupconverter import core, edits
    with tempfile.TemporaryDirectory() as tmp:
        original = core.data_dir
        core.data_dir = lambda: Path(tmp)
        try:
            name = mi.local_name(mi.parse_line(EDIT_LINE))
            old = routes.convert(mi.build(mi.parse_line(EDIT_LINE)))[0]
            w = FakeWatch()
            w.files[f"{core.ACTIVITY}/{name}"] = old
            edits.apply(tmp, EDIT_LINE, edits.merge, 0, 1)
            fixed = edits.current(tmp, EDIT_LINE)
            assert core.rebuild_activity(fixed, watch=w) == "watch"
            new = w.files[f"{core.ACTIVITY}/{name}"]
            assert new != old and new == (Path(tmp) / "activities" / name).read_bytes()
            assert core.rebuild_activity(fixed, watch=w) == "watch"                # already corrected
            del w.files[f"{core.ACTIVITY}/{name}"]
            assert core.rebuild_activity(fixed, watch=w) == "local"
            w2 = FakeWatch()
            real_write, calls = w2.write, []
            def write_once_fails(folder, name, data):                         # USB error on the new file only
                calls.append(name)
                if len(calls) == 1:
                    raise OSError("USB error")
                real_write(folder, name, data)
            w2.write = write_once_fails
            w2.files[f"{core.ACTIVITY}/{name}"] = old
            try:
                core.rebuild_activity(fixed, watch=w2)
                assert False
            except RuntimeError:
                pass
            assert w2.files[f"{core.ACTIVITY}/{name}"] == old
        finally:
            core.data_dir = original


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

def test_save_edits_to_watch():
    from goupconverter import core, edits
    watch = FakeWatch()
    path = "/GARMIN/Apps/SETTINGS/GBUD3543.SET"
    with tempfile.TemporaryDirectory() as tmp:
        original = core.data_dir
        core.data_dir = lambda: Path(tmp)
        try:
            edits.apply(tmp, LINE, edits.set_result, [1], False)
            want = edits.current(tmp, LINE)
            assert core.save_edits(watch) == 1
            on_watch = mi.parse_set(watch.files[path])["jg1"]
            assert on_watch == want and not edits.unsaved(tmp, on_watch)
            assert core.save_edits(watch) == 0                                 # nothing left to save
            assert list((Path(tmp) / "backups").iterdir())                     # the old file was kept
            edits.undo(tmp, "6b101ec7")                                        # undo after saving
            assert edits.current(tmp, on_watch) == LINE and edits.unsaved(tmp, on_watch)
            assert core.save_edits(watch) == 1
            assert mi.parse_set(watch.files[path])["jg1"] == LINE
            edits.apply(tmp, LINE, edits.set_result, [1], False)
            core.save_edits(watch)
            edits.reset(tmp, "6b101ec7")                                       # reset after saving
            assert edits.current(tmp, want) == LINE
        finally:
            core.data_dir = original


def test_replace_line_keeps_pieces():
    sid = "6b4000bb"
    long_line = f"V1|{sid}|head|" + "x" * 20000
    settings = {"jg1": "V1|aaaa|old", "jg2": "", "jg3": "", "jg4": "", "jg5": ""}
    settings["jg1"] += "\n" + long_line[:mi.PIECE]
    settings["jg2"] = f"V1+|{sid}|2|" + long_line[mi.PIECE:] + "\nV1|bbbb|after"
    lines = lambda d: [ln for k in mi.KEYS for ln in d[k].split("\n") if ln]
    assert mi.join_pieces(lines(settings))[0][1][0] == long_line
    longer = long_line.replace("head", "head-edited")
    new = mi.replace_line(settings, sid, longer)
    assert [ln for ln, _ in mi.join_pieces(lines(new))[0]] == ["V1|aaaa|old", longer, "V1|bbbb|after"]
    assert new["jg2"].endswith("V1|bbbb|after") and new["jg1"].startswith("V1|aaaa|old")
    short = f"V1|{sid}|head|" + "x" * 100                                      # now fits one field
    new = mi.replace_line(settings, sid, short)
    assert new["jg1"].endswith(short) and new["jg2"] == "V1|bbbb|after"
    try:
        mi.replace_line(settings, "missing", short)
        assert False
    except ValueError:
        pass


def test_edit_project():
    from goupconverter import edits
    with tempfile.TemporaryDirectory() as tmp:
        now = lambda: mi.parse_line(edits.current(tmp, EDIT_LINE))["attempts"]
        edits.apply(tmp, EDIT_LINE, edits.set_project, 2, "100.4")         # the flashed boulder: new Red project
        a = now()
        assert a[3]["project"] == {"id": 100, "colour": "Red"} and a[3]["result"] == "Sent"   # no Flash for a project
        assert [x["project"] for x in a[:3]] == [None, None, None] and a[4]["project"]["id"] == 2
        edits.apply(tmp, EDIT_LINE, edits.set_project, 0, "2.4")           # boulder 1 joins project 2
        assert [x["project"] and x["project"]["id"] for x in now()[:2]] == [2, 2]
        edits.apply(tmp, EDIT_LINE, edits.set_project, 2, "")              # not a project again: a Flash
        assert now()[3]["project"] is None and now()[3]["result"] == "Flash"
        assert ",".join(edits.split(edits.current(tmp, EDIT_LINE))[1][3]) == "300,180,319,7,F,B,0,-1,2"   # no empty fields left
        s = mi.parse_line(EDIT_LINE)
        s["place"] = "Boulderhaus"
        assert edits.new_project_id([s], "Boulderhaus") == 100 and edits.new_project_id([s], "Elsewhere") == 100
        s["attempts"][0]["project"] = {"id": 100, "colour": "Red"}
        assert edits.new_project_id([s], "Boulderhaus") == 101


def test_update_to_renamed_app():
    """An update whose app has the new name installs under it, next to where the old one was."""
    import shutil
    from unittest import mock
    from goupconverter import updater
    with tempfile.TemporaryDirectory() as d:
        apps, dl = Path(d) / "Applications", Path(d) / "dl"
        (apps / "GoUp Converter.app" / "Contents").mkdir(parents=True)
        (dl / "JustDashboards.app" / "Contents").mkdir(parents=True)
        (dl / "JustDashboards.app" / "Contents" / "new").write_text("0.3.5")
        with mock.patch.object(updater.shutil, "copy2", shutil.copytree):     # Windows copies a file, here a folder
            got = updater.install(dl / "JustDashboards.app", apps / "GoUp Converter.app")
        assert got == apps / "JustDashboards.app" and (got / "Contents" / "new").read_text() == "0.3.5"
        assert not (apps / "GoUp Converter.app").exists() and (apps / "GoUp Converter.app.old").exists()
        with mock.patch.object(updater, "installed_path", lambda: got):
            updater.clean_old()
        assert sorted(p.name for p in apps.iterdir()) == ["JustDashboards.app"]
        same = updater.destination(dl / "GoUp Converter.app", apps / "GoUp Converter.app")
        assert same == apps / "GoUp Converter.app"                    # 0.3.4 keeps the old name



# ---- JustGoHigher (rope climbing) ----

ROPE_LINE = ("R1|6b240579|3600,1200,600,300,120,160,25,20,88,70,35,30,190,51,5,0,Kletterhalle,0.1.0,1300,258|"
             "0,2630,280,12,F,L,146,12,0,L,0,1,45,0,5~j,!NBnTVVVVVVVVVVVV;"
             "400,3410,760,12,T,L,112,9,1,T,1,0,60,1,,!NBnRRRRRR;"
             "800,1500,960,14,S,B,0,-1,1,T,0,0,0,0,,|/1u01|0,S,L;10,C,;100,M,f600/30/27;280,A,146/0/1/0;290,V,F")


def test_rope_line():
    s = mi.parse_line(ROPE_LINE)
    assert s["sport"] == "climb" and s["metres"] == 25.8 and s["rope_scale"] == 0
    a = s["attempts"]
    assert [x["grade"] for x in a] == ["6b", "6b", "6c"] and [x["result"] for x in a] == ["Flash", "Fell", "Sent"]
    assert a[1]["falls"] == 1 and a[1]["takes"] == 1 and a[1]["style"] == "Top-rope" and a[0]["height"] == 14.6
    assert [x["problem"] for x in a] == [0, 1, 1] and a[2]["ended_by"] == "Button"
    t = mi.timeline(s)
    assert "fall: 600 ms free fall" in t and "lowered off: highest 14.6 m" in t and "6c Top-rope Sent" in t
    assert mi.join_pieces(["R1|a|xx", "R1+|a|2|yy"])[0] == [("R1|a|xxyy", True)]


def test_rope_grades_for_garmin():
    from goupconverter import fit
    assert fit.rope_difficulty("6a", 0) == (fit.SCALE_FRENCH, 9) and fit.rope_difficulty("5c+", 0) == (2, 8)
    assert fit.rope_difficulty("7-", 1) == (fit.SCALE_UIAA, 12) and fit.rope_difficulty("12", 1) == (1, 27)
    assert fit.rope_difficulty("5.10a", 2) == (fit.SCALE_YDS, 10) and fit.rope_difficulty("5.15d", 2) == (0, 38)
    assert fit.rope_difficulty("5.9", 2) == (0, 8) and fit.rope_difficulty("Green", 3) == (2, None)


def test_rope_activity():
    from goupconverter import core
    s = mi.parse_line(ROPE_LINE)
    data, rows = core.convert(s, (1, 4375, 1234))
    assert [r["completed"] for r in rows] == [True, False, True] and len(rows) == 3      # one route per climb
    ff = fitparse.FitFile(data)
    ses = next(ff.get_messages("session")).get_values()
    assert ses["sub_sport"] == 68 and ses["routes"] == 2 and ses["climbs"] == 3 and ses["falls_total"] == 1
    assert ses["takes_total"] == 1 and ses["hardest_grade"] == "6c" and abs(ses["metres_climbed"] - 25.8) < 0.01
    laps = [m.get_values() for m in ff.get_messages("lap")]
    assert [l["result"] for l in laps] == ["Flashed", "Tried", "Sent"] and laps[1]["style"] == "Top-rope"
    splits = [{f.def_num: f.raw_value for f in m.fields} for m in ff.get_messages() if m.mesg_num == 312]
    climbs = [x for x in splits if x[0] == 9]
    assert [(x[69], x[70], x[71]) for x in climbs] == [(2, 11, 3), (2, 11, 2), (2, 13, 3)]
    assert max(m.get_value("height_now") for m in ff.get_messages("record")) > 0


def test_import_both_apps():
    """JustGoUp and JustGoHigher on one watch: both imported, each settings file cleared of its own."""
    from goupconverter import core, progress
    w = FakeWatch()
    w.files["/GARMIN/Apps/SETTINGS/HIGHER01.SET"] = make_set({"gradeScale": 0, "jh1": ROPE_LINE, "jh2": ""})
    with tempfile.TemporaryDirectory() as tmp:
        original = core.data_dir
        core.data_dir = lambda: Path(tmp)
        try:
            core.run(w, log=lambda *_: None)
            imported = json.loads((Path(tmp) / "imported.json").read_text())
            assert progress.sports_with_data(tmp) == ["boulder", "climb"]
            d = progress.dashboard_data(4, state=tmp, sport="climb")
            assert d["has"] and d["summary"]["boulders"] == 2 and d["summary"]["metres"] == 26
            assert d["sessions"][0]["falls"] == 1 and d["pyramid"][0]["grade"] == "6b" and d["pyramid"][0]["sent"] == 1
            al = progress.dashboard_data(4, state=tmp, sport="all")
            assert [x["type"] for x in al["activities"]] == ["Rope climbing", "Bouldering"]          # newest first
            assert al["activities"][0]["routes"] == 2 and al["activities"][0]["hardest"] == "6b"
            assert [r["sport"] for r in al["by_sport"]] == ["boulder", "climb"] and al["rings"]["value"]["days"] > 0 and "kcal" in al["rings"]["value"] and "bb" in al["rings"]["value"]
            assert [x["sport"] for x in d["activities"]] == ["climb"]                                # a tab filters it
            assert sum(w["sessions"] for w in al["overview"]) == 2                                    # slider: sessions a week
            from goupconverter import dashboard
            one = dashboard.Api.__new__(dashboard.Api).session("6b240579")
            assert one["type"] == "Rope climbing" and one["routes"] == 2 and [r["result"] for r in one["list"]] == ["Flashed", "Sent"]
            assert one["list"][1]["tries"] == 2 and one["list"][1]["falls"] == 1 and one["metres"] == 26
            api = dashboard.Api.__new__(dashboard.Api)                       # the page's call, no window
            assert api.data(4, None, None, "all")["sport"] == "all" and api.data(4, None, None, "climb")["sport"] == "climb"
            b = progress.dashboard_data(4, state=tmp)["summary"]
            assert b["boulders"] == 1 and b["tries"] == 2 and b["metres"] == 0          # bouldering apart
        finally:
            core.data_dir = original
    assert set(imported) == {"6b101ec7", "6b240579"}
    assert mi.parse_set(w.files["/GARMIN/Apps/SETTINGS/HIGHER01.SET"])["jh1"] == ""
    assert mi.parse_set(w.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"])["jg1"] == ""
    assert sum(1 for p in w.files if p.startswith("/GARMIN/Activity/")) == 2


def test_import_without_fit_then_send():
    """Build activity files off: sessions come into Dashboards only; Send to watch makes one later.
    Build on, send off: the file stays on the computer."""
    from goupconverter import core
    w = FakeWatch()
    with tempfile.TemporaryDirectory() as tmp:
        original = core.data_dir
        core.data_dir = lambda: Path(tmp)
        try:
            assert core.run(w, log=lambda *_: None, fit=False) == 0
            rec = json.loads((Path(tmp) / "sessions" / "6b101ec7.json").read_text())
            assert rec["fit"] is False and rec["sent"] is False and not any(p.startswith("/GARMIN/Activity/") for p in w.files)
            assert mi.parse_set(w.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"])["jg1"] == ""      # off the watch
            name = core.send_to_watch(w, "6b101ec7")
            assert f"/GARMIN/Activity/{name}" in w.files and (Path(tmp) / "activities" / name).exists()
            assert json.loads((Path(tmp) / "sessions" / "6b101ec7.json").read_text())["sent"] is True
        finally:
            core.data_dir = original
    w = FakeWatch()
    with tempfile.TemporaryDirectory() as tmp:
        original = core.data_dir
        core.data_dir = lambda: Path(tmp)
        try:
            assert core.run(w, log=lambda *_: None, send=False) == 0
            rec = json.loads((Path(tmp) / "sessions" / "6b101ec7.json").read_text())
            assert rec["fit"] is True and rec["sent"] is False and list((Path(tmp) / "activities").glob("*.fit"))
            assert not any(p.startswith("/GARMIN/Activity/") for p in w.files)
        finally:
            core.data_dir = original

def test_share_rope_and_boulder_apart():
    from goupconverter import share
    shares = share.build([{"session": mi.parse_line(ROPE_LINE), "family": "fēnix 7"},
                          {"session": mi.parse_line(LINE), "family": "fēnix 7"}], "0.4.0")
    by = {x["sport"]: x for x in shares}
    assert set(by) == {"climb", "boulder"} and by["climb"]["app"] == "0.1.0"
    a = by["climb"]["sessions"][0]["attempts"][1]
    assert a[2] == "lower-off" and a[3] == 11.2 and a[7:10] == [1, 1, 0] and a[10] == "Top-rope"
    assert "6b" not in json.dumps(by["climb"])                          # no grades

def test_rope_sync_record():
    from goupconverter import syncrecord
    s = mi.parse_line(ROPE_LINE)
    r = syncrecord.build(s, share={})
    assert r["sport"] == "climb" and r["tries"][1]["falls"] == 1 and r["metres"] == 25.8
    stripped = syncrecord.strip_line(ROPE_LINE, {})
    f = stripped.split("|")[3].split(";")[0].split(",")
    assert f[10] == "0" and f[15] == "" and f[7] == "0"            # pressure blanked, falls kept
    assert mi.parse_line(stripped)["attempts"][1]["falls"] == 1

if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
            print("ok", name)


def test_project_view_and_delete():
    from goupconverter import progress, projectdel, sync2stuff
    with tempfile.TemporaryDirectory() as tmp:
        keep = Path(tmp) / "sessions"
        keep.mkdir()
        day2 = EDIT_LINE.replace("6b3000aa", "6b3d0000")                    # 8 days later: the project sent first try
        day2 = day2.replace("400,90,410,8,X,L,30,-1,3,,,2.4", "400,90,410,8,S,B,0,-1,3,,,2.4")
        for ln in (EDIT_LINE, day2):
            (keep / f"{ln.split('|')[1]}.json").write_text(json.dumps({"line": ln, "family": "fenix"}))
        all_s = progress.load(tmp)
        p = progress.projects(all_s)[0]
        d = progress.project_detail(all_s, p["id"])
        assert [x["session"] for x in d["days"]] == ["6b3000aa", "6b3d0000"]
        assert [t["result"] for x in d["days"] for t in x["tries"]] == ["Tried", "Sent"]      # a project: no Flash
        assert d["days"][0]["stress"] == [20, 30] and "skin" in d["days"][0]
        snap = sync2stuff.dashboard_snapshot(tmp, {"location": True})          # stress / skin / HR off
        sp = snap["projects"][p["id"]]
        assert sp["days"][0]["stress"] == [None, None] and sp["days"][0]["skin"] is None
        assert sp["days"][0]["tries"][0]["hr"] == [] and sp["place"] == "Boulderhaus"
        projectdel.add(tmp, p["id"], ["6b3000aa", "6b3d0000"])                 # deleted: the tries stay
        all_s = progress.load(tmp)
        assert progress.projects(all_s) == [] and len(all_s[1]["attempts"]) == 5
        assert all_s[1]["attempts"][4]["result"] == "Flash"                    # an ordinary first-try send again
        assert "3,,,2.4" not in str(sync2stuff.records(Path(tmp), {}))        # the backup has no link either
        assert projectdel.clean(EDIT_LINE, {}) == EDIT_LINE
        assert projectdel.clean(EDIT_LINE, {p["id"]: {"sessions": ["other"]}}) == EDIT_LINE   # other sessions: untouched


def test_project_deleted_on_the_web():
    from unittest import mock
    from goupconverter import projectdel, sync2stuff
    with tempfile.TemporaryDirectory() as tmp:
        calls = []

        def fake(method, path, s=None, body=None):
            calls.append((method, path, body))
            return [{"project_id": "abcdef012345", "sessions": ["6b3000aa"]}] if path == "/api/project-deletes" else {}
        with mock.patch.object(sync2stuff, "_call", fake):
            assert sync2stuff._web_deletes(Path(tmp), {}) == ["abcdef012345"]
        assert projectdel.load(tmp)["abcdef012345"]["sessions"] == ["6b3000aa"]

        def old(method, path, s=None, body=None):
            raise sync2stuff.SyncError("no", 404)
        with mock.patch.object(sync2stuff, "_call", old):                     # a server without project deletes
            assert sync2stuff._web_deletes(Path(tmp), {}) == []


def test_auto_update_and_tutorial_settings(tmp_path, monkeypatch):
    """Update automatically starts off; the tutorial flag is missing for new installs and for copies
    updated from before 0.4.2 (so both see it once), and set_setting stores both."""
    monkeypatch.setenv("GOUP_DATA_DIR", str(tmp_path))
    from goupconverter import dashboard
    st = dashboard.app_settings()
    assert st["auto_update"] is False and st["tutorial_done"] is False
    (tmp_path / "app-settings.json").write_text('{"auto_import": false}')        # an older copy's file
    assert dashboard.app_settings()["tutorial_done"] is False
    api = dashboard.Api.__new__(dashboard.Api)                                    # no threads, no window
    assert api.set_setting("tutorial_done", True) == "" and api.set_setting("auto_update", True) == ""
    st = dashboard.app_settings()
    assert st["tutorial_done"] and st["auto_update"] and st["auto_import"] is False
