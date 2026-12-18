"""Sync2Stuff: an opt-in backup of the imported sessions to JustDoStuff.eu (from 0.3.6).

Off until the user turns it on (the Sync2Stuff button at the top of the dashboard). While on, every imported or corrected session is
uploaded as a session record (syncrecord.build): core data always, each optional kind of data only
while its own toggle is on. The account is a random sync ID and a secret write key, kept in
sync2stuff.json in the app's data folder; the server keeps only the key's hash. No name, email or login.
The recovery code (from 0.3.7) brings the account and the backed-up sessions to a new computer or a fresh
install: recover() trades it for a new write key and a new code, then restore() downloads the sessions.
API: web/public/api/index.php. Privacy policy: https://justdostuff.eu/privacy.html"""
import datetime
import hashlib
import json
import secrets
import threading
import urllib.error
import urllib.request

from . import __version__, core, progress, projectdel, sessions, syncrecord

SITE = "https://justdostuff.eu"
POLICY = "2026-12-16"                     # the privacy policy version the user agrees to by turning it on
FILE = "sync2stuff.json"
_lock = threading.Lock()                  # one sync at a time


class SyncError(Exception):
    def __init__(self, text, status=None):
        super().__init__(text)
        self.status = status


def _path(state=None):
    return (state or core.data_dir()) / FILE


def settings(state=None):
    f = _path(state)
    s = json.loads(f.read_text()) if f.exists() else {}
    s.setdefault("on", False)
    s["share"] = {k: bool((s.get("share") or {}).get(k)) for k in syncrecord.TOGGLES}
    return s


def _save(s, state=None):
    _path(state).write_text(json.dumps(s, indent=1))


def _call(method, path, s=None, body=None):
    data = None if body is None else (body if isinstance(body, bytes) else json.dumps(body).encode())
    head = {"Content-Type": "application/json", "User-Agent": f"JustDashboards/{__version__}"}
    if s:
        head.update({"X-Sync-Id": s["sync_id"], "X-Write-Key": s["write_key"]})
    req = urllib.request.Request(SITE + path, data=data, method=method, headers=head)
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(r.read() or b"{}")
    except urllib.error.HTTPError as e:
        try:
            msg = json.loads(e.read()).get("error", "")
        except Exception:
            msg = ""
        raise SyncError(f"the JustDoStuff.eu server answered {e.code}{' (' + msg + ')' if msg else ''}", e.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SyncError(f"couldn't reach JustDoStuff.eu ({getattr(e, 'reason', e)})") from None


CODE_ALPHA = "0123456789ABCDEFGHJKMNPQRSTVWXYZ"     # Crockford base32: no I, L, O, U
CODE_LEN = 40                                         # 200 random bits (B asked for a long code)


def new_code():
    return "".join(secrets.choice(CODE_ALPHA) for _ in range(CODE_LEN))


def norm_code(text):
    """What the user typed -> the 20-character code (dashes, spaces and case don't matter; O = 0, I/L = 1)."""
    c = "".join(ch for ch in str(text).upper() if ch.isalnum()).translate(str.maketrans("OIL", "011"))
    if len(c) != CODE_LEN or any(ch not in CODE_ALPHA for ch in c):
        raise SyncError(f"that isn't a recovery code: it has {CODE_LEN} letters and digits, in groups of 4")
    return c


def show_code(c):
    return "-".join(c[i:i + 4] for i in range(0, len(c), 4)) if c else ""


def turn_on(share, state=None):
    """Turns Sync2Stuff on with these toggles (registering this install the first time)."""
    s = settings(state)
    s["share"] = {k: bool(share.get(k)) for k in syncrecord.TOGGLES}
    if not s.get("sync_id"):
        s["sync_id"], s["write_key"], s["recovery"] = secrets.token_hex(16), secrets.token_hex(32), new_code()
        _call("POST", "/api/register", body={"sync_id": s["sync_id"], "write_key": s["write_key"],
                                             "consent": POLICY, "share": s["share"], "recovery": s["recovery"]})
    else:
        _call("PUT", "/api/share", s, s["share"])
    s.update(on=True, consent=POLICY, error=None)
    _save(s, state)
    return s


def set_share(share, state=None):
    """Changes the toggles. One switched off is deleted from every session on the server at once."""
    s = settings(state)
    s["share"] = {k: bool(share.get(k)) for k in syncrecord.TOGGLES}
    if s.get("sync_id"):
        _call("PUT", "/api/share", s, s["share"])
    s.pop("snapshot", None)                     # upload the web dashboards again at the next sync
    _save(s, state)
    return s


def turn_off(state=None):
    """Stops uploading. What is on the server stays (until deleted, or 12 months without a sync)."""
    s = settings(state)
    s["on"] = False
    _save(s, state)
    return s


def delete_all(state=None):
    """Deletes everything on the server and forgets this install's account."""
    s = settings(state)
    if s.get("sync_id"):
        try:
            _call("DELETE", "/api/account", s)
        except SyncError as e:
            if e.status != 401:          # 401: the server no longer knows this account (already deleted)
                raise
    s = {"on": False, "share": dict.fromkeys(syncrecord.TOGGLES, False)}     # every switch off again
    _save(s, state)
    return s


def records(state=None, share=None):
    """{(sport, session id): record bytes} for every imported session, as they would be uploaded."""
    state = state or core.data_dir()
    out, gone = {}, projectdel.load(state)
    for f in sorted((state / "sessions").glob("*.json")) if (state / "sessions").exists() else []:
        try:
            rec = json.loads(f.read_text())
            s = sessions.parse_line(projectdel.clean(rec["line"], gone, rec.get("circuits")), rec.get("circuits"))
        except (ValueError, KeyError, IndexError):
            continue
        r = syncrecord.build(s, share=share, family=rec.get("family"), circuits=rec.get("circuits"))
        out[(s.get("sport", "boulder"), s["id"])] = json.dumps(r, separators=(",", ":"), ensure_ascii=False).encode()
    return out


SHOWN = {"heart_rate": "Heart rate", "body_battery": "Body Battery", "location": "Location"}   # what dashboards show


def strip_dashboard(d, share):
    """Removes from one dashboard_data() result what the user doesn't share (same rules as the server's)."""
    hr, bb, loc = (bool(share.get(k)) for k in ("heart_rate", "body_battery", "location"))
    for s in d.get("sessions", []):
        h = s.get("hr")
        if h and not hr:
            h.update(avg=None, max=None, wall=None, rest=None, recovery=None, ae=None, an=None, zones=[0] * 5)
        if h and not bb:
            h["bb"] = [None, None]
        if h and not hr and not bb:
            s["hr"] = None
        if not loc:
            s["place"] = ""
    if not hr:
        d["max_hr"] = None
    if not loc:
        for p in d.get("projects", []):
            p["place"] = ""
        for x in d.get("activities", []):
            x["place"] = ""
    d["off"] = [n for k, n in SHOWN.items() if not share.get(k)]
    return d


def dashboard_snapshot(state=None, share=None):
    """What JustDoStuff.eu/d/ shows: the dashboards for each preset time range, per sport."""
    sports = {}
    for sport in ("all",) + progress.SPORTS:              # "all": no tab selected, every activity
        ranges = [strip_dashboard(progress.dashboard_data(i, state=state, sport=sport), share or {})
                  for i in range(len(progress.RANGES))]
        if ranges[0].get("has"):
            sports[sport] = {"ranges": ranges}
    all_s = progress.load(state, "all")
    top = progress.max_hr(all_s)
    details = {x["id"]: strip_detail(progress.session_detail(x, top), share or {}) for x in all_s}
    projects = {p["id"]: strip_project(progress.project_detail(all_s, p["id"], top), share or {})
                for p in progress.projects(all_s)}
    return {"format": 1, "app_version": __version__, "made": datetime.datetime.now().isoformat(timespec="minutes"),
            "sports": sports, "details": details, "projects": projects}


def strip_project(d, share):
    """One project's page without what the user doesn't share (as strip_detail)."""
    on = lambda k: bool(share.get(k))
    if not on("location"):
        d["place"] = ""
    if not on("heart_rate"):
        d["max_hr"] = None
    for x in d["days"]:
        if not on("body_battery"):
            x["bb"] = [None, None]
        if not on("stress"):
            x["stress"] = [None, None]
        if not on("skin_temp"):
            x["skin"] = None
        if not on("atmospheric"):
            x["air"] = x["humidity"] = None
        if not on("heart_rate"):
            for t in x["tries"]:
                t.update(hr=[], hr_avg=None, hr_max=None, hrr=None)
    return d


def strip_detail(d, share):
    """One session's own summary without what the user doesn't share (as strip_dashboard)."""
    hr, bb, loc = (bool(share.get(k)) for k in ("heart_rate", "body_battery", "location"))
    h = d.get("hr")
    if h and not hr:
        h.update(avg=None, max=None, wall=None, rest=None, recovery=None, ae=None, an=None, zones=[0] * 5)
        d.update(hr10=[], kcal=None)
    if h and not bb:
        h["bb"] = [None, None]
    if h and not hr and not bb:
        d["hr"] = None
    if not loc:
        d["place"] = ""
    return d


def sync(state=None, log=lambda *_: None):
    """Uploads what the server doesn't have yet (new or changed sessions). Returns how many were sent."""
    with _lock:
        s = settings(state)
        if not s["on"] or not s.get("sync_id"):
            return 0
        try:
            if len(s.get("recovery") or "") != CODE_LEN:     # accounts from 0.3.6 (or with a shorter code)
                s["recovery"] = new_code()
                _call("PUT", "/api/recovery", s, {"code": s["recovery"]})
            done = _web_deletes(state, s)                   # projects deleted on the web: here too, before uploading
            have = {(r["sport"], r["session_id"]): r["sha256"] for r in _call("GET", "/api/sessions", s)}
            sent, recs = 0, records(state, s["share"])
            for (sport, sid), body in recs.items():
                if have.get((sport, sid)) == hashlib.sha256(body).hexdigest():
                    continue
                _call("PUT", f"/api/sessions/{sport}/{sid}", s, body)
                sent += 1
            snap = dashboard_snapshot(state, s["share"])
            body = json.dumps({k: v for k, v in snap.items() if k != "made"}, separators=(",", ":"), sort_keys=True)
            digest = hashlib.sha256(body.encode()).hexdigest()
            if digest != s.get("snapshot"):                   # the web dashboards, only when they changed
                _call("PUT", "/api/snapshot", s, json.dumps(snap, separators=(",", ":")).encode())
                s["snapshot"] = digest
            if done:                                        # the server can forget them once the uploads have them
                _call("POST", "/api/project-deletes/done", s, {"ids": done})
            log(f"Sync2Stuff: {sent} session(s) backed up." if sent else "Sync2Stuff: everything is backed up.")
            s.update(error=None, count=len(set(have) | set(recs)))
        except SyncError as e:
            s["error"] = str(e)
            _save(s, state)
            raise
        s["last"] = datetime.datetime.now().isoformat(timespec="minutes")
        _save(s, state)
        return sent


def _web_deletes(state, s):
    """Projects deleted on JustDoStuff.eu since the last sync: deleted here too. Returns their ids."""
    try:
        rows = _call("GET", "/api/project-deletes", s)
    except SyncError as e:
        if e.status == 404:                             # a server from before project deletes
            return []
        raise
    ids = []
    for r in rows if isinstance(rows, list) else []:
        pid, sids = r.get("project_id"), r.get("sessions")
        if isinstance(pid, str) and isinstance(sids, list):
            projectdel.add(state or core.data_dir(), pid, [str(x) for x in sids])
            ids.append(pid)
    return ids


def recovery_code(state=None):
    """This account's recovery code, made (and sent to the server as a hash) if it has none yet: accounts
    from 0.3.6 get theirs here, or at the next sync."""
    s = settings(state)
    if not s.get("sync_id"):
        raise SyncError("Sync2Stuff isn't set up yet")
    if len(s.get("recovery") or "") != CODE_LEN:
        code = new_code()
        _call("PUT", "/api/recovery", s, {"code": code})
        s["recovery"] = code
        _save(s, state)
    return s["recovery"]


def recover(code, state=None):
    """Connects this install to the account of a recovery code. The server answers with a new write key
    and a new recovery code: the old ones stop working. Then restore() brings the sessions back."""
    s = settings(state)
    if s.get("sync_id"):
        raise SyncError("this computer already has a Sync2Stuff backup; delete it first to use a recovery code")
    r = _call("POST", "/api/recover", body={"code": norm_code(code)})
    s.update(on=True, sync_id=r["sync_id"], write_key=r["write_key"], recovery=r["recovery"], consent=POLICY,
             share={k: bool((r.get("share") or {}).get(k)) for k in syncrecord.TOGGLES}, error=None)
    s.pop("snapshot", None)
    _save(s, state)
    return s


def restore(state=None, log=lambda *_: None):
    """Downloads every backed-up session this computer doesn't have. Returns (restored, too old): sessions
    backed up before 0.3.7 carry no "source" and can't be rebuilt (the next sync of 0.3.7 on the old computer adds it)."""
    state = state or core.data_dir()
    s = settings(state)
    keep = state / "sessions"
    keep.mkdir(parents=True, exist_ok=True)
    got, old = [], 0
    with _lock:
        for r in _call("GET", "/api/sessions", s):
            sid = r["session_id"]
            if r["sport"] not in progress.SPORTS or (keep / f"{sid}.json").exists():
                continue
            src = _call("GET", f"/api/sessions/{r['sport']}/{sid}", s).get("source") or {}
            if not isinstance(src.get("line"), str):
                old += 1
                continue
            try:
                sessions.parse_line(src["line"], src.get("circuits"))
            except (ValueError, KeyError, IndexError):
                old += 1
                continue
            (keep / f"{sid}.json").write_text(json.dumps({"line": src["line"], "family": src.get("family"),
                                                          "circuits": src.get("circuits")}))
            got.append(sid)
    if got:                       # never share these again in "Help us with Stuff", nor import them again
        core.mark_shared(got, state)
        f = state / "imported.json"
        done = set(json.loads(f.read_text())) if f.exists() else set()
        f.write_text(json.dumps(sorted(done | set(got))))
    log(f"Sync2Stuff: {len(got)} session(s) restored.")
    return len(got), old


def login_url(state=None):
    """A one-time link (2 minutes) that opens the user's page on JustDoStuff.eu."""
    s = settings(state)
    if not s.get("sync_id"):
        raise SyncError("Sync2Stuff isn't set up yet")
    return _call("POST", "/api/login-code", s)["url"]
