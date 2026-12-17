"""Import the sessions JustGoUp kept on the watch: build each as a Garmin activity
with one route per boulder, copy it into GARMIN/Activity (the watch uploads it
to Garmin Connect at its next sync), then remove imported sessions from the
watch's JustGoUp settings."""
import json
import time
import os
import sys
from pathlib import Path

from . import edits, routes, sessions, share

ACTIVITY = "/GARMIN/Activity"
SETTINGS = "/GARMIN/Apps/SETTINGS"


def data_dir():
    if os.environ.get("GOUP_DATA_DIR"):            # tests and previews
        d = Path(os.environ["GOUP_DATA_DIR"])
        d.mkdir(parents=True, exist_ok=True)
        return d
    if sys.platform == "win32":
        base = Path(os.environ.get("APPDATA", Path.home()))
    elif sys.platform == "darwin":
        base = Path.home() / "Library" / "Application Support"
    else:
        base = Path(os.environ.get("XDG_DATA_HOME", Path.home() / ".local" / "share"))
    d = base / "GoUp Converter"                 # the data folder keeps its name since the rename to JustDashboards
    d.mkdir(parents=True, exist_ok=True)
    return d


def open_watch(log=print, stop=None):
    """The connected watch; waits up to 30 s for it. stop: returns True to give up waiting."""
    if sys.platform == "win32":
        from .watch_win import Watch
    else:
        from .watch_mac import Watch
    return Watch(log=log, stop=stop)


GARMIN_USB = 0x091E                                 # Garmin's USB vendor number


def watch_attached():
    """Whether a Garmin device is plugged in by USB (from the system's device list;
    the watch itself isn't opened). None when this can't be told."""
    try:
        if sys.platform == "darwin":
            import re
            import subprocess
            out = subprocess.run(["ioreg", "-r", "-c", "IOUSBHostDevice", "-l", "-w0"], capture_output=True,
                                 text=True, timeout=5).stdout
            return any(int(v, 0) == GARMIN_USB for v in re.findall(r'"idVendor" = (0x[0-9a-fA-F]+|\d+)', out))
        if sys.platform == "win32":
            import pythoncom
            import win32com.client
            pythoncom.CoInitialize()
            wmi = win32com.client.GetObject("winmgmts:")
            found = wmi.ExecQuery("SELECT DeviceID FROM Win32_PnPEntity WHERE DeviceID LIKE 'USB\\\\VID_091E%'")
            return len(found) > 0
    except Exception:
        pass
    return None


def took(t0):
    """' (took 45 s)' for steps longer than a few seconds; slow watches copy at a few KB/s."""
    s = time.time() - t0
    return "" if s < 3 else f" (took {s:.0f} s)" if s < 90 else f" (took {s / 60:.1f} min)"


APPS = {"boulder": "JustGoUp", "climb": "JustGoHigher"}


def find_settings(watch, log=lambda *_: None, sport="boulder"):
    """(file name, settings) of JustGoUp's (or, with sport "climb", JustGoHigher's) settings file on the watch."""
    key = sessions.keys_for(sport)[0]
    for name, size in watch.list(SETTINGS):
        if not name.upper().endswith(".SET"):        # size not checked: Windows may report 0
            continue
        log(f"Reading file {name}...")
        try:
            d = sessions.parse_set(watch.read(f"{SETTINGS}/{name}"))
        except ValueError:
            continue
        if isinstance(d, dict) and key in d:
            return name, d
    return None, None


def identity(watch, log=lambda *_: None):
    """The watch's (manufacturer, product, serial) from its newest activity file."""
    for name, size in sorted(watch.list(ACTIVITY), reverse=True):
        if name.lower().endswith(".fit"):
            log(f"Reading the watch's details from {name}...")
            ident = sessions.watch_identity(watch.read(f"{ACTIVITY}/{name}"))
            if ident:
                return ident
    return None


def circuits_of(settings):
    return [c.strip() for c in (settings.get("circuitColours") or "").split(",") if c.strip()]


def sessions_in(settings, log=lambda *_: None, edited=True, sport="boulder"):
    """The sessions in JustGoUp's (sport "climb": JustGoHigher's) settings, oldest first; with edited,
    as corrected in Edit sessions (the watch's own data is never changed)."""
    circuits = circuits_of(settings)
    lines = [ln for k in sessions.keys_for(sport) for ln in (settings.get(k) or "").split("\n") if ln]
    joined, orphans = sessions.join_pieces(lines)
    found = []
    for ln, complete in joined:
        try:
            s = sessions.parse_line(edits.current(data_dir(), ln) if edited else ln, circuits)
        except (ValueError, IndexError, KeyError) as e:
            log(f"Skipped a session this version can't read ({str(e)[:60]}). It stays on the watch; "
                "a newer JustDashboards may read it.")
            continue
        s["complete"] = complete
        s["watch_line"] = ln
        found.append(s)
    return sorted(found, key=lambda s: s["start"])


def read_watch(watch, log=lambda *_: None):
    """(settings file name, settings) of JustGoUp on the watch; RuntimeError if missing."""
    set_name, settings = find_settings(watch, log)
    if settings is None:
        try:
            model = watch.model()
        except Exception:
            model = ""
        try:
            seen = [n for n, _ in watch.list(SETTINGS) if n.upper().endswith(".SET")]
        except Exception as e:
            seen = [f"(could not open {SETTINGS}: {e})"]
        raise RuntimeError("Neither JustGoUp nor JustGoHigher was found on the watch, or it is too old (Save to › MyStuff "
                           "needs JustGoUp 1.0 or newer). Open the app on the watch once, then try again. "
                           f"Watch: {model or 'unknown'}; settings files: {', '.join(seen) or 'none'}.")
    return set_name, settings


def read_apps(watch, log=lambda *_: None):
    """[(sport, settings file name, settings)] of JustGoUp and JustGoHigher, whichever are on the
    watch; RuntimeError (as read_watch) if neither is."""
    found = []
    for sport in APPS:
        name, settings = find_settings(watch, log, sport)
        if settings is not None:
            found.append((sport, name, settings))
    if not found:
        read_watch(watch, log)                       # raises with what was seen on the watch
    return found


def imported_ids(state=None):
    f = (state or data_dir()) / "imported.json"
    return set(json.loads(f.read_text())) if f.exists() else set()


def run(watch, log=print, dry_run=False, out_dir=None, fit=True, send=True):
    """Returns the number of activities added to the watch. fit False (Settings › Build activity files off):
    the sessions only come into Dashboards; no activity file is built or copied. send False (Settings ›
    Send to the watch automatically off): the file is built and kept on this computer, not copied.
    A session's Send to watch does both later."""
    state = data_dir()
    out_dir = Path(out_dir) if out_dir else state / "activities"
    out_dir.mkdir(parents=True, exist_ok=True)
    imported_file = state / "imported.json"
    done = set(json.loads(imported_file.read_text())) if imported_file.exists() else set()

    try:
        model = watch.model()
    except Exception:
        model = ""
    log(f"Connected{': ' + model if model else ''}. Looking for JustGoUp's and JustGoHigher's sessions...")
    t0 = time.time()
    apps = read_apps(watch, log)
    added = 0
    for sport, set_name, settings in apps:
        added += run_app(watch, sport, set_name, settings, model, done, state, out_dir, log, dry_run, t0, fit, send)
        t0 = time.time()
    if added:
        log("Done. Unplug the watch and sync it: the new activities go on to its app.")
    return added


def run_app(watch, sport, set_name, settings, model, done, state, out_dir, log, dry_run, t0, fit=True, send=True):
    """Imports one app's new sessions (sport "boulder": JustGoUp, "climb": JustGoHigher)."""
    imported_file = state / "imported.json"
    app = APPS[sport]
    found = sessions_in(settings, log, sport=sport)
    new = [s for s in found if s["id"] not in done]
    log(f"{app}: {len(found)} session(s) on the watch, {len(new)} new.{took(t0)}")

    added = 0
    if new:
        ident = identity(watch, log)
        on_watch = {n for n, _ in watch.list(ACTIVITY)}
        for i, s in enumerate(new, 1):
            name = sessions.local_name(s)
            if not fit:                        # into Dashboards only: no activity file for Garmin Connect
                if dry_run:
                    continue
                done.add(s["id"])
                imported_file.write_text(json.dumps(sorted(done)))
                keep_session(state, s, model, settings, sport, fit=False, sent=False)
                log(f"{name[:16].replace('-', ' ', 2)}: in Dashboards, no activity file (Send to watch makes one).")
                continue
            log(f"{app} session {i} of {len(new)}: building the activity...")
            try:
                data, rows = convert(s, ident)
            except Exception as e:                                    # keep it on the watch
                log(f"{name}: could not be converted ({e}); it stays on the watch.")
                continue
            (out_dir / name).write_bytes(data)
            (out_dir / name).with_suffix(".txt").write_text(sessions.timeline(s))   # what happened, step by step
            sent = sum(1 for r in rows if r["completed"])
            if not s.get("complete", True):
                log(f"{name}: part of this session's data was lost on the watch (it was very long, or "
                    "newer sessions filled the space); the rest is imported.")
            if s["line"] != s["watch_line"]:
                log(f"{name[:16].replace('-', ' ', 2)}: with your corrections from Edit sessions.")
            log(f"{name[:16].replace('-', ' ', 2)}: {len(s['attempts'])} {'climbs' if sport == 'climb' else 'attempts'}, "
                f"{len(rows)} routes, {sent} completed")
            log("Saved on this computer (Show activities folder).")
            if dry_run:
                continue
            if not send:                       # built, kept on this computer; Send to watch copies it later
                done.add(s["id"])
                imported_file.write_text(json.dumps(sorted(done)))
                keep_session(state, s, model, settings, sport, fit=True, sent=False)
                continue
            try:
                if name not in on_watch:
                    log(f"Copying {name} ({len(data) // 1024} KB) to the watch. This can take a few minutes...")
                    t0 = time.time()
                    watch.write(ACTIVITY, name, data)
                    log(f"Copied.{took(t0)}")
                    added += 1
                else:
                    log(f"{name} is already on the watch.")
                log("Checking the copy on the watch (reading it back)...")
                t0 = time.time()
                ok = on_watch_ok(watch, name, data)
                if ok:
                    log(f"The copy on the watch is correct.{took(t0)}")
            except Exception as e:
                ok = False
                log(f"{name}: copying to the watch failed ({e}).")
            if not ok:
                # only a file that is on the watch, exactly as built, lets the session go
                log(f"{name}: not confirmed on the watch; the session stays there for the next import.")
                continue
            done.add(s["id"])
            imported_file.write_text(json.dumps(sorted(done)))
            keep_session(state, s, model, settings, sport, fit=True, sent=True)

    if not dry_run:
        n = clear_imported(watch, set_name, settings, done, state, log, sport)
        if n:
            log(f"Removed {n} imported {app} session(s) from the watch.")
    return added


def keep_session(state, s, model, settings, sport, fit, sent):
    """The imported session, kept for the dashboards (and Help make it better, only if the user chooses).
    fit: its activity file was built; sent: copied to the watch (False: Send to watch can do it)."""
    keep = state / "sessions"
    keep.mkdir(exist_ok=True)
    (keep / f"{s['id']}.json").write_text(json.dumps({"line": s["line"], "family": share.family(model),
                                                      "circuits": circuits_of(settings), "sport": sport, "fit": fit, "sent": sent}))


def send_to_watch(watch, sid, log=lambda *_: None):
    """One imported session not on the watch yet: build its activity file and copy it to the watch, which
    passes it on at its next sync. Returns the file name; RuntimeError if the copy isn't confirmed."""
    state = data_dir()
    f = state / "sessions" / f"{sid}.json"
    rec = json.loads(f.read_text())
    s = sessions.parse_line(rec["line"], rec.get("circuits"))
    name = sessions.local_name(s)
    log("Building the activity file...")
    data, _ = convert(s, identity(watch, log))
    out = state / "activities"
    out.mkdir(parents=True, exist_ok=True)
    (out / name).write_bytes(data)
    (out / name).with_suffix(".txt").write_text(sessions.timeline(s))
    if not any(n == name for n, _ in watch.list(ACTIVITY)):
        log(f"Copying {name} ({len(data) // 1024} KB) to the watch...")
        watch.write(ACTIVITY, name, data)
    if not on_watch_ok(watch, name, data):
        raise RuntimeError(f"{name} is not confirmed on the watch; try again.")
    rec["fit"] = rec["sent"] = True
    f.write_text(json.dumps(rec))
    log(f"Done. {name} is on the watch: it goes on at the watch's next sync.")
    return name


def convert(s, ident=None):
    """(activity file bytes, route rows) of a parsed session, JustGoUp's or JustGoHigher's."""
    if s.get("sport") == "climb":
        return routes.convert(sessions.build_rope(s, ident), rope_scale=s["rope_scale"])
    return routes.convert(sessions.build(s, ident), boulders=[a["problem"] for a in s["attempts"]])


def on_watch_ok(watch, name, data):
    """The activity file is in GARMIN/Activity and reads back byte for byte."""
    if not any(n == name and size in (len(data), 0) for n, size in watch.list(ACTIVITY)):   # 0: size unknown
        return False
    return watch.read(f"{ACTIVITY}/{name}") == data


def clear_imported(watch, set_name, settings, done, state, log=lambda *_: None, sport="boulder"):
    """Removes imported sessions from JustGoUp's (or JustGoHigher's) settings file, so the watch counts
    only the ones still waiting. The written file is read back and compared; on
    any difference the original is put back."""
    new = dict(settings)
    removed, changed = 0, False
    keys = sessions.keys_for(sport)
    heads = {ln.split("|")[1] for k in keys for ln in (settings.get(k) or "").split("\n")
             if ln.startswith(("V1|", "R1|")) and ln.count("|") >= 1}
    for k in keys:
        lines = [ln for ln in (settings.get(k) or "").split("\n") if ln]
        # imported sessions go, with their pieces; so do pieces whose session was overwritten
        keep = [ln for ln in lines if ln.split("|")[1] not in done
                and (sessions.piece_owner(ln) is None or sessions.piece_owner(ln) in heads)]
        if len(keep) != len(lines):
            new[k] = "\n".join(keep)
            changed = True
            removed += sum(1 for ln in lines if ln not in keep and sessions.piece_owner(ln) is None)
    if not changed:
        return 0
    log(f"Removing {removed} imported session(s) from the watch's settings file..." if removed
        else "Removing leftover pieces of overwritten sessions from the watch's settings file...")
    write_settings(watch, set_name, new, state, log)
    return removed


def write_settings(watch, set_name, new, state, log=lambda *_: None):
    """Replaces JustGoUp's settings file on the watch with new. The file is backed up on
    this computer first and read back after writing; on any difference the original
    is put back (RuntimeError)."""
    data = sessions.write_set(new)
    if sessions.parse_set(data) != new:
        raise RuntimeError("Settings file check failed; nothing was changed on the watch.")
    path = f"{SETTINGS}/{set_name}"
    t0 = time.time()
    original = watch.read(path)
    backup = state / "backups"
    backup.mkdir(exist_ok=True)
    (backup / time.strftime(f"%Y-%m-%d-%H%M%S-{set_name}")).write_bytes(original)   # every session, kept on the computer
    log(f"Backup of the settings file saved on this computer.{took(t0)}")
    try:
        log("Replacing the settings file on the watch...")
        t0 = time.time()
        watch.delete(path)               # MTP can't overwrite: delete, then write
        watch.write(SETTINGS, set_name, data)
        log(f"Checking the new settings file...{took(t0)}")
        if watch.read(path) == data:
            return
        problem = "the watch did not keep the new settings file"
    except Exception as e:
        problem = f"writing the new settings file failed ({e})"
    # put the original back, so no waiting session is lost
    log(f"Problem: {problem}. Putting the original settings file back...")
    try:
        if any(n == set_name for n, _ in watch.list(SETTINGS)):
            watch.delete(path)
        watch.write(SETTINGS, set_name, original)
        restored = watch.read(path) == original
    except Exception:
        restored = False
    if restored:
        raise RuntimeError(f"{problem}; the original was put back, nothing was lost.")
    raise RuntimeError(f"{problem}, and putting the original back failed too. A copy is in {backup}: "
                       "copy it to GARMIN/Apps/SETTINGS on the watch before using JustGoUp.")


def save_edits(watch, log=lambda *_: None):
    """Writes the corrections made in Edit sessions into JustGoUp's settings file on
    the watch. Returns the number of sessions changed there."""
    state = data_dir()
    set_name, settings = read_watch(watch, log)
    lines = [ln for k in sessions.KEYS for ln in (settings.get(k) or "").split("\n") if ln]
    new, changed = dict(settings), []
    for ln, _ in sessions.join_pieces(lines)[0]:
        want = edits.current(state, ln)
        if want != ln:
            new = sessions.replace_line(new, ln.split("|")[1], want)
            changed.append((ln, want))
    if not changed:
        return 0
    log(f"Saving the corrections to {len(changed)} session(s) on the watch...")
    write_settings(watch, set_name, new, state, log)
    for ln, want in changed:
        edits.mark_saved(state, ln, want)
    return len(changed)


def rebuild_activity(line, circuits=None, watch=None, log=lambda *_: None):
    """An imported session corrected in Edit sessions: its activity file is built again
    in the activities folder and, with the watch connected and the file still in
    GARMIN/Activity (Garmin Connect gets it at the next sync), replaced there too.
    Returns "watch" if the watch's copy was replaced, "local" otherwise."""
    state = data_dir()
    s = sessions.parse_line(line, circuits)
    name = sessions.local_name(s)
    out = state / "activities"
    out.mkdir(parents=True, exist_ok=True)
    old = out / name
    ident = sessions.watch_identity(old.read_bytes()) if old.exists() else None
    on_watch = watch is not None and any(n == name for n, _ in watch.list(ACTIVITY))
    if ident is None and watch is not None:
        ident = identity(watch, log)
    data, rows = convert(s, ident)
    old.write_bytes(data)
    old.with_suffix(".txt").write_text(sessions.timeline(s))
    log(f"{name[:16].replace('-', ' ', 2)}: rebuilt with your corrections, saved on this computer.")
    if not on_watch:
        return "local"
    if on_watch_ok(watch, name, data):
        log(f"{name} on the watch already has these corrections.")
        return "watch"
    log(f"Replacing {name} on the watch ({len(data) // 1024} KB)...")
    original = watch.read(f"{ACTIVITY}/{name}")
    watch.delete(f"{ACTIVITY}/{name}")             # MTP can't overwrite: delete, then write
    try:
        watch.write(ACTIVITY, name, data)
        if on_watch_ok(watch, name, data):
            log("The copy on the watch is correct.")
            return "watch"
        problem = "the watch did not keep the new file"
    except Exception as e:
        problem = f"writing it failed ({e})"
    try:                                             # put the original back
        if any(n == name for n, _ in watch.list(ACTIVITY)):
            watch.delete(f"{ACTIVITY}/{name}")
        watch.write(ACTIVITY, name, original)
    except Exception:
        pass
    raise RuntimeError(f"Replacing {name} on the watch failed: {problem}. The watch keeps the original; "
                       "the corrected file is in the activities folder.")


def unshared(state=None):
    """Imported sessions not shared yet: [{"id", "session", "family"}]."""
    state = state or data_dir()
    done = set(json.loads((state / "shared.json").read_text())) if (state / "shared.json").exists() else set()
    out = []
    for f in sorted((state / "sessions").glob("*.json")) if (state / "sessions").exists() else []:
        if f.stem in done:
            continue
        rec = json.loads(f.read_text())
        if sessions.sport_of(rec["line"]) != "boulder":
            continue                     # Help make it better: bouldering only for now (each sport its own table)
        out.append({"id": f.stem, "session": sessions.parse_line(rec["line"]), "family": rec.get("family", "other")})
    return out


def mark_shared(ids, state=None):
    state = state or data_dir()
    f = state / "shared.json"
    done = set(json.loads(f.read_text())) if f.exists() else set()
    f.write_text(json.dumps(sorted(done | set(ids))))
