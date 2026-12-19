#!/usr/bin/env python3
"""What starts each feature, by a click and on its own: python -m pytest tests/test_triggers.py

The test names carry the IDs of the test plan (A = automatic, M = manual, W = automatic only).
The watch is simulated (FakeWatch from test_converter.py): the app's own code runs, only USB is faked.

Sync2Stuff talks to a fake JustDoStuff.eu here. With JDS_TEST_SITE set (e.g. http://127.0.0.1:8088,
a local copy of web/public with its database) the same tests run against the real PHP server."""
import json
import os
import sys
import tempfile
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from test_converter import EDIT_LINE, LINE, SHARE_LINE, FakeWatch as _FakeWatch, make_set  # noqa: E402
from goupconverter import core, dashboard, projectdel, sessions, share, sync2stuff  # noqa: E402

LIVE = os.environ.get("JDS_TEST_SITE")


class Watch(_FakeWatch):
    """The simulated watch, with what the app asks of a real one besides files."""
    def __init__(self, line=LINE, **k):
        super().__init__(**k)
        self.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"] = make_set({"gradeScale": 0, "jg1": line, "jg2": ""})
        self.opened = 0

    def model(self):
        return "fenix 7"

    def close(self):
        pass

    def waiting(self):
        return sessions.parse_set(self.files["/GARMIN/Apps/SETTINGS/GBUD3543.SET"])["jg1"]

    def activities(self):
        return [p for p in self.files if p.startswith("/GARMIN/Activity/")]


class FakeSite:
    """JustDoStuff.eu's API, as far as the app uses it (web/public/api/index.php)."""
    def __init__(self):
        self.users, self.files, self.deletes, self.calls, self.snapshot = {}, {}, [], [], None
        self.offline = False

    def __call__(self, method, path, s=None, body=None):
        self.calls.append((method, path))
        if self.offline:
            raise sync2stuff.SyncError("couldn't reach JustDoStuff.eu (offline)")
        if path == "/api/register":
            self.users[body["sync_id"]] = body["write_key"]
            return {}
        if not s or self.users.get(s["sync_id"]) != s["write_key"]:
            raise sync2stuff.SyncError("the JustDoStuff.eu server answered 401", 401)
        if path == "/api/share":                       # a toggle switched off: gone from every record
            for k, v in self.files.items():
                rec = json.loads(v)
                for cat, on in body.items():
                    if not on:
                        rec.pop(cat, None)
                self.files[k] = json.dumps(rec).encode()
            return {}
        if path == "/api/sessions":
            import hashlib
            return [{"sport": k[0], "session_id": k[1], "sha256": hashlib.sha256(v).hexdigest()} for k, v in self.files.items()]
        if path.startswith("/api/sessions/"):
            sport, sid = path.split("/")[3:5]
            if method == "PUT":
                self.files[(sport, sid)] = body
                return {}
            return json.loads(self.files[(sport, sid)])
        if path == "/api/snapshot":
            self.snapshot = json.loads(body)
            return {}
        if path == "/api/project-deletes":
            return list(self.deletes)
        if path == "/api/project-deletes/done":
            self.deletes = [d for d in self.deletes if d["project_id"] not in body["ids"]]
            return {}
        if path == "/api/account":
            del self.users[s["sync_id"]]
            self.files.clear()
            return {}
        return {}

    # what the tests read back, the same way in both modes
    def record(self, sport, sid):
        return self(("GET"), f"/api/sessions/{sport}/{sid}", sync2stuff.settings())

    def has(self, sport, sid):
        return any(r["sport"] == sport and r["session_id"] == sid for r in self("GET", "/api/sessions", sync2stuff.settings()))

    def web_delete_project(self, pid, sids):
        self.deletes.append({"project_id": pid, "sessions": sids})


class LiveSite(FakeSite):
    """The real PHP API at JDS_TEST_SITE."""
    def __init__(self):
        super().__init__()
        self._real = sync2stuff._call

    def __call__(self, method, path, s=None, body=None):
        self.calls.append((method, path))
        if self.offline:
            raise sync2stuff.SyncError("couldn't reach JustDoStuff.eu (offline)")
        return self._real(method, path, s, body)

    def web_delete_project(self, pid, sids):
        """The web page's Delete project: signs in with a one-time code, then deletes."""
        import urllib.request
        code = self("POST", "/api/login-code", sync2stuff.settings())["code"]
        req = urllib.request.Request(LIVE + "/api/signin", data=json.dumps({"code": code}).encode(), method="POST",
                                     headers={"Content-Type": "application/json"})
        with urllib.request.urlopen(req) as r:
            cookie = r.headers["Set-Cookie"].split(";")[0]
        req = urllib.request.Request(f"{LIVE}/api/me/projects/{pid}/delete", data=b"", method="POST",
                                     headers={"Cookie": cookie})
        with urllib.request.urlopen(req) as r:
            assert json.loads(r.read())["ok"]


class App:
    """The app's Api with its data folder in a temporary folder, the simulated watch and a test site."""
    def __init__(self, watch=None, settings=None, sync=False, toggles=None, start=True):
        self.tmp = tempfile.mkdtemp()
        self.watch = watch or Watch()
        self.site = LiveSite() if LIVE else FakeSite()
        self.shared = []
        self.share_fail = False
        self.attached = True

        def open_watch(log=print, stop=None):
            self.watch.opened += 1
            if getattr(self.watch, "broken", None):
                raise RuntimeError(self.watch.broken)
            return self.watch

        def send_share(x):
            if self.share_fail:
                raise OSError("network is unreachable")
            self.shared.append(x)
            return 200
        self.patches = [mock.patch.dict(os.environ, {"GOUP_DATA_DIR": self.tmp, "NO_PROXY": "127.0.0.1", "no_proxy": "127.0.0.1"}),
                        mock.patch.object(core, "open_watch", open_watch),
                        mock.patch.object(core, "watch_attached", lambda: self.attached),
                        mock.patch.object(share, "send", send_share),
                        mock.patch.object(sync2stuff, "_call", self.site),
                        mock.patch.object(dashboard.Api, "_watch_usb", lambda api: None),   # driven by usb() below
                        mock.patch.object(dashboard.updater, "check", lambda timeout=10: None),
                        mock.patch.object(dashboard.updater, "clean_old", lambda: None)]
        if LIVE:
            self.patches.append(mock.patch.object(sync2stuff, "SITE", LIVE))
        for p in self.patches:
            p.start()
        if settings:
            dashboard.save_app_settings(dict(dashboard.SETTINGS_DEFAULT, **settings))
        if sync:
            sync2stuff.turn_on(toggles or {"heart_rate": True, "location": True})
        self.api = dashboard.Api() if start else None

    @property
    def dir(self):
        return Path(self.tmp)

    def stop(self):
        self.wait()
        for p in reversed(self.patches):
            p.stop()

    def wait(self, timeout=20):
        """Until the job and Sync2Stuff are done."""
        end = time.time() + timeout
        while time.time() < end:
            if self.api is None or (not self.api._busy() and not self.api._sync["running"]):
                return
            time.sleep(0.02)
        raise TimeoutError("still busy")

    def usb(self, seen, clock=time.time):
        """Runs the app's every-2-s USB check once per value in seen (True plugged in, False not, None can't
        tell), letting each started job finish, as 2 s would. Returns how many imports it started."""
        seen, started = list(seen), []
        real = self.api.start_import

        def counting():
            started.append(1)
            return real()

        def tick(_):
            self.wait()
            if not seen:
                raise StopIteration
            self.attached = seen.pop(0)
        with mock.patch.object(self.api, "start_import", counting), \
                mock.patch.object(dashboard, "time", SimpleNamespace(sleep=tick, time=clock)):
            self.attached = seen.pop(0)
            try:
                WATCH_USB(self.api)
            except StopIteration:
                pass
        self.wait()
        return len(started)

    def job(self):
        return self.api._job

    def kept(self):
        return sorted(f.stem for f in (self.dir / "sessions").glob("*.json")) if (self.dir / "sessions").exists() else []


WATCH_USB = dashboard.Api._watch_usb          # the real loop, before App patches it out


@pytest.fixture
def make():
    made = []

    def _make(**k):
        a = App(**k)
        made.append(a)
        return a
    yield _make
    for a in made:
        a.stop()


def keep(app, line, sid=None):
    d = app.dir / "sessions"
    d.mkdir(exist_ok=True)
    (d / f"{sid or line.split('|')[1]}.json").write_text(json.dumps({"line": line, "family": "fenix"}))


# ---- 1 Import from watch --------------------------------------------------------------------------

def test_A1_auto_import_when_plugged_in(make):
    a = make()
    assert a.usb([False, False, True, True, True]) == 1
    assert a.kept() == ["6b101ec7"] and a.watch.waiting() == ""        # imported, and off the watch


def test_A2_auto_import_when_already_plugged_in_at_start(make):
    a = make()
    assert a.usb([True, True]) == 1 and a.kept() == ["6b101ec7"]


def test_A3_no_auto_import_with_the_switch_off(make):
    a = make(settings={"auto_import": False})
    assert a.usb([False, True, True]) == 0 and a.kept() == [] and a.watch.waiting() == LINE


def test_auto_import_never_starts_when_usb_cant_be_told(make):
    a = make()
    assert a.usb([None, None, None]) == 0 and a.watch.opened == 0


def test_A4_auto_import_with_nothing_new(make):
    a = make(watch=Watch(line=""))
    assert a.usb([False, True]) == 1
    j = a.job()
    assert j["done"] and not j["error"] and any("0 new" in x for x in j["lines"]) and a.kept() == []


def broken_app(make, error="the watch didn't answer within 30 s"):
    w = Watch()
    w.broken = error
    return make(watch=w), w


def test_A5_failed_auto_import_is_tried_again_after_a_minute(make):
    a, w = broken_app(make)
    now = [1000.0]
    a.usb([False, True, True], clock=lambda: now[0])
    assert a.job()["error"] and w.opened == 1
    assert a.job()["lines"][-1] == "Trying again in 1 minute (try 2 of 3)."
    now[0] += 59
    a.usb([True, True], clock=lambda: now[0])
    assert w.opened == 1                                # not before the minute is up
    w.broken = None                                     # the watch is ready now, still plugged in
    now[0] += 2
    a.usb([True, True], clock=lambda: now[0])
    assert w.opened == 2 and a.kept() == ["6b101ec7"] and not a.job()["error"]


def test_A5_three_tries_at_most(make):
    a, w = broken_app(make)
    with mock.patch.object(dashboard, "AUTO_RETRY_WAIT", 0):
        a.usb([False] + [True] * 10)
    assert w.opened == 3
    assert a.job()["lines"][-1].startswith("Stopped after 3 tries.")


def test_A5_unplugging_starts_the_tries_afresh(make):
    a, w = broken_app(make)
    with mock.patch.object(dashboard, "AUTO_RETRY_WAIT", 0):
        a.usb([False] + [True] * 6 + [False, True])
    assert w.opened == 4                                # 3, then 1 more for the new plug-in


def test_A5_no_retry_after_a_manual_import_or_stop_waiting(make):
    a, w = broken_app(make)
    with mock.patch.object(dashboard, "AUTO_RETRY_WAIT", 0):
        a.api._attached = True
        a.api.start_import()                            # the Import button
        a.wait()
        a.usb([True] * 4)
        assert w.opened == 1
        a2, w2 = broken_app(make)
        a2.usb([False, True])
        a2.api.cancel_wait()                            # Stop waiting
        a2.usb([True] * 4)
        assert w2.opened == 1


def test_A5_no_retry_with_the_switch_turned_off(make):
    a, w = broken_app(make)
    with mock.patch.object(dashboard, "AUTO_RETRY_WAIT", 0):
        a.usb([False, True])
        a.api.set_setting("auto_import", False)
        a.usb([True] * 4)
    assert w.opened == 1


def test_A7_quick_replug_imports_once(make):
    a = make()
    a.usb([False, True, False, True, False, True])
    assert a.kept() == ["6b101ec7"] and len(a.watch.activities()) == 1
    assert json.loads((a.dir / "imported.json").read_text()) == ["6b101ec7"]


def test_A7_second_import_while_one_runs_is_refused(make):
    a = make()
    gate = threading.Event()
    real = core.run
    with mock.patch.object(core, "run", lambda *x, **k: (gate.wait(5), real(*x, **k))[1]):
        assert a.api.start_import() == ""
        assert "busy" in a.api.start_import()
        gate.set()
        a.wait()
    assert a.kept() == ["6b101ec7"] and len(a.watch.activities()) == 1


def test_M1_manual_import(make):
    a = make(settings={"auto_import": False})
    assert a.api.start_import() == ""
    a.wait()
    j = a.job()
    assert j["kind"] == "import" and j["done"] and not j["error"], j["lines"]
    assert a.kept() == ["6b101ec7"] and a.watch.waiting() == ""


def test_manual_import_without_a_watch(make):
    a = make()
    a.attached = False
    a.api._attached = False
    assert "No watch connected" in a.api.start_import() and a.api._job is None


# ---- 2 Build activity file, 3 Copy it to the watch ------------------------------------------------

def test_A8_import_builds_the_activity_file(make):
    a = make()
    a.api.start_import()
    a.wait()
    files = sorted(p.suffix for p in (a.dir / "activities").iterdir())
    assert files == [".fit", ".txt"]


def test_A9_M2_build_off_then_send_to_watch(make):
    a = make(settings={"build_fit": False})
    a.api.start_import()
    a.wait()
    rec = json.loads((a.dir / "sessions" / "6b101ec7.json").read_text())
    assert rec["fit"] is False and not a.watch.activities() and not list((a.dir / "activities").glob("*.fit"))
    assert a.api.session("6b101ec7")["sent"] is False                    # the page offers Send to watch
    assert a.api.send_to_watch("6b101ec7") == ""                          # M2: the click
    a.wait()
    assert len(a.watch.activities()) == 1 and list((a.dir / "activities").glob("*.fit"))
    assert a.api.session("6b101ec7")["sent"] is True


def test_A10_import_copies_the_file_to_the_watch(make):
    a = make()
    a.api.start_import()
    a.wait()
    assert len(a.watch.activities()) == 1 and a.watch.activities()[0].endswith(".fit")


def test_A11_M3_send_off_then_send_to_watch(make):
    a = make(settings={"send_to_watch": False})
    a.api.start_import()
    a.wait()
    assert list((a.dir / "activities").glob("*.fit")) and not a.watch.activities()
    assert a.api.send_to_watch("6b101ec7") == ""                          # M3: the click
    a.wait()
    assert len(a.watch.activities()) == 1
    assert a.api.send_to_watch("6b101ec7") == ""                          # twice: still one file on the watch
    a.wait()
    assert len(a.watch.activities()) == 1


def test_send_needs_build(make):
    a = make(settings={"build_fit": False, "send_to_watch": True})
    a.api.start_import()
    a.wait()
    assert not a.watch.activities()


# ---- 4 Help us with Stuff -------------------------------------------------------------------------

def test_A12_auto_share_after_import(make):
    a = make(settings={"share_sessions": True})
    a.api.start_import()
    a.wait()
    assert len(a.shared) == 1 and any("shared, anonymised" in x for x in a.job()["lines"])
    assert "already shared" in a.api.share_info()["empty"]


def test_A13_auto_share_also_sends_older_unshared_sessions(make):
    """Today's behaviour, for B to decide: a session imported while the switch was off goes too."""
    a = make(settings={"share_sessions": True})
    keep(a, SHARE_LINE, "6a000001")
    a.api.start_import()
    a.wait()
    sent = [s for x in a.shared for s in x["sessions"]]
    assert len(sent) == 2


def test_A14_no_share_with_the_switch_off(make):
    a = make()
    a.api.start_import()
    a.wait()
    assert a.shared == [] and len(a.api.share_info()["rows"]) == 1


def test_A15_auto_share_offline(make):
    a = make(settings={"share_sessions": True})
    a.share_fail = True
    a.api.start_import()
    a.wait()
    j = a.job()
    assert not j["error"] and a.kept() == ["6b101ec7"] and any("Sending failed" in x for x in j["lines"])
    assert len(core.unshared()) == 1


def test_M4_manual_share(make):
    a = make()
    a.api.start_import()
    a.wait()
    assert a.api.share_info()["rows"] and a.api.share_send() == ""
    assert len(a.shared) == 1 and "already shared" in a.api.share_info()["empty"]


# ---- 5 Sync2Stuff ---------------------------------------------------------------------------------

def test_A16_backup_at_app_start(make):
    a = make(sync=True, start=False)
    keep(a, SHARE_LINE)
    a.api = dashboard.Api()
    a.wait()
    assert a.site.has("boulder", "6b101ec7") and sync2stuff.settings()["last"]


def test_A17_backup_after_import(make):
    a = make(sync=True)
    a.wait()
    a.api.start_import()
    a.wait()
    assert a.site.has("boulder", "6b101ec7") and not a.api._sync["error"]


def test_A18_backup_after_edit_save(make):
    a = make(sync=True)
    a.api.start_import()
    a.wait()
    a.attached = False                                   # watch unplugged: saved on this computer
    assert a.api.edit_load_local("6b101ec7") == ""
    s = a.api.edit_session("6b101ec7")
    old = s["boulders"][0]["grade"]
    new = next(g for g in s["grades"] if g != old)
    a.api.edit_do("6b101ec7", "grade", [0, new])
    assert a.api.edit_save() == ""
    a.wait()
    rec = a.site.record("boulder", "6b101ec7")
    assert new in json.dumps(rec) and rec["tries"][0]["grade"] == new


def test_A19_backup_after_toggle_change(make):
    a = make(sync=True, toggles={"heart_rate": True, "location": True}, start=False)
    keep(a, SHARE_LINE)
    a.api = dashboard.Api()
    a.wait()
    assert "heart_rate" in a.site.record("boulder", "6b101ec7")
    assert a.api.sync_set({"heart_rate": False, "location": True}) == ""
    a.wait()
    assert "heart_rate" not in a.site.record("boulder", "6b101ec7")


def test_A20_backup_offline(make):
    """Today's behaviour, for B to decide: a failed backup waits for the next import, edit or app start."""
    a = make(sync=True)
    a.wait()
    a.site.offline = True
    a.api.start_import()
    a.wait()
    assert a.api.state()["sync"]["error"] and a.kept() == ["6b101ec7"]
    a.site.offline = False
    n = len(a.site.calls)
    time.sleep(2.5)
    assert len(a.site.calls) == n                         # no retry on its own
    a.api.sync_now()
    a.wait()
    assert not a.api.state()["sync"]["error"] and a.site.has("boulder", "6b101ec7")


def test_A21_no_backup_with_sync2stuff_off(make):
    a = make()
    a.api.start_import()
    a.wait()
    assert a.site.calls == [] and not a.api.state()["sync"]["on"]


def test_M5_back_up_now(make):
    a = make(sync=True)
    a.wait()
    keep(a, SHARE_LINE)
    a.api.sync_now()
    assert a.api._sync["running"]
    a.wait()
    assert a.site.has("boulder", "6b101ec7")


def test_backup_asked_during_a_backup_goes_round_once_more(make):
    a = make(sync=True)
    a.wait()
    gate, rounds = threading.Event(), []
    with mock.patch.object(sync2stuff, "sync", lambda *x, **k: (rounds.append(1), gate.wait(5))):
        a.api.sync_now()
        time.sleep(0.1)
        for _ in range(3):
            a.api.sync_now()
        gate.set()
        a.wait()
    assert len(rounds) == 2


def test_backup_not_started_by_edit_reading_or_update(make):
    a = make(sync=True)
    a.wait()
    n = len(a.site.calls)
    a.api._run("edit", lambda log: None)
    a.api._run("update", lambda log: None)
    a.wait()
    assert len(a.site.calls) == n


# ---- 6 Project delete, 7 Edit corrections ---------------------------------------------------------

def test_M6_delete_project_in_the_app_reaches_the_web(make):
    a = make(sync=True, start=False)
    keep(a, EDIT_LINE)
    a.api = dashboard.Api()
    a.wait()
    from goupconverter import progress
    pid = progress.projects(progress.load())[0]["id"]
    assert "3,,,2.4" in a.site.record("boulder", "6b3000aa")["source"]["line"]       # the try's project link
    assert a.api.delete_project(pid) is None
    a.wait()
    assert progress.projects(progress.load()) == []
    assert "3,,,2.4" not in a.site.record("boulder", "6b3000aa")["source"]["line"]
    assert len(progress.load()[0]["attempts"]) == len(sessions.parse_line(EDIT_LINE)["attempts"])   # tries stay


def test_M7_A22_delete_project_on_the_web_applied_at_app_start(make):
    from goupconverter import progress
    a = make(sync=True, start=False)
    keep(a, EDIT_LINE)
    a.api = dashboard.Api()
    a.wait()
    a.api = None
    pid = progress.projects(progress.load())[0]["id"]
    a.site.web_delete_project(pid, ["6b3000aa"])                 # M7: deleted on the web
    a.api = dashboard.Api()                                       # A22: the app opens, no click
    a.wait()
    assert progress.projects(progress.load()) == [] and projectdel.load(a.dir)
    assert a.site("GET", "/api/project-deletes", sync2stuff.settings()) == []     # the server forgot it


def test_A23_edit_corrections_used_at_next_import(make):
    a = make(settings={"auto_import": False})
    assert a.api.edit_load() == ""
    a.wait()
    s = a.api.edit_session("6b101ec7")
    old = s["boulders"][0]["grade"]
    new = next(g for g in s["grades"] if g != old)
    a.api.edit_do("6b101ec7", "grade", [0, new])                 # not saved to the watch
    a.api.start_import()
    a.wait()
    rec = json.loads((a.dir / "sessions" / "6b101ec7.json").read_text())
    assert sessions.parse_line(rec["line"])["attempts"][0]["grade"] == new


def test_M8_edit_saved_to_the_watch(make):
    a = make(settings={"auto_import": False})
    a.api.edit_load()
    a.wait()
    s = a.api.edit_session("6b101ec7")
    new = next(g for g in s["grades"] if g != s["boulders"][0]["grade"])
    a.api.edit_do("6b101ec7", "grade", [0, new])
    assert a.api.edit_save() == ""
    a.wait()
    assert "Saved: 1 session(s) changed on the watch" in a.api.edit_list()["status"]
    assert sessions.parse_line(a.watch.waiting())["attempts"][0]["grade"] == new


# ---- 8 Update, W What's new ---------------------------------------------------------------------

def test_A24_A25_update_check_at_start(make):
    a = make(start=False)
    info = {"version": "9.9.9", "url": "", "size": 0, "sha256": "", "page": "https://example.invalid"}
    with mock.patch.object(dashboard.updater, "check", lambda timeout=10: info):
        a.api = dashboard.Api()
        time.sleep(0.2)
    assert a.api.state()["update"] == "9.9.9"                               # the page asks once (page test)

    def offline(timeout=10):
        raise OSError("offline")
    with mock.patch.object(dashboard.updater, "check", offline):
        a.api = dashboard.Api()
        time.sleep(0.2)
    assert a.api.state()["update"] is None                                    # A25: no question, no error


def test_W1_whats_new_once_after_update(make):
    a = make()
    (a.dir / "imported.json").write_text("[]")
    from goupconverter import whatsnew
    f = a.dir / whatsnew.SEEN
    f.write_text("0.4.0")
    with mock.patch.object(dashboard, "__version__", "0.4.1"):
        first, second = a.api.whats_new(), a.api.whats_new()
    assert first and first["version"] == "0.4.1" and second is None


# ---- 9 Dashboard refresh --------------------------------------------------------------------------

def test_A26_stamp_changes_with_an_import(make):
    a = make()
    before = a.api.state()["stamp"]
    a.api.start_import()
    a.wait()
    assert a.api.state()["stamp"] != before                   # the page reloads when the stamp changes


if __name__ == "__main__":
    sys.exit(pytest.main([__file__, "-q"]))
