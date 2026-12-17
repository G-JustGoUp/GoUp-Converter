"""Updates JustDashboards from its GitHub releases.

At start the app asks GitHub for the newest release (nothing is sent but the
app's version in the User-Agent). If it is newer, the window offers to update:
the app downloads the zip for this computer, checks it against GitHub's SHA-256
digest, puts the new version where the running one is and starts it.

Downloaded by the app itself, the new version isn't marked as coming from a
browser, so macOS and Windows open it without their "unknown app" warnings.

The running app is renamed, not deleted (macOS and Windows both allow that);
the new version removes the renamed copy at its next start.

The app's file was "GoUp Converter" up to 0.3.7 and is "JustDashboards" from 0.3.8:
an update takes the name in the download, so a renamed version installs under its
new name next to where the old one was, and the old one goes.

Where the running copy's folder can't be written to: a Mac copy opened with
the download mark (macOS runs it from a hidden read-only folder) is updated at
its real place; /Applications on a standard Mac account asks for an
administrator password; anything else installs to the user's own app folder
(~/Applications, %LOCALAPPDATA%\\Programs\\JustDashboards)."""
import hashlib
import json
import platform
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile
from pathlib import Path

from . import __version__

API = "https://api.github.com/repos/G-JustGoUp/GoUp-Converter/releases/latest"
UA = {"User-Agent": f"GoUp-Converter/{__version__}"}
OLD = ".old"
NAMES = ("JustDashboards", "GoUp Converter")     # the app's file name since 0.3.8, and before it


def parse(v):
    return tuple(int(x) for x in v.lstrip("v").split(".") if x.isdigit())


def asset_suffix():
    if sys.platform == "win32":
        return "-windows.zip"
    if sys.platform == "darwin":
        return "-mac-arm64.zip" if platform.machine() == "arm64" else "-mac-intel.zip"
    return None


def installed_path():
    """What gets replaced: the .app bundle (macOS) or the .exe (Windows); None when not a packaged app."""
    if not getattr(sys, "frozen", False):
        return None
    exe = Path(sys.executable).resolve()
    if sys.platform == "darwin":
        app = exe.parents[2]                       # JustDashboards.app/Contents/MacOS/JustDashboards
        if app.suffix != ".app":
            return None
        if "/AppTranslocation/" in str(app):       # opened with the download mark: macOS runs a read-only copy
            return original_path(app)
        return app
    if sys.platform == "win32":
        return exe
    return None


def original_path(app):
    """Where a translocated app really is (e.g. ~/Desktop/GoUp Converter.app), or None."""
    try:
        import ctypes
        import ctypes.util
        cf = ctypes.CDLL(ctypes.util.find_library("CoreFoundation"))
        sec = ctypes.CDLL(ctypes.util.find_library("Security"))
        cf.CFURLCreateFromFileSystemRepresentation.restype = ctypes.c_void_p
        cf.CFURLCreateFromFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_char_p, ctypes.c_long,
                                                              ctypes.c_bool]
        cf.CFURLGetFileSystemRepresentation.argtypes = [ctypes.c_void_p, ctypes.c_bool, ctypes.c_char_p, ctypes.c_long]
        sec.SecTranslocateCreateOriginalPathForURL.restype = ctypes.c_void_p
        sec.SecTranslocateCreateOriginalPathForURL.argtypes = [ctypes.c_void_p, ctypes.c_void_p]
        p = str(app).encode()
        url = cf.CFURLCreateFromFileSystemRepresentation(None, p, len(p), True)
        orig = url and sec.SecTranslocateCreateOriginalPathForURL(url, None)
        buf = ctypes.create_string_buffer(4096)
        if orig and cf.CFURLGetFileSystemRepresentation(orig, True, buf, len(buf)):
            path = Path(buf.value.decode())
            return path if path.suffix == ".app" and path.exists() else None
    except Exception:
        pass
    return None




def check(timeout=10):
    """{"version", "url", "size", "sha256", "page"} of a newer release, or None."""
    suffix = asset_suffix()
    if not suffix:
        return None
    with urllib.request.urlopen(urllib.request.Request(API, headers=UA), timeout=timeout) as r:
        rel = json.load(r)
    version = rel.get("tag_name", "").lstrip("v")
    if not version or parse(version) <= parse(__version__):
        return None
    for a in rel.get("assets", []):
        if a.get("name", "").endswith(suffix):
            digest = a.get("digest") or ""
            return {"version": version, "url": a["browser_download_url"], "size": a.get("size", 0),
                    "sha256": digest[7:] if digest.startswith("sha256:") else "", "page": rel.get("html_url", "")}
    return None


def download(info, log=print):
    tmp = Path(tempfile.mkdtemp(prefix="goup-update-"))
    zpath = tmp / "update.zip"
    h = hashlib.sha256()
    done, step = 0, max(info["size"] // 5, 1)
    with urllib.request.urlopen(urllib.request.Request(info["url"], headers=UA), timeout=30) as r, \
            open(zpath, "wb") as f:
        while chunk := r.read(1 << 16):
            f.write(chunk)
            h.update(chunk)
            if info["size"] and (done + len(chunk)) // step > done // step:
                log(f"Downloading... {min(100, (done + len(chunk)) * 100 // info['size'])}%")
            done += len(chunk)
    if info["size"] and done != info["size"]:
        raise RuntimeError("the download is incomplete")
    if info["sha256"] and h.hexdigest() != info["sha256"]:
        raise RuntimeError("the download doesn't match GitHub's checksum")
    out = tmp / "new"
    if sys.platform == "darwin":                  # ditto keeps the app's permissions and signature
        subprocess.run(["ditto", "-x", "-k", str(zpath), str(out)], check=True)
        new = next((out / f"{n}.app" for n in NAMES if (out / f"{n}.app").exists()), out / f"{NAMES[0]}.app")
        # A copy that was itself downloaded in a browser passes macOS's download mark on
        # to what it downloads; the update is checked against GitHub's SHA-256 above, so
        # it may open without the "could not verify" message (as Sparkle updaters do)
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(new)], check=False)
    else:
        with zipfile.ZipFile(zpath) as z:
            z.extractall(out)
        new = next((out / f"{n}.exe" for n in NAMES if (out / f"{n}.exe").exists()), out / f"{NAMES[0]}.exe")
    if not new.exists():
        raise RuntimeError("the download has no app in it")
    return new


def _remove(p):
    if p.is_dir():
        shutil.rmtree(p)
    elif p.exists():
        p.unlink()


def destination(new, target):
    """Where the new version goes: target's folder, under the name the download has."""
    return target.with_name(new.name)


def install(new, target):
    """Moves the running version aside, puts the new one in its place (under the download's
    name). Returns the new path."""
    old, dest = target.with_name(target.name + OLD), destination(new, target)
    _remove(old)
    if dest != target:
        _remove(dest)                              # an earlier copy under the new name
    target.rename(old)
    try:
        if sys.platform == "darwin":
            subprocess.run(["ditto", str(new), str(dest)], check=True)
            subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(dest)], check=False)
        else:
            shutil.copy2(new, dest)
    except Exception:
        _remove(dest)
        old.rename(target)                         # put the running version back
        raise
    return dest


def launch(target):
    if sys.platform == "darwin":
        subprocess.Popen(["open", "-n", str(target)])
    else:
        subprocess.Popen([str(target)], close_fds=True, creationflags=0x00000008)   # DETACHED_PROCESS


def clean_old():
    """Removes the copy an update renamed (called at start)."""
    target = installed_path()
    if not target:
        return
    for n in NAMES:                                # also the copy left under the old name
        try:
            _remove(target.with_name(n + target.suffix + OLD))
        except OSError:
            pass                                   # still in use: next start


def writable(folder):
    try:
        probe = folder / ".goup-write-test"
        probe.write_bytes(b"")
        probe.unlink()
        return True
    except OSError:
        return False


def fallback_path(name=NAMES[0]):
    """Where the update goes when the running copy's place can't be used: the user's own app folder
    (name: the app's file name; up to 0.3.7 it was "GoUp Converter")."""
    if sys.platform == "darwin":
        return Path.home() / "Applications" / f"{name}.app"
    if sys.platform == "win32":
        import os
        base = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        return base / "Programs" / name / f"{name}.exe"
    return None


def plan():
    """(target, how) for an update, or None when this isn't a packaged app.

    how: "replace" - the running copy's place is writable;
         "admin"   - macOS folder the user can't write to (e.g. /Applications on a
                     standard account): macOS asks for an administrator password;
         "new"     - the running copy's place is unknown or read-only (a disk image,
                     a protected Windows folder): installs to the user's own app folder."""
    if not getattr(sys, "frozen", False) or not fallback_path():
        return None
    target = installed_path()
    if target and writable(target.parent):
        return target, "replace"
    if target and sys.platform == "darwin":
        return target, "admin"
    return fallback_path(), "new"


def install_admin(new, target):
    """macOS: replaces an app in a folder only an administrator can write to."""
    import shlex
    dest = destination(new, target)
    t, o, n, d = (shlex.quote(str(p)) for p in (target, target.with_name(target.name + OLD), new, dest))
    # the renamed copy is removed here too: a standard user couldn't remove it at the next start
    script = ((f"rm -rf {d} && " if dest != target else "") +
              f"rm -rf {o} && mv {t} {o} && {{ ditto {n} {d} || {{ rm -rf {d}; mv {o} {t}; exit 1; }}; }} && "
              f"{{ xattr -dr com.apple.quarantine {d}; rm -rf {o}; true; }}")
    applescript = 'do shell script "{}" with administrator privileges'.format(
        script.replace("\\", "\\\\").replace('"', '\\"'))
    r = subprocess.run(["osascript", "-e", applescript], capture_output=True, text=True)
    if r.returncode != 0:
        raise RuntimeError("the administrator password wasn't given" if "-128" in r.stderr
                           else (r.stderr.strip() or "the install didn't finish"))
    return dest


def install_new(new, target):
    """Installs into the user's own app folder (replacing an earlier copy there)."""
    target.parent.mkdir(parents=True, exist_ok=True)
    dest = destination(new, target)
    for there in (target, dest, fallback_path(NAMES[1])):   # also a copy there under the old name
        if there and there.exists():
            return install(new, there)
    if sys.platform == "darwin":
        subprocess.run(["ditto", str(new), str(dest)], check=True)
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(dest)], check=False)
    else:
        shutil.copy2(new, dest)
    return dest


def install_planned(new, target, how):
    if how == "admin":
        return install_admin(new, target)
    if how == "new":
        return install_new(new, target)
    return install(new, target)
