"""What's new, and why: shown once after the app updates to a version listed in NOTES.

Add the new version's entry here when bumping __version__. Each item: (what changed, why).
Small things (showing the version, moving or renaming something, layout fixes) go together in one
last item that starts "Small fixes: ", not as bullets of their own (B, 2026-12-18).
A fresh install shows nothing (there's nothing it was updated from); a version without notes
shows nothing either.
"""
import os
from pathlib import Path

NOTES = {
    "0.4.2": [
        ("Settings › Update automatically: when it's on, a newer version is installed as soon as the app opens. Off by default: a pop-up asks first, as before.",
         "So you're always on the newest version without clicking, if you want that."),
        ("A short tutorial of the automatic features: Auto import and Auto-share, Build Activity Files and Send 2 Watch, Sync2Stuff and your recovery code. Each step has its switches.",
         "So you know what the app does by itself when you plug the watch in, and can choose. It shows once; Settings › Tutorial shows it again."),
    ],
    "0.4.1": [
        ("Automatic import also starts when the watch is already connected as the app opens.",
         "Before, it only reacted to plugging the watch in while the app was open, so a watch connected earlier was skipped."),
        ("Small fixes: this window now fits on the screen (a long list scrolls, and OK stays at the bottom).",
         "In 0.4.0 the list could be taller than the window, so OK was out of reach."),
    ],
    "0.4.0": [
        ("JustGoHigher: rope-climbing sessions are imported too, with one route per climb, its grade (French, UIAA or YDS), height, falls and takes.",
         "So rope climbing gets Garmin Connect's Routes tab and the same dashboards as bouldering."),
        ("A tab for each sport at the top of the dashboard (Bouldering, Rope climbing), also on the web.",
         "So bouldering and rope-climbing numbers never mix."),
        ("Settings (•••): automatic import when the watch is connected, building and sending activity files, and Share anonymised sessions automatically (off until you turn it on).",
         "So the app does what you want when you plug the watch in, without extra clicks."),
        ("Click a project to open it: every try across your sessions, with heart rate, stress, skin and air temperature.",
         "So you can see what changed on the day you finally sent it."),
        ("Delete a project from its page, here or on JustDoStuff.eu: its tries stay as ordinary climbs.",
         "So a project you gave up on, or made by mistake, no longer clutters your Projects."),
        ("Hover a line chart to see its value at that point.",
         "So you can read exact numbers without guessing from the axis."),
        ("The Sync2Stuff button: while it's off, it opens Settings to set it up; while it's on, it opens your dashboards on JustDoStuff.eu.",
         "One click from the app to your dashboards on the web. If JustDoStuff.eu can't be reached, it tells you to check your internet connection."),
        ("On JustDoStuff.eu you can compare two of your sessions side by side.",
         "So you can see what changed between two days at the wall."),
        ("Small fixes: the version you have is shown under Dashboards, and Help make it better is now called Help us with Stuff.",
         "So you know which version you're on, and the names match the rest of JustDoStuff."),
    ],
    "0.3.9": [
        ("The watch setting is now called Save to › MyStuff (it was Save to › GoUp).",
         "To match the JustDoStuff names. It works the same; older JustGoUp versions on the watch still say GoUp."),
    ],
    "0.3.8": [
        ("The app is now called JustDashboards on your computer too (it was still GoUp Converter).",
         "Same name everywhere. This update replaces the old app; your sessions and settings stay."),
        ("Updating over several versions at once shows what's new in each of them.",
         "So nothing new is missed, like Sync2Stuff when coming from 0.3.4."),
    ],
    "0.3.7": [
        ("A recovery code for your Sync2Stuff backup (Sync2Stuff › Show my recovery code).",
         "So a new computer, or a reinstall, gets your backup and your sessions back. Save it somewhere that isn't this computer."),
        ("A recovery code works once: after a restore you get a new one.",
         "So an old copy of the code, found by someone else, is no use to them."),
    ],
    "0.3.6": [
        ("Sync2Stuff (the button at the top of the dashboard): back up your sessions to JustDoStuff.eu, and see them on the web.",
         "So your sessions are safe even if this computer isn't. It's off until you turn it on."),
        ("Separate switches for heart rate, Body Battery, stress, location, Atmospheric Info and skin temperature.",
         "So you decide about each kind of personal data on its own; switching one off deletes it online at once."),
        ("The watch's serial number is never uploaded.",
         "Nothing needs it, so it stays on your computer."),
    ],
    "0.3.5": [
        ("Help make it better now says which activity each share is from (bouldering for now).",
         "So climbing and running shares can go to their own tables later, without mixing with bouldering."),
        ("This window: what's new in each version, and why.",
         "So you know what changed after an update, without reading the release page."),
    ],
}

SEEN = "seen-version.txt"


def pending(state, version):
    """The notes to show now, or None. Records the version, so they show only once."""
    state = Path(state)
    if os.environ.get("GOUP_WHATSNEW") in NOTES:          # previews and tests: show these notes now
        v = os.environ["GOUP_WHATSNEW"]
        return {"version": v, "items": [list(i) for i in NOTES[v]]}
    f = state / SEEN
    seen = f.read_text().strip() if f.exists() else None
    if seen == version:
        return None
    fresh = seen is None and not (state / "imported.json").exists()   # first start of a new install
    f.write_text(version)
    if fresh:
        return None
    # every version since the last one seen (0.3.4 kept no record: everything up to this version)
    key = lambda v: tuple(int(x) for x in v.split(".") if x.isdigit())
    new = sorted((v for v in NOTES if (seen is None or key(v) > key(seen)) and key(v) <= key(version)), key=key, reverse=True)
    if not new:
        return None
    return {"version": version if len(new) == 1 else f"{new[-1]} to {new[0]}",
            "items": [list(i) for v in new for i in NOTES[v]]}
