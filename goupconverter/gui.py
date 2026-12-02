"""The GoUp Converter window: one button, and what happened."""
import queue
import subprocess
import sys
import threading
import tkinter as tk
from pathlib import Path
from tkinter import scrolledtext

from . import __version__, core

STEPS = ("1. On the watch, in JustGoUp: Settings › Save to › GoUp Converter.\n"
         "2. Climb, and save your sessions as usual.\n"
         "3. Connect the watch by USB and click Import.\n"
         "4. Unplug the watch and sync it: the sessions appear in Garmin Connect,\n"
         "    with one route per boulder.")
BG, FG = "#f2f2f2", "#1a1a1a"      # fixed colours, the same in light and dark mode


class App:
    def __init__(self, root):
        self.root = root
        root.title("GoUp Converter")
        root.minsize(520, 380)
        root.configure(bg=BG)
        try:   # the climber icon in the title bar / taskbar
            self.icon = tk.PhotoImage(file=str(Path(__file__).with_name("icon.png")))
            root.iconphoto(True, self.icon)
        except tk.TclError:
            pass
        self.q = queue.Queue()
        tk.Label(root, text="GoUp Converter", font=("Helvetica", 18, "bold"), bg=BG, fg=FG).pack(pady=(14, 2))
        tk.Label(root, text=STEPS, justify="left", bg=BG, fg=FG).pack(padx=16, pady=6, anchor="w")
        row = tk.Frame(root, bg=BG)
        row.pack(pady=4)
        self.button = tk.Button(row, text="Import from watch", width=20, command=self.start)
        self.button.pack(side="left", padx=4)
        tk.Button(row, text="Show activities", command=self.show_folder).pack(side="left", padx=4)
        self.out = scrolledtext.ScrolledText(root, height=12, state="disabled", bg="white", fg=FG,
                                             highlightthickness=0)
        self.out.pack(fill="both", expand=True, padx=12, pady=(6, 4))
        tk.Label(root, text=f"Version {__version__}", bg=BG, fg="gray").pack(pady=(0, 6))
        root.after(100, self.poll)

    def log(self, text):
        self.q.put(text)

    def poll(self):
        while not self.q.empty():
            item = self.q.get()
            if item is None:
                self.button.config(state="normal")
                continue
            self.out.config(state="normal")
            self.out.insert("end", item + "\n")
            self.out.see("end")
            self.out.config(state="disabled")
        self.root.after(100, self.poll)

    def start(self):
        self.button.config(state="disabled")
        threading.Thread(target=self.work, daemon=True).start()

    def work(self):
        watch = None
        try:
            self.log("Connecting to the watch...")
            watch = core.open_watch(log=self.log)
            core.run(watch, log=self.log)
        except Exception as e:
            self.log(f"Problem: {e}")
        finally:
            if watch:
                watch.close()
            self.q.put(None)

    def show_folder(self):
        d = core.data_dir() / "activities"
        d.mkdir(exist_ok=True)
        subprocess.Popen(["explorer" if sys.platform == "win32" else "open", str(d)])


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()
