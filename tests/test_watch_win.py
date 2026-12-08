"""Windows only (run by the Windows build): the watch code copies, reads and
deletes through the Windows Shell. Here it works on an ordinary folder laid out
like a watch, so the Shell calls are checked without a watch."""
import sys
import tempfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pythoncom
import win32com.client

from goupconverter.watch_win import Watch


def fake_watch(legacy=False):
    tmp = Path(tempfile.mkdtemp())
    (tmp / "GARMIN" / "Activity").mkdir(parents=True)
    (tmp / "GARMIN" / "Apps" / "SETTINGS").mkdir(parents=True)
    (tmp / "GARMIN" / "Apps" / "SETTINGS" / "GC352121.SET").write_bytes(b"settings-1")
    pythoncom.CoInitialize()
    w = Watch.__new__(Watch)
    w.shell = win32com.client.Dispatch("Shell.Application")
    w._tmp = Path(tempfile.mkdtemp())
    w._log = print
    w._legacy = legacy                 # True: the Shell CopyHere fallback (Forerunner 645 Music)
    w._find_storage = lambda: w.shell.NameSpace(str(tmp))
    w.root = w._find_storage()
    return w, tmp


def main():
    for legacy in (False, True):
        check(legacy)
    print("ok watch_win on a folder (IFileOperation and CopyHere fallback)")


def check(legacy):
    w, tmp = fake_watch(legacy)
    assert w.list("/GARMIN/Apps/SETTINGS") == [("GC352121.SET", 10)], w.list("/GARMIN/Apps/SETTINGS")
    assert w.read("/GARMIN/Apps/SETTINGS/GC352121.SET") == b"settings-1"
    data = bytes(range(256)) * 400
    w.write("/GARMIN/Activity", "2026-12-05-11-12-09.fit", data)
    assert (tmp / "GARMIN/Activity/2026-12-05-11-12-09.fit").read_bytes() == data
    assert w.read("/GARMIN/Activity/2026-12-05-11-12-09.fit") == data
    # the settings file is replaced by delete + write
    w.delete("/GARMIN/Apps/SETTINGS/GC352121.SET")
    assert not (tmp / "GARMIN/Apps/SETTINGS/GC352121.SET").exists()
    w.write("/GARMIN/Apps/SETTINGS", "GC352121.SET", b"settings-2")
    assert w.read("/GARMIN/Apps/SETTINGS/GC352121.SET") == b"settings-2"
    w.close()


if __name__ == "__main__":
    main()
