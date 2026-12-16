"""Sync2Stuff: an opt-in backup of the imported sessions to justdostuff.eu (from 0.3.6).

Off until the user turns it on (the Sync2Stuff button at the top of the dashboard). While on, every imported or corrected session is
uploaded as a session record (syncrecord.build): core data always, each optional kind of data only
while its own toggle is on. The account is a random sync ID and a secret write key, kept in
sync2stuff.json in the app's data folder; the server keeps only the key's hash. No name, email or login.
API: web/public/api/index.php. Privacy policy: https://justdostuff.eu/privacy.html"""
import datetime
import hashlib
import json
import secrets
import threading
import urllib.error
import urllib.request

from . import __version__, core, progress, sessions, syncrecord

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
        raise SyncError(f"the justdostuff.eu server answered {e.code}{' (' + msg + ')' if msg else ''}", e.code) from None
    except (urllib.error.URLError, TimeoutError, OSError) as e:
        raise SyncError(f"couldn't reach justdostuff.eu ({getattr(e, 'reason', e)})") from None


def turn_on(share, state=None):
    """Turns Sync2Stuff on with these toggles (registering this install the first time)."""
    s = settings(state)
    s["share"] = {k: bool(share.get(k)) for k in syncrecord.TOGGLES}
    if not s.get("sync_id"):
        s["sync_id"], s["write_key"] = secrets.token_hex(16), secrets.token_hex(32)
        _call("POST", "/api/register", body={"sync_id": s["sync_id"], "write_key": s["write_key"],
                                             "consent": POLICY, "share": s["share"]})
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
    """{session id: record bytes} for every imported session, as they would be uploaded."""
    state = state or core.data_dir()
    out = {}
    for f in sorted((state / "sessions").glob("*.json")) if (state / "sessions").exists() else []:
        try:
            rec = json.loads(f.read_text())
            s = sessions.parse_line(rec["line"], rec.get("circuits"))
        except (ValueError, KeyError, IndexError):
            continue
        r = syncrecord.build(s, share=share, family=rec.get("family"))
        out[s["id"]] = json.dumps(r, separators=(",", ":"), ensure_ascii=False).encode()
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
    d["off"] = [n for k, n in SHOWN.items() if not share.get(k)]
    return d


def dashboard_snapshot(state=None, share=None):
    """What justdostuff.eu/d/ shows: the dashboards for each preset time range, per sport."""
    ranges = [strip_dashboard(progress.dashboard_data(i, state=state), share or {}) for i in range(len(progress.RANGES))]
    return {"format": 1, "app_version": __version__, "made": datetime.datetime.now().isoformat(timespec="minutes"),
            "sports": {"boulder": {"ranges": ranges}} if ranges[0].get("has") else {}}


def sync(state=None, log=lambda *_: None):
    """Uploads what the server doesn't have yet (new or changed sessions). Returns how many were sent."""
    with _lock:
        s = settings(state)
        if not s["on"] or not s.get("sync_id"):
            return 0
        try:
            have = {(r["sport"], r["session_id"]): r["sha256"] for r in _call("GET", "/api/sessions", s)}
            sent, recs = 0, records(state, s["share"])
            for sid, body in recs.items():
                if have.get(("boulder", sid)) == hashlib.sha256(body).hexdigest():
                    continue
                _call("PUT", f"/api/sessions/boulder/{sid}", s, body)
                sent += 1
            snap = dashboard_snapshot(state, s["share"])
            body = json.dumps({k: v for k, v in snap.items() if k != "made"}, separators=(",", ":"), sort_keys=True)
            digest = hashlib.sha256(body.encode()).hexdigest()
            if digest != s.get("snapshot"):                   # the web dashboards, only when they changed
                _call("PUT", "/api/snapshot", s, json.dumps(snap, separators=(",", ":")).encode())
                s["snapshot"] = digest
            log(f"Sync2Stuff: {sent} session(s) backed up." if sent else "Sync2Stuff: everything is backed up.")
            s.update(error=None, count=len(set(have) | {("boulder", k) for k in recs}))
        except SyncError as e:
            s["error"] = str(e)
            _save(s, state)
            raise
        s["last"] = datetime.datetime.now().isoformat(timespec="minutes")
        _save(s, state)
        return sent


def login_url(state=None):
    """A one-time link (2 minutes) that opens the user's page on justdostuff.eu."""
    s = settings(state)
    if not s.get("sync_id"):
        raise SyncError("Sync2Stuff isn't set up yet")
    return _call("POST", "/api/login-code", s)["url"]
