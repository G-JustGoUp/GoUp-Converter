"""The watch over USB on Windows, through the Windows Shell: Windows shows a
Garmin watch in This PC as a portable device (MTP), or as a drive for older
watches (Forerunner 645 Music), so no driver or extra library is needed.
Needs pywin32.

Files are copied and deleted with IFileOperation, like Explorer: each step
finishes before the next, never asks to confirm, and reports errors (Shell's
CopyHere runs in the background and may wait behind a hidden dialog). Each
check re-opens the folder, as Windows may keep showing an old listing.

Not yet tested on a real Windows PC."""
import tempfile
import time
from pathlib import Path

import pythoncom
import win32com.client
from win32com.shell import shell, shellcon

FOF_SILENT, FOF_NOCONFIRMATION, FOF_NOERRORUI = 4, 16, 1024   # for the Shell's CopyHere (fallback)


class WatchError(Exception):
    pass


class Watch:
    def __init__(self, log=print, wait_s=30, stop=None):
        self._log = log
        self._legacy = False         # IFileOperation refused a file on this watch: Shell CopyHere from then on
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
                if stop and stop():
                    raise WatchError("Stopped.")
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

    # IFileOperation -------------------------------------------------------
    @staticmethod
    def _op():
        op = pythoncom.CoCreateInstance(shell.CLSID_FileOperation, None, pythoncom.CLSCTX_ALL,
                                        shell.IID_IFileOperation)
        op.SetOperationFlags(shellcon.FOF_NOCONFIRMATION | shellcon.FOF_SILENT | shellcon.FOF_NOERRORUI
                             | shellcon.FOF_NOCONFIRMMKDIR)
        return op

    @staticmethod
    def _shell_item(path_or_item):
        p = path_or_item if isinstance(path_or_item, str) else path_or_item.Path
        return shell.SHCreateItemFromParsingName(p, None, shell.IID_IShellItem)

    def _run(self, op, what):
        op.PerformOperations()
        if op.GetAnyOperationsAborted():
            raise WatchError(f"{what}: Windows stopped the operation")

    def _wait_for(self, check, seconds, what):
        end = time.time() + seconds
        while time.time() < end:
            pythoncom.PumpWaitingMessages()
            if check():
                return
            time.sleep(0.5)
        raise WatchError(f"{what}: timed out")

    def _refresh(self):
        # a new listing from Windows, not the one it has kept since connecting
        root = self._find_storage()
        if root is not None:
            self.root = root

    # Each operation tries IFileOperation first. Some watches (Forerunner 645 Music,
    # 2026-12-08) make Windows refuse it with "The parameter is incorrect"; then the
    # Shell's CopyHere, which worked on that watch in 0.2.1, is used instead, with
    # waits long enough for a slow watch (a 344 KB copy took over a minute).
    def _fallback(self, e):
        if not self._legacy:
            self._legacy = True
            self._log(f"Windows refused the quick copy ({str(e)[:60]}); using the slower one for this watch.")

    def read(self, path):
        _, item = self._item(path)
        if not self._legacy:
            try:
                dest = Path(tempfile.mkdtemp(dir=self._tmp))
                op = self._op()
                op.CopyItem(self._shell_item(item), self._shell_item(str(dest)), None, None)
                self._run(op, f"{path}: copying from the watch")
                files = [f for f in dest.iterdir() if f.is_file()]
                if files:
                    return files[0].read_bytes()
                raise WatchError(f"{path}: copying from the watch gave no file")
            except pythoncom.com_error as e:
                self._fallback(e)
        return self._read_copyhere(path, item)

    def _read_copyhere(self, path, item):
        dest = Path(tempfile.mkdtemp(dir=self._tmp))
        want = self._size(item)
        self.shell.NameSpace(str(dest)).CopyHere(item, FOF_SILENT | FOF_NOCONFIRMATION | FOF_NOERRORUI)
        target = dest / path.rsplit("/", 1)[1]
        last, stable = -1, 0
        end = time.time() + 600                   # the copy runs in the background
        while time.time() < end:
            pythoncom.PumpWaitingMessages()
            time.sleep(0.1)
            size = target.stat().st_size if target.exists() else -1
            if want and size == want:
                return target.read_bytes()
            stable = stable + 1 if size == last and size > 0 else 0
            last = size
            if stable >= 20:                      # unchanged for 2 s (size unknown)
                return target.read_bytes()
        raise WatchError(f"{path}: copying from the watch timed out")

    def write(self, folder, name, data):
        src = Path(tempfile.mkdtemp(dir=self._tmp)) / name
        src.write_bytes(data)
        f = self._folder(folder)
        if not self._legacy:
            try:
                op = self._op()
                op.CopyItem(self._shell_item(str(src)), self._shell_item(f.Self), name, None)
                self._run(op, f"{folder}/{name}: copying to the watch")
            except pythoncom.com_error as e:
                self._fallback(e)
        if self._legacy:
            f.CopyHere(str(src), FOF_SILENT | FOF_NOCONFIRMATION | FOF_NOERRORUI)

        def there():
            self._refresh()
            return any(n == name and s in (len(data), 0) for n, s in self.list(folder))   # 0: size unknown
        self._wait_for(there, 600, f"{folder}/{name}: copying to the watch")

    def delete(self, path):
        _, item = self._item(path)
        if not self._legacy:
            try:
                op = self._op()
                op.DeleteItem(self._shell_item(item), None)
                self._run(op, f"{path}: deleting on the watch")
            except pythoncom.com_error as e:
                self._fallback(e)
        if self._legacy:
            item.InvokeVerbEx("delete")           # Windows may ask to confirm
        folder, name = path.rsplit("/", 1)

        def gone():
            self._refresh()
            return all(n != name for n, _ in self.list(folder))
        self._wait_for(gone, 120, f"{path}: deleting on the watch")

    def close(self):
        pythoncom.CoUninitialize()
