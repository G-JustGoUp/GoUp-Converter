"""Corrections to sessions still on the watch: a boulder's grade, an attempt's
Sent / Fell, and merging boulders climbed one after the other into one.

The watch's data is never changed: edits are kept on this computer
(edits.json in the data folder) and applied when the session is imported.
Each edit is a step, so it can be undone; Reset goes back to the session as
the watch recorded it.

An attempt in a session line: start, climb, end, grade index, result (F Flash,
S Sent, X Fell), ended by, landing g, HR recovery, boulder number, then motion,
pressure and project (JustGoUp 1.0.7: "id.colour") when the watch wrote them.
"""
import json
from pathlib import Path

GRADE, RESULT, BOULDER, PROJECT = 3, 4, 8, 11


def _file(state):
    return Path(state) / "edits.json"


def load(state):
    f = _file(state)
    return json.loads(f.read_text()) if f.exists() else {}


def _save(state, all_edits):
    _file(state).write_text(json.dumps(all_edits, indent=1))


def split(line):
    """A session line -> (its parts, its attempts as field lists)."""
    parts = line.split("|")
    while len(parts) < 4:
        parts.append("")
    return parts, [a.split(",") for a in parts[3].split(";")] if parts[3] else []


def join(parts, attempts):
    parts = list(parts)
    parts[3] = ";".join(",".join(a) for a in attempts)
    return "|".join(parts)


def current(state, line):
    """The line with this session's edits, or the line itself."""
    parts, _ = split(line)
    e = load(state).get(parts[1])
    if not e or not e["steps"] or e["orig"] != parts[3]:      # nothing edited, or edits for other data
        return line
    parts[3] = e["steps"][-1]
    return "|".join(parts)


def edited(state, sid):
    e = load(state).get(sid)
    return bool(e and e["steps"])


def _push(state, line, new_attempts):
    """Stores one more step for the session of line (the line as the watch has it)."""
    parts, _ = split(line)
    all_edits = load(state)
    e = all_edits.get(parts[1])
    if not e or e["orig"] != parts[3]:
        e = all_edits[parts[1]] = {"orig": parts[3], "steps": []}
    now = e["steps"][-1] if e["steps"] else e["orig"]
    text = ";".join(",".join(a) for a in new_attempts)
    if text != now:
        e["steps"].append(text)
        _save(state, all_edits)


def undo(state, sid):
    all_edits = load(state)
    e = all_edits.get(sid)
    if e and e["steps"]:
        e["steps"].pop()
        _save(state, all_edits)


def reset(state, sid):
    all_edits = load(state)
    if all_edits.pop(sid, None) is not None:
        _save(state, all_edits)


def boulders(attempts):
    """[(boulder number, [attempt indexes])] in the order they were climbed."""
    out = []
    for i, a in enumerate(attempts):
        if not out or out[-1][0] != a[BOULDER]:
            out.append((a[BOULDER], []))
        out[-1][1].append(i)
    return out


def _flash_rule(attempts, idx):
    """A send on a boulder's first try is a Flash, on a later try it's Sent. A project's
    first try today may follow tries in earlier sessions, so it is never made a Flash."""
    for n, i in enumerate(idx):
        a = attempts[i]
        project = len(a) > PROJECT and a[PROJECT]
        if a[RESULT] == "S" and n == 0 and not project:
            a[RESULT] = "F"
        elif a[RESULT] == "F" and n > 0:
            a[RESULT] = "S"


# ---- the edits; each takes the edited line and returns the new attempts ----

def set_grade(attempts, boulder_pos, grade_index):
    attempts = [list(a) for a in attempts]
    for i in boulders(attempts)[boulder_pos][1]:
        attempts[i][GRADE] = str(grade_index)
    return attempts


def set_result(attempts, chosen, sent):
    """chosen: attempt indexes, all set to Sent (or Flash on a first try) or Fell."""
    attempts = [list(a) for a in attempts]
    for i in chosen:
        attempts[i][RESULT] = "S" if sent else "X"
    for _, ix in boulders(attempts):
        if set(ix) & set(chosen):
            _flash_rule(attempts, ix)
    return attempts


def merge(attempts, first_pos, last_pos):
    """Boulders first_pos..last_pos (one after the other) become one: all their attempts,
    the first boulder's grade and number; the boulders after it are renumbered."""
    attempts = [list(a) for a in attempts]
    bs = boulders(attempts)
    if not 0 <= first_pos < last_pos < len(bs):
        raise ValueError("pick two or more boulders next to each other")
    number, grade = bs[first_pos][0], attempts[bs[first_pos][1][0]][GRADE]
    idx = [i for _, ix in bs[first_pos:last_pos + 1] for i in ix]
    for i in idx:
        attempts[i][BOULDER], attempts[i][GRADE] = number, grade
    gone = last_pos - first_pos
    for _, ix in bs[last_pos + 1:]:
        for i in ix:
            if attempts[i][BOULDER].isdigit():
                attempts[i][BOULDER] = str(int(attempts[i][BOULDER]) - gone)
    _flash_rule(attempts, idx)
    return attempts


def apply(state, line, edit, *args):
    """Runs edit on the session's current attempts and stores the result as a step."""
    parts, attempts = split(current(state, line))
    _push(state, line, edit(attempts, *args))
