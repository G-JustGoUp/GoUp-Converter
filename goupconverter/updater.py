"""Updates GoUp Converter from its GitHub releases.

At start the app asks GitHub for the newest release (nothing is sent but the
app's version in the User-Agent). If it is newer, the window offers to update:
the app downloads the zip for this computer, checks it against GitHub's SHA-256
digest, puts the new version where the running one is and starts it.

Downloaded by the app itself, the new version isn't marked as coming from a
browser, so macOS and Windows open it without their "unknown app" warnings.

The running app is renamed, not deleted (macOS and Windows both allow that);
the new version removes the renamed copy at its next start."""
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
        app = exe.parents[2]                       # GoUp Converter.app/Contents/MacOS/GoUp Converter
        return app if app.suffix == ".app" else None
    if sys.platform == "win32":
        return exe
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
        new = out / "GoUp Converter.app"
        # A copy that was itself downloaded in a browser passes macOS's download mark on
        # to what it downloads; the update is checked against GitHub's SHA-256 above, so
        # it may open without the "could not verify" message (as Sparkle updaters do)
        subprocess.run(["xattr", "-dr", "com.apple.quarantine", str(new)], check=False)
    else:
        with zipfile.ZipFile(zpath) as z:
            z.extractall(out)
        new = out / "GoUp Converter.exe"
    if not new.exists():
        raise RuntimeError("the download has no app in it")
    return new


def install(new, target):
    """Moves the running version aside, puts the new one in its place. Returns the new path."""
    old = target.with_name(target.name + OLD)
    if old.exists():
        shutil.rmtree(old) if old.is_dir() else old.unlink()
    target.rename(old)
    try:
        if sys.platform == "darwin":
            subprocess.run(["ditto", str(new), str(target)], check=True)
        else:
            shutil.copy2(new, target)
    except Exception:
        if target.exists():
            shutil.rmtree(target) if target.is_dir() else target.unlink()
        old.rename(target)                         # put the running version back
        raise
    return target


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
    old = target.with_name(target.name + OLD)
    try:
        if old.is_dir():
            shutil.rmtree(old)
        elif old.exists():
            old.unlink()
    except OSError:
        pass                                       # still in use: next start


def can_install():
    target = installed_path()
    if not target:
        return False
    try:
        probe = target.parent / ".goup-write-test"
        probe.write_bytes(b"")
        probe.unlink()
        return True
    except OSError:
        return False
