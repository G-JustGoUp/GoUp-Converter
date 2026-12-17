"""Projects deleted in JustDashboards (a project's page › Delete) or on JustDoStuff.eu.

Deleting a project removes its link from its tries: they stay in their sessions as ordinary
boulders (a send on a boulder's first try that day is a Flash again), and the project, its
page and its history are gone. Nothing about the climbs themselves is deleted.

Kept in deleted-projects.json in the data folder: {project id: {"sessions": [session ids],
"deleted": "YYYY-MM-DD"}}, and applied whenever a session line is read (dashboards, Sync2Stuff
records), so a session imported again from the watch doesn't bring the project back. Only the
sessions listed are touched: a later project that got the same number is a different one.
"""
import datetime
import hashlib
import json
from pathlib import Path

from . import edits, sessions


def project_id(place, pid):
    """A project's id for the dashboards: stable, and without the place in it (Location may be off on the web)."""
    return hashlib.sha1(f"{place}|{pid}".encode()).hexdigest()[:12]


def _file(state):
    return Path(state) / "deleted-projects.json"


def load(state):
    try:
        return json.loads(_file(state).read_text())
    except (OSError, ValueError):
        return {}


def add(state, pid, sids):
    """Deletes project pid (its tries in sessions sids lose the project link)."""
    gone = load(state)
    e = gone.setdefault(pid, {"sessions": [], "deleted": datetime.date.today().isoformat()})
    e["sessions"] = sorted(set(e["sessions"]) | set(sids))
    _file(state).write_text(json.dumps(gone, indent=1))


def clean(line, gone, circuits=None):
    """The session line without the links to deleted projects (gone: load())."""
    if not gone:
        return line
    parts, att = edits.split(line)
    hit = {pid for pid, e in gone.items() if parts[1] in e["sessions"]}
    if not hit:
        return line
    try:
        place = sessions.parse_line(line, circuits)["place"]
    except (ValueError, KeyError, IndexError):
        return line
    P = edits.PROJECT
    changed = set()
    for i, a in enumerate(att):
        if len(a) > P and "." in a[P] and a[P].split(".")[0].isdigit() and project_id(place, int(a[P].split(".")[0])) in hit:
            del a[P:]
            while len(a) > 9 and a[-1] == "":            # no empty motion / pressure fields left behind
                a.pop()
            changed.add(i)
    if not changed:
        return line
    for _, ix in edits.boulders(att):
        if changed & set(ix):
            edits._flash_rule(att, ix)
    return edits.join(parts, att)
