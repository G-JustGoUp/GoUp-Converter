"""The watch over USB on Windows, through the Windows Shell: Windows shows a
Garmin watch in This PC as a portable device (MTP), or as a drive for older
watches (Forerunner 645 Music), so no driver or extra library is needed.
Needs pywin32.

Not yet tested on a real Windows PC."""
import tempfile
import time
from pathlib import Path

import pythoncom
import win32com.client

FOF_SILENT, FOF_NOCONFIRMATION, FOF_NOERRORUI = 4, 16, 1024


class WatchError(Exception):
    pass


class Watch:
    def __init__(self, log=print, wait_s=30):
        pythoncom.CoInitialize()
        self.shell = win32com.client.Dispatch("Shell.Application")
        self._tmp = Path(tempfile.mkdtemp(prefix="goup-"))
        start = time.time()
        self.root = None
        while self.root is None:
            self.root = self._find_storage()
            if self.root is None:
                if time.time() - start > wait_s:
                    raise WatchError("No watch found. Connect it by USB and close Garmin Express.")
                log("Waiting for the watch...")
                time.sleep(3)

    def model(self):
        """The watch's name as Windows shows it in This PC."""
        return getattr(self, "_device_name", "")

    def _find_storage(self):
        """The watch's storage: the portable device in This PC that has a GARMIN folder."""
        pc = self.shell.NameSpace(17)
        for dev in pc.Items():
            try:
                f = dev.GetFolder
            except Exception:
                continue
            if f is None:
                continue
            if any(self._name(i).upper() == "GARMIN" for i in f.Items()):   # a USB drive (E:\\GARMIN)
                self._device_name = dev.Name
                return f
            for st in f.Items():
                try:
                    sf = st.GetFolder
                except Exception:
                    continue
                if sf is not None and any(self._name(i).upper() == "GARMIN" for i in sf.Items()):
                    self._device_name = dev.Name
                    return sf
        return None

    @staticmethod
    def _name(item):
        # Explorer may hide file extensions in Name: ask for the real file name
        try:
            n = item.ExtendedProperty("System.FileName")
            if n:
                return n
        except Exception:
            pass
        return item.Name

    @staticmethod
    def _size(item):
        # FolderItem.Size is often 0 for files on a portable device: ask the property system
        try:
            n = item.ExtendedProperty("System.Size")
            if n:
                return int(n)
        except Exception:
            pass
        return int(item.Size or 0)

    def _folder(self, path):
        f = self.root
        for part in [p for p in path.split("/") if p]:
            item = next((i for i in f.Items() if self._name(i).upper() == part.upper()), None)
            if item is None:
                raise WatchError(f"{path}: not found on the watch")
            f = item.GetFolder
        return f

    def _item(self, path):
        folder, name = path.rsplit("/", 1)
        f = self._folder(folder)
        item = next((i for i in f.Items() if self._name(i) == name), None)
        if item is None:
            raise WatchError(f"{path}: not found on the watch")
        return f, item

    def list(self, folder):
        f = self._folder(folder)
        return [(self._name(i), self._size(i)) for i in f.Items() if not i.IsFolder]

    def read(self, path):
        _, item = self._item(path)
        dest = Path(tempfile.mkdtemp(dir=self._tmp))
        self.shell.NameSpace(str(dest)).CopyHere(item, FOF_SILENT | FOF_NOCONFIRMATION | FOF_NOERRORUI)
        name = path.rsplit("/", 1)[1]
        target = dest / name
        last, stable = -1, 0
        for _ in range(600):                      # the copy runs in the background
            time.sleep(0.1)
            size = target.stat().st_size if target.exists() else -1
            stable = stable + 1 if size == last and size >= 0 else 0
            last = size
            if stable >= 5:
                return target.read_bytes()
        raise WatchError(f"{path}: copying from the watch timed out")

    def write(self, folder, name, data):
        src = Path(tempfile.mkdtemp(dir=self._tmp)) / name
        src.write_bytes(data)
        f = self._folder(folder)
        f.CopyHere(str(src), FOF_SILENT | FOF_NOCONFIRMATION | FOF_NOERRORUI)
        for _ in range(600):
            time.sleep(0.1)
            if any(n == name and s in (len(data), 0) for n, s in self.list(folder)):   # 0: size unknown
                return
        raise WatchError(f"{folder}/{name}: copying to the watch timed out")

    def delete(self, path):
        _, item = self._item(path)
        item.InvokeVerbEx("delete")               # Windows may ask to confirm
        folder, name = path.rsplit("/", 1)
        for _ in range(300):
            time.sleep(0.1)
            if all(n != name for n, _ in self.list(folder)):
                return
        raise WatchError(f"{path}: deleting on the watch timed out")

    def close(self):
        pythoncom.CoUninitialize()
