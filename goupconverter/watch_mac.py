"""The watch over USB on macOS: MTP through kalam (from OpenMTP, MIT licence),
which needs libusb (LGPL 2.1). Both libraries are bundled with the app; when
running from source, an installed OpenMTP's copies are used."""
import ctypes
import json
import sys
import tempfile
import threading
import time
from pathlib import Path

CB = ctypes.CFUNCTYPE(None, ctypes.c_char_p)


def _library():
    here = Path(getattr(sys, "_MEIPASS", Path(__file__).parent))
    for p in (here / "lib" / "kalam.dylib", here / "goupconverter" / "lib" / "kalam.dylib",
              Path("/Applications/OpenMTP.app/Contents/Resources/bin/arm64/kalam.dylib"),
              Path("/Applications/OpenMTP.app/Contents/Resources/bin/x64/kalam.dylib")):
        if p.exists():
            return str(p)
    raise RuntimeError("The USB library (kalam.dylib) is missing.")


class WatchError(Exception):
    pass


class Watch:
    """A connected Garmin watch. macOS asks once to allow the accessory: connecting
    keeps trying for about 30 s so there is time to click Allow."""

    def __init__(self, log=print, wait_s=30, stop=None):
        self.lib = ctypes.CDLL(_library())
        self._keep = []
        self._tmp = Path(tempfile.mkdtemp(prefix="goup-"))
        start = time.time()
        while True:
            try:
                self._call("Initialize")
                break
            except WatchError as e:
                if time.time() - start > wait_s:
                    raise WatchError("No watch found. Connect it by USB, close OpenMTP and Garmin Express, "
                                     "and click Allow if macOS asks.") from e
                if stop and stop():
                    raise WatchError("Stopped.") from e
                log("Waiting for the watch... (click Allow if macOS asks)")
                time.sleep(3)
        storages = self._call("FetchStorages")
        s0 = storages[0] if isinstance(storages, list) else storages
        self.storage = s0.get("id") or s0.get("storageId") or s0.get("Sid")

    def _call(self, name, arg=None, progress=False):
        result, done = {}, threading.Event()

        def on_done(p):
            result["v"] = json.loads(p.decode()) if p else {}
            done.set()

        cb_done, cb_none = CB(on_done), CB(lambda p: None)
        self._keep += [cb_done, cb_none]
        args = [] if arg is None else [json.dumps(arg).encode()]
        args += [cb_none, cb_none, cb_done] if progress else [cb_done]
        getattr(self.lib, name)(*args)
        if not done.wait(300):
            raise WatchError(f"{name}: no answer from the watch")
        r = result["v"]
        if isinstance(r, dict) and r.get("error"):
            raise WatchError(f"{name}: {r.get('errorType', '')} {r['error']}")
        return r.get("data") if isinstance(r, dict) else r

    def model(self):
        """The watch's name as it reports it over USB, e.g. 'fēnix 7 Pro Sapphire Solar'."""
        info = self._call("FetchDeviceInfo") or {}
        mtp = info.get("mtpDeviceInfo") if isinstance(info, dict) else None
        return (mtp or {}).get("Model") or (mtp or {}).get("model") or ""

    def list(self, folder):
        """[(name, size)] of the files in a folder such as /GARMIN/Activity."""
        items = self._call("Walk", {"storageId": self.storage, "fullPath": folder, "recursive": False,
                                    "skipDisallowedFiles": False, "skipHiddenFiles": True}) or []
        return [(f["name"], f.get("size") or 0) for f in items if not f.get("isFolder")]

    def read(self, path):
        """A file's bytes. Never call it for an empty file: that breaks the USB session."""
        dest = Path(tempfile.mkdtemp(dir=self._tmp))
        self._call("DownloadFiles", {"storageId": self.storage, "sources": [path], "destination": str(dest),
                                     "preprocessFiles": False}, progress=True)
        return (dest / path.rsplit("/", 1)[1]).read_bytes()

    def write(self, folder, name, data):
        src = Path(tempfile.mkdtemp(dir=self._tmp)) / name
        src.write_bytes(data)
        self._call("UploadFiles", {"storageId": self.storage, "sources": [str(src)], "destination": folder,
                                   "preprocessFiles": False}, progress=True)

    def delete(self, path):
        self._call("DeleteFile", {"storageId": self.storage, "files": [path]})

    def close(self):
        try:
            self._call("Dispose")
        except WatchError:
            pass
