"""The app's one window: the dashboard (dashboard.html) in a native window (pywebview:
WebKit on macOS, Edge WebView2 on Windows), with everything the converter does: import
from the watch, Edit sessions, Export to CSV/JSON, Show activities folder, Help us with Stuff, updates.

The page calls Api's methods (window.pywebview.api.<name>()) and polls state() about
once a second: the watch on USB, the job running (an import, reading or saving for Edit
sessions, an update) with its log, a newer version, and a stamp that changes when the
imported sessions change. One job uses the watch at a time."""
import datetime
import json
import re
import subprocess
import sys
import threading
import time
from pathlib import Path

from . import __version__, core, edits, export, progress, projectdel, sessions, share, sync2stuff, syncrecord, updater, whatsnew


def grade_names(line, circuits):
    head = line.split("|")[2].split(",") if line.count("|") >= 2 else []
    scale = int(head[15]) if len(head) > 15 and head[15].isdigit() else 0
    return list(sessions.FONT if scale == 0 else sessions.VSCALE if scale == 1 else circuits)


AUTO_RETRY_WAIT = 60      # s: a failed automatic import is tried again after this, the watch still plugged in
AUTO_TRIES = 3            # automatic imports at most for one plug-in (the first one included)

SETTINGS_DEFAULT = {"auto_import": True, "build_fit": True, "send_to_watch": True,
                    "share_sessions": False}      # share: consent, so off until the user turns it on     # Settings page switches, in the data folder (app-settings.json)


def app_settings():
    f = core.data_dir() / "app-settings.json"
    try:
        return dict(SETTINGS_DEFAULT, **json.loads(f.read_text()))
    except (OSError, ValueError):
        return dict(SETTINGS_DEFAULT)


def save_app_settings(d):
    (core.data_dir() / "app-settings.json").write_text(json.dumps(d))


def open_folder(d):
    d.mkdir(parents=True, exist_ok=True)
    subprocess.Popen(["explorer" if sys.platform == "win32" else "open", str(d)])


class Api:
    def __init__(self):
        self._window = None
        self._attached = None                 # a watch on USB (None: can't tell)
        self._job = None                      # {"kind", "lines", "done", "error"}
        self._lock = threading.Lock()
        self._stop = False                    # asks a job waiting for the watch to give up
        self._update_info = None
        self._ed = {"found": [], "circuits": [], "status": "", "loading": False, "local": False}
        self._auto = {"job": None, "tries": 0, "failed": None}   # the automatic import of this plug-in
        threading.Thread(target=self._watch_usb, daemon=True).start()
        threading.Thread(target=self._check_update, daemon=True).start()
        self._sync = {"running": False, "error": None}
        self._sync_later()                    # catch up on anything not backed up yet
        updater.clean_old()

    # ---- background --------------------------------------------------------------------
    def _watch_usb(self):
        while True:
            if not self._busy():
                before, self._attached = self._attached, core.watch_attached()
                # Settings › Import automatically when the watch is connected; also when it was already
                # connected as the app started (before is None then), so that connection isn't missed
                if self._attached is True and before is not True and app_settings().get("auto_import"):
                    self._auto.update(tries=0, failed=None)
                    self._auto_import()
                elif self._attached is True:
                    self._auto_retry()
                elif self._attached is False:
                    self._auto.update(job=None, tries=0, failed=None)      # unplugged: the next plug-in starts afresh
            time.sleep(2)

    def _auto_import(self):
        if self.start_import() == "":
            self._auto["job"], self._auto["tries"] = self._job, self._auto["tries"] + 1

    def _auto_retry(self):
        """A failed automatic import is tried again after AUTO_RETRY_WAIT, AUTO_TRIES times at most, while the
        watch stays plugged in. Not after a manual import, nor after Stop waiting."""
        a, job = self._auto, self._auto["job"]
        if not job or job is not self._job or not job["done"] or not job["error"] or self._stop:
            return
        if a["failed"] is None:
            a["failed"] = time.time()
            wait = "1 minute" if AUTO_RETRY_WAIT == 60 else f"{AUTO_RETRY_WAIT} s"
            job["lines"].append(f"Trying again in {wait} (try {a['tries'] + 1} of {AUTO_TRIES})."
                                if a["tries"] < AUTO_TRIES else
                                f"Stopped after {AUTO_TRIES} tries. Unplug the watch and connect it again, "
                                "or click Import.")
        if a["tries"] < AUTO_TRIES and time.time() - a["failed"] >= AUTO_RETRY_WAIT \
                and app_settings().get("auto_import"):
            a["failed"] = None
            self._auto_import()

    # ---- Settings ----------------------------------------------------------------------
    def settings(self):
        return app_settings()

    def set_setting(self, key, value):
        if key not in SETTINGS_DEFAULT:
            return "Unknown setting"
        save_app_settings(dict(app_settings(), **{key: bool(value)}))
        return ""

    def _check_update(self):
        try:
            self._update_info = updater.check()
        except Exception:
            pass                             # offline or GitHub unreachable: try next start

    def _sync_later(self):
        """Sync2Stuff in the background (network only, never the watch); does nothing while it's off.
        Asked while a sync runs, that sync goes round once more, so nothing new is missed."""
        if not sync2stuff.settings()["on"]:
            return
        with self._lock:
            self._sync["again"] = True
            if self._sync["running"]:
                return
            self._sync["running"] = True

        def go():
            while True:
                with self._lock:
                    if not self._sync.pop("again", False):
                        self._sync["running"] = False
                        return
                try:
                    sync2stuff.sync()
                    self._sync["error"] = None
                except Exception as e:
                    self._sync["error"] = str(e)
        threading.Thread(target=go, daemon=True).start()

    def _busy(self):
        return bool(self._job and not self._job["done"])

    def _run(self, kind, work):
        """Starts work(log) as the one job; False if another job is running."""
        with self._lock:
            if self._busy():
                return False
            self._stop = False
            self._job = {"kind": kind, "lines": [], "done": False, "error": None, "started": time.time()}
        job = self._job

        def go():
            try:
                work(lambda text: job["lines"].append(str(text)))
                if kind in ("import", "save"):
                    self._sync_later()        # Sync2Stuff: back up what was imported or corrected
            except Exception as e:
                job["error"] = str(e)
                job["lines"].append(f"Problem: {e}")
            finally:
                job["done"] = True
        threading.Thread(target=go, daemon=True).start()
        return True

    # ---- what the page polls -----------------------------------------------------------
    def state(self, since=0):
        j = self._job
        job = dict(j, lines=j["lines"][int(since):], total=len(j["lines"])) if j else None
        return {"watch": self._attached, "busy": self._busy(), "job": job, "stamp": self.stamp(),
                "update": self._update_info and self._update_info["version"], "version": __version__,
                "edit": {"status": self._ed["status"], "loading": self._ed["loading"]},
                "sync": {"running": self._sync["running"], "error": self._sync["error"], "on": sync2stuff.settings()["on"]}}

    def whats_new(self):
        return whatsnew.pending(core.data_dir(), __version__)

    def stamp(self):
        """Changes whenever sessions are imported or corrected."""
        state = core.data_dir()
        files = list((state / "sessions").glob("*.json")) if (state / "sessions").exists() else []
        return f"{len(files)}:{max((f.stat().st_mtime for f in files), default=0)}"

    def data(self, i, start=None, end=None, sport="all"):
        return progress.dashboard_data(int(i), start=start, end=end,
                                       sport=sport if sport in progress.SPORTS + ("all",) else "all")

    def session(self, sid):
        """One session's own summary (an activity picked in the list), or None."""
        all_s = progress.load(sport="all")
        s = next((x for x in all_s if x["id"] == sid), None)
        if not s:
            return None
        d = progress.session_detail(s, progress.max_hr(all_s))
        try:
            d["sent"] = json.loads((core.data_dir() / "sessions" / f"{sid}.json").read_text()).get("sent", True)
        except (OSError, ValueError):
            d["sent"] = True
        return d

    def project(self, pid):
        """One project's own page (a project card clicked), or None."""
        all_s = progress.load(sport="all")
        return progress.project_detail(all_s, pid, progress.max_hr(all_s))

    def delete_project(self, pid):
        """Deletes a project (its page › Delete): its tries stay, as ordinary boulders (projectdel.py);
        Sync2Stuff takes it to the web. Returns an error text, or None."""
        all_s = progress.load(sport="all")
        d = progress.project_detail(all_s, pid)
        if not d:
            return "This project no longer exists."
        projectdel.add(core.data_dir(), pid, [x["session"] for x in d["days"]])
        self._sync_later()
        return None

    def send_to_watch(self, sid):
        """Send to watch: one session's activity file built and copied to the watch."""
        if self._attached is False:
            return "No watch connected: connect it by USB first."

        def work(log):
            watch = None
            try:
                log("Connecting to the watch...")
                watch = core.open_watch(log=log, stop=lambda: self._stop)
                core.send_to_watch(watch, sid, log)
            finally:
                if watch:
                    watch.close()
        return "" if self._run("import", work) else "The watch is busy: wait for the current job to finish."

    def sports(self):
        """The sports with imported sessions (JustGoUp "boulder", JustGoHigher "climb"): a tab each."""
        return progress.sports_with_data()

    # ---- import ------------------------------------------------------------------------
    def start_import(self):
        if self._attached is False:
            return "No watch connected: connect it by USB first."

        def work(log):
            watch = None
            try:
                log("Connecting to the watch...")
                watch = core.open_watch(log=log, stop=lambda: self._stop)
                st = app_settings()
                lines = []
                core.run(watch, log=lambda t: (lines.append(str(t)), log(t)),
                         fit=st["build_fit"], send=st["build_fit"] and st["send_to_watch"])
                new = sum(int(m) for m in re.findall(r"session\(s\) on the watch, (\d+) new", "\n".join(lines)))
                if not new:
                    log("No new sessions on the watch.")
                elif st["share_sessions"]:            # Settings › Share anonymised sessions automatically
                    r = self.share_send()
                    log(r or "Help us with Stuff: the new sessions were shared, anonymised. Thank you!")
            finally:
                if watch:
                    watch.close()
        return "" if self._run("import", work) else "The watch is busy: wait for the current job to finish."

    def cancel_wait(self):
        """Stops a job that is still waiting for the watch (nothing has been read or written)."""
        self._stop = True

    # ---- Edit sessions -----------------------------------------------------------------
    def edit_load(self):
        if self._attached is False:
            return "No watch connected: connect it by USB first."
        self._ed.update(found=[], loading=True, local=False, status="Reading the sessions on the watch...")

        def work(log):
            watch = None
            try:
                watch = core.open_watch(log=lambda t: (log(t), self._ed.update(status=t)), stop=lambda: self._stop)
                self._read_found(watch)
            except Exception as e:
                self._ed["status"] = f"Couldn't read the watch: {e}"
                raise
            finally:
                self._ed["loading"] = False
                if watch:
                    watch.close()
        if not self._run("edit", work):
            self._ed["loading"] = False
            return "The watch is busy: wait for the current job to finish."
        return ""

    def edit_load_local(self, sid):
        """An imported session (no longer on the watch), corrected on this computer: the
        dashboard, Export and sharing use the corrected version; Garmin Connect keeps the
        activity it already has."""
        f = core.data_dir() / "sessions" / f"{sid}.json"
        rec = json.loads(f.read_text())
        if sessions.sport_of(rec["line"]) != "boulder":
            return "JustGoHigher sessions can't be edited yet."
        s = sessions.parse_line(rec["line"], rec.get("circuits"))
        s["watch_line"] = rec["line"]
        self._ed.update(found=[s], circuits=rec.get("circuits") or [], loading=False, local=True,
                        status="An imported session: Save keeps your corrections on this computer and rebuilds its "
                               "activity file. If the watch hasn't synced it yet, connect the watch first: "
                               "Save then corrects it there too, before it goes to Garmin Connect.")
        return ""

    def _save_local(self):
        """Keeps the corrections on this computer and builds the activity file again; with
        the watch connected, the file still waiting on it for the next sync is replaced too."""
        state = core.data_dir()
        changed = []
        for s in self._ed["found"]:
            want = edits.current(state, s["watch_line"])
            if want == s["watch_line"]:
                continue
            f = state / "sessions" / f"{s['id']}.json"
            rec = json.loads(f.read_text())
            rec["line"] = want
            f.write_text(json.dumps(rec))
            edits.mark_saved(state, s["watch_line"], want)
            s["watch_line"] = want
            changed.append((want, rec.get("circuits")))
        if not changed:
            self._ed["status"] = "Nothing to save."
            return ""
        self._sync_later()
        if not core.watch_attached():
            for line, circuits in changed:
                core.rebuild_activity(line, circuits)
            self._ed["status"] = ("Saved on this computer, with its activity file. Connect the watch and save again "
                                 "to correct the file waiting on the watch, if it hasn't synced yet.")
            return ""

        def work(log):
            watch = None
            try:
                watch = core.open_watch(log=log, stop=lambda: self._stop)
                where = [core.rebuild_activity(line, circuits, watch, log) for line, circuits in changed]
                self._ed["status"] = ("Saved on this computer and on the watch: Garmin Connect gets the corrected "
                                     "activity at the next sync (if the watch already synced it, Connect keeps "
                                     "the earlier one)." if "watch" in where else
                                     "Saved on this computer, with its activity file. The watch doesn't have this "
                                     "activity file any more, so Garmin Connect keeps the activity it has.")
            except Exception as e:
                self._ed["status"] = f"Saved on this computer. {str(e).rstrip('.')}."
                raise
            finally:
                if watch:
                    watch.close()
        if not self._run("save", work):
            for line, circuits in changed:
                core.rebuild_activity(line, circuits)
            self._ed["status"] = "Saved on this computer. The watch is busy: save again later to correct its copy."
        return ""

    def _read_found(self, watch):
        _, settings = core.read_watch(watch)
        done = core.imported_ids()
        self._ed["found"] = [s for s in core.sessions_in(settings) if s["id"] not in done]
        self._ed["circuits"] = core.circuits_of(settings)
        n = len(self._ed["found"])
        self._ed["status"] = (f"{n} session(s) waiting on the watch." if n else
                             "No sessions waiting on the watch: there is nothing to edit.")

    def _watch_line(self, sid):
        return next(s["watch_line"] for s in self._ed["found"] if s["id"] == sid)

    def edit_list(self):
        state = core.data_dir()
        out = []
        for s in self._ed["found"]:
            t = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc)
            out.append({"id": s["id"], "date": f"{t:%a %d %b %H:%M}", "place": s["place"] or "no place",
                        "tries": len(s["attempts"]),
                        "mark": "changed, not saved" if edits.unsaved(state, s["watch_line"]) else
                                "edited, saved" if edits.edited(state, s["id"]) else ""})
        return {"sessions": out, "status": self._ed["status"], "loading": self._ed["loading"],
                "local": self._ed.get("local", False),
                "unsaved": any(x["mark"] == "changed, not saved" for x in out)}

    def edit_session(self, sid):
        state, raw = core.data_dir(), self._watch_line(sid)
        s = sessions.parse_line(edits.current(state, raw), self._ed["circuits"])
        _, fields = edits.split(s["line"])
        att, boulders = s["attempts"], []
        for pos, (_, idx) in enumerate(edits.boulders(fields)):
            proj = att[idx[0]]["project"]
            boulders.append({"pos": pos, "grade": att[idx[0]]["grade"], "project": proj and proj["colour"],
                             "project_id": proj and proj["id"],
                             "sent": any(att[i]["result"] != "Fell" for i in idx),
                             "tries": [{"i": i, "result": att[i]["result"], "ended": att[i]["ended_by"],
                                        "climb": round(att[i]["climb_ms"] / 1000)} for i in idx]})
        return {"id": sid, "boulders": boulders, "grades": grade_names(s["line"], self._ed["circuits"]),
                "projects": self._projects_at(s), "colours": sessions.PROJECT_COLOURS,
                "edited": edits.edited(state, sid), "unsaved": edits.unsaved(state, raw)}

    def _others(self, s):
        """The imported sessions at s's place, without s itself, then s as edited."""
        return [o for o in progress.load() if o["place"] == s["place"] and o["id"] != s["id"]] + [s]

    def _projects_at(self, s):
        """The projects at the session's place (this session's included), to add a boulder
        to: id, colour, latest grade, tries."""
        found = {}
        for o in self._others(s):
            for a in o["attempts"]:
                p = a.get("project")
                if p:
                    e = found.setdefault(p["id"], {"id": p["id"], "colour": p["colour"], "tries": 0})
                    e["grade"], e["tries"] = a["grade"], e["tries"] + 1
        return sorted(found.values(), key=lambda e: e["id"])

    def edit_do(self, sid, action, args):
        """action: grade (boulder position, grade name), sent / fell / delete (try indexes),
        merge (first and last boulder position), split (try index), project (boulder position,
        then "new" and a colour, a project's id, or "" for not a project), undo, reset."""
        state, raw = core.data_dir(), self._watch_line(sid)
        try:
            if action == "undo":
                edits.undo(state, sid)
            elif action == "reset":
                edits.reset(state, sid)
            elif action == "grade":
                names = grade_names(edits.current(state, raw), self._ed["circuits"])
                edits.apply(state, raw, edits.set_grade, int(args[0]), names.index(args[1]))
            elif action in ("sent", "fell"):
                edits.apply(state, raw, edits.set_result, [int(i) for i in args], action == "sent")
            elif action == "delete":
                edits.apply(state, raw, edits.delete, [int(i) for i in args])
            elif action == "merge":
                edits.apply(state, raw, edits.merge, int(args[0]), int(args[1]))
            elif action == "split":
                edits.apply(state, raw, edits.split_boulder, int(args[0]))
            elif action == "project":                   # boulder position, then "new", an id or "" (not a project)
                s = sessions.parse_line(edits.current(state, raw), self._ed["circuits"])
                pos, pick = int(args[0]), str(args[1])
                if pick == "new":
                    colour = sessions.PROJECT_COLOURS.index(args[2])
                    value = f"{edits.new_project_id(self._others(s), s['place'])}.{colour}"
                elif pick:                              # one of the place's projects: its grade too, as on the watch
                    p = next(p for p in self._projects_at(s) if p["id"] == int(pick))
                    value = f"{p['id']}.{sessions.PROJECT_COLOURS.index(p['colour'])}"
                    names = grade_names(s["line"], self._ed["circuits"])
                    if p["grade"] in names:
                        g = names.index(p["grade"])
                        edits.apply(state, raw, lambda at: edits.set_grade(edits.set_project(at, pos, value), pos, g))
                        return self.edit_session(sid)
                else:
                    value = ""
                edits.apply(state, raw, edits.set_project, pos, value)
        except ValueError as e:
            return {"error": str(e)[:1].upper() + str(e)[1:] + "."}
        return self.edit_session(sid)

    def edit_save(self):
        if self._ed.get("local"):
            return self._save_local()

        def work(log):
            watch = None
            try:
                watch = core.open_watch(log=log, stop=lambda: self._stop)
                n = core.save_edits(watch, log=log)
                self._read_found(watch)
                self._ed["status"] = (f"Saved: {n} session(s) changed on the watch." if n
                                     else "The watch already has all your changes.")
            except Exception as e:
                self._ed["status"] = (f"Couldn't save to the watch: {str(e).rstrip('.')}. Your changes are still "
                                     "kept on this computer and used at the next import.")
                raise
            finally:
                if watch:
                    watch.close()
        return "" if self._run("save", work) else "The watch is busy: wait for the current job to finish."

    # ---- the other actions -------------------------------------------------------------
    def show_activities(self):
        open_folder(core.data_dir() / "activities")

    def export(self):
        paths = export.write(core.data_dir())
        if not paths:
            kept = core.data_dir() / "sessions"
            return ("Nothing new to export: every imported session is already in an earlier export."
                    if kept.exists() and any(kept.glob("*.json"))
                    else "Nothing to export yet: import sessions from the watch first.")
        open_folder(paths[0].parent)
        return (f"Exported {paths[2]} new session(s): {paths[0].name} (one row per attempt) "
                f"and {paths[1].name}.")

    def share_info(self):
        records = core.unshared()
        if not records:
            kept = core.data_dir() / "sessions"
            return {"empty": "All imported sessions are already shared. New ones can be shared after their import."
                    if kept.exists() and any(kept.glob("*.json")) else
                    "Nothing to share yet. A session can be shared once its import has finished, "
                    "with the activity copied to the watch."}
        rows = []
        for r in records:
            a = share.anonymise(r["session"])
            codes = [e[1] for e in a["events"]]
            logged = bool(codes)              # sessions from before JustGoUp 1.0.2 have no event log
            rows.append({"family": r["family"], "minutes": a["minutes"], "attempts": len(a["attempts"]),
                         "auto": sum(1 for x in a["attempts"] if x[2] == "landing"),
                         "false": codes.count("K") if logged else None, "caught": codes.count("I") if logged else None})
        head, rest = share.NEVER.split("DO NOT", 1)
        return {"fields": [list(f) for f in share.FIELDS], "never": [head, "DO NOT", rest], "rows": rows,
                "raw": "\n\n".join(json.dumps(s, ensure_ascii=False, indent=1)
                                   for s in share.build(records, __version__))}

    def share_send(self):
        records = core.unshared()
        if not records:
            return ""
        try:
            for s in share.build(records, __version__):
                share.send(s)
        except Exception as e:
            return f"Sending failed: {e}. Nothing is marked as shared; try again later."
        core.mark_shared([r["id"] for r in records])
        return ""

    # ---- Sync2Stuff ---------------------------------------------------------------------
    TOGGLE_TEXT = {
        "heart_rate": "During the session, average and maximum, recovery after each try, calories.",
        "body_battery": "At the start and end of the session.",
        "stress": "At the start and end of the session.",
        "location": "GPS position, and the gym or place name it gives.",
        "atmospheric": "Weather (outside temperature, humidity) and the air pressure during each try.",
        "skin_temp": "Your wrist temperature during the session.",
    }

    def sync_info(self):
        s = sync2stuff.settings()
        return {"on": s["on"], "account": bool(s.get("sync_id")), "last": s.get("last"), "count": s.get("count"),
                "error": self._sync["error"] or s.get("error"), "running": self._sync["running"],
                "code": sync2stuff.show_code(s.get("recovery")),
                "toggles": [{"key": k, "name": n, "text": self.TOGGLE_TEXT[k], "on": s["share"][k]}
                            for k, n in syncrecord.TOGGLES.items()]}

    def _sync_do(self, f, *args):
        try:
            f(*args)
        except sync2stuff.SyncError as e:
            return f"{str(e)[:1].upper()}{str(e)[1:]}. Nothing changed; try again later."
        self._sync_later()
        return ""

    def sync_turn_on(self, share):
        return self._sync_do(sync2stuff.turn_on, share)

    def sync_set(self, share):
        return self._sync_do(sync2stuff.set_share, share)

    def sync_turn_off(self):
        sync2stuff.turn_off()
        return ""

    def sync_delete(self):
        return self._sync_do(sync2stuff.delete_all)

    def sync_now(self):
        self._sync_later()

    # ---- recovery code: a new computer or a fresh install gets the backup back ----
    def sync_recovery_code(self):
        try:
            return {"code": sync2stuff.show_code(sync2stuff.recovery_code())}
        except sync2stuff.SyncError as e:
            return {"error": f"{str(e)[:1].upper()}{str(e)[1:]}. Try again later."}

    def sync_copy_code(self):
        import subprocess
        code = sync2stuff.show_code(sync2stuff.settings().get("recovery"))
        try:
            subprocess.run(["clip"] if sys.platform == "win32" else ["pbcopy"], input=code.encode(), check=True)
        except (OSError, subprocess.CalledProcessError):
            return "Couldn't copy it: write it down instead."
        return "Copied. Paste it somewhere safe that isn't this computer, like a password manager or a note on your phone."

    def sync_save_code(self):
        code = sync2stuff.show_code(sync2stuff.settings().get("recovery"))
        folder = next((p for p in (Path.home() / "Desktop", Path.home()) if p.is_dir()), Path.home())
        f = folder / "JustDashboards recovery code.txt"
        f.write_text(f"JustDashboards: Sync2Stuff recovery code\n\n{code}\n\n"
                     "On a new computer or after reinstalling: open JustDashboards, click Sync2Stuff, and type this\n"
                     "code under Recovery code, then click Restore my backup. Anyone with this code can see and change\nyour backup.\n")
        return f"Saved as {f}. Move it somewhere safe that isn't this computer (a USB stick, your email, a password manager)."

    def sync_recover(self, code):
        try:
            sync2stuff.recover(code)
            got, old = sync2stuff.restore()
        except sync2stuff.SyncError as e:
            return {"error": f"{str(e)[:1].upper()}{str(e)[1:]}."}
        self._sync_later()
        return {"restored": got, "old": old, "code": sync2stuff.show_code(sync2stuff.settings().get("recovery"))}

    def sync_open_web(self):
        import webbrowser
        try:
            webbrowser.open(sync2stuff.login_url())
        except sync2stuff.SyncError as e:
            return f"{str(e)[:1].upper()}{str(e)[1:]}."
        return ""

    def sync_chip(self):
        """The header's Sync2Stuff chip: off (or not set up) -> {"setup": True}, Settings opens at Sync2Stuff;
        on -> the web dashboards open, or {"offline": True} when JustDoStuff.eu can't be reached."""
        s = sync2stuff.settings()
        if not s["on"] or not s.get("sync_id"):
            return {"setup": True}
        import webbrowser
        try:
            webbrowser.open(sync2stuff.login_url())
        except sync2stuff.SyncError as e:
            return {"offline": True} if e.status is None else {"error": f"{str(e)[:1].upper()}{str(e)[1:]}."}
        return {}

    def send_idea(self):
        import webbrowser
        webbrowser.open(sync2stuff.SITE + "/idea/?app=justdashboards")    # the idea form, about this app

    def open_site(self):
        import webbrowser
        webbrowser.open(sync2stuff.SITE)

    def open_privacy(self):
        import webbrowser
        webbrowser.open(sync2stuff.SITE + "/privacy.html")

    # ---- updates -----------------------------------------------------------------------
    def update_question(self):
        info = self._update_info
        plan = updater.plan()
        if not plan:
            return {"can": False, "text": f"Version {info['version']} is available. This copy can't update itself "
                                          "(it isn't the packaged app). Open the download page?"}
        target, how = plan
        extra = {"admin": " macOS asks for an administrator password to replace it.",
                 "new": f" It goes to {target.parent}, as this copy's folder can't be changed."}.get(how, "")
        return {"can": True, "text": f"Update to version {info['version']}?{extra} The app restarts when it's done."}

    def open_download_page(self):
        import webbrowser
        webbrowser.open(self._update_info["page"])

    def start_update(self):
        info, plan = self._update_info, updater.plan()

        def work(log):
            try:
                log(f"Downloading version {info['version']}...")
                new = updater.download(info, log=log)
                log("Installing...")
                target = updater.install_planned(new, *plan)
                log(f"Done ({target}). Restarting...")
                updater.launch(target)
                time.sleep(1)
                self._window.destroy()
            except Exception as e:
                raise RuntimeError(f"Update failed ({e}). This version keeps working; "
                                   f"the new one is also at {info['page']}")
        return "" if self._run("update", work) else "The watch is busy: wait for the current job to finish."


def main():
    import webview
    html = (Path(__file__).with_name("dashboard.html")).read_text(encoding="utf-8")
    api = Api()
    api._window = webview.create_window(f"JustDashboards {__version__}", html=html, js_api=api,
                                       width=1180, height=900, min_size=(900, 640))
    webview.start()
