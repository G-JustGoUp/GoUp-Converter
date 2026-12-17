"""The JustDashboards converter window: one button, and what happened."""
import json
import queue
import subprocess
import sys
import threading
import time
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import messagebox, scrolledtext, ttk

from . import __version__, core, editor, export, share, theme, updater

STEPS = ("1. On the watch, in JustGoUp: Settings › Save to › MyStuff\n"
         "    (called GoUp in older versions).\n"
         "2. Climb, and save your sessions as usual.\n"
         "3. Connect the watch by USB and click Import.\n"
         "4. Unplug the watch and sync it: the sessions appear in Garmin Connect,\n"
         "    with one route per boulder.")
from .theme import BG, FG, FIELD, HINT_BG, MUTED, RED, SELECT
HINTS = {
    "Import from watch": "Takes the new sessions from the connected watch, builds each one\n"
                         "with one route per boulder and copies it back to the watch.\n"
                         "Sync the watch afterwards to send them to Garmin Connect.\n"
                         "Needs the watch connected.",
    "Edit sessions": "Correct sessions before they go to Garmin Connect: a boulder's grade,\n"
                     "Sent or Fell, or a boulder that was split in two. Needs the watch connected.",
    "Show activities folder": "Opens the folder with a copy of every activity file built so far.",
    "Export to CSV/JSON": "Saves the sessions not exported yet as a CSV file\n"
              "(one row per attempt) and a JSON file.",
    "Help make it better": "Share anonymised session data with the developer, so JustGoUp\n"
                           "gets better at detecting landings: fewer false stops and missed landings.",
    "update": "Downloads the new version, checks it and restarts the app.",
}


class Hint:
    """A short explanation shown while the mouse rests on a widget."""
    def __init__(self, widget, text, delay=500):
        self.widget, self.text, self.delay = widget, text, delay
        self.tip = self.job = None
        widget.bind("<Enter>", self.schedule, add="+")
        widget.bind("<Leave>", self.hide, add="+")
        widget.bind("<ButtonPress>", self.hide, add="+")

    def schedule(self, _=None):
        self.hide()
        self.job = self.widget.after(self.delay, self.show)

    def show(self):
        w = self.widget
        self.tip = tk.Toplevel(w)
        self.tip.wm_overrideredirect(True)
        self.tip.wm_geometry(f"+{w.winfo_rootx()}+{w.winfo_rooty() + w.winfo_height() + 4}")
        tk.Label(self.tip, text=self.text, justify="left", bg=HINT_BG, fg=FG, relief="solid",
                 borderwidth=1, padx=6, pady=4).pack()

    def hide(self, _=None):
        if self.job:
            self.widget.after_cancel(self.job)
            self.job = None
        if self.tip:
            self.tip.destroy()
            self.tip = None


class App:
    def __init__(self, root):
        self.root = root
        root.title("JustDashboards")
        root.minsize(520, 380)
        root.configure(bg=BG)
        theme.apply(root)
        try:   # the JustDashboards icon in the title bar / taskbar
            self.icon = tk.PhotoImage(file=str(Path(__file__).with_name("icon.png")))
            root.iconphoto(True, self.icon)
        except tk.TclError:
            pass
        self.q = queue.Queue()
        self.edit_busy = False                                    # the watch is being read
        self.editor = None
        self.attached = None                                      # a watch on USB (None: can't tell)
        tk.Label(root, text="JustDashboards", font=("Helvetica", 18, "bold"), bg=BG, fg=FG).pack(pady=(14, 2))
        tk.Label(root, text=STEPS, justify="left", bg=BG, fg=FG).pack(padx=16, pady=6, anchor="w")
        row = tk.Frame(root, bg=BG)
        row.pack(pady=4)
        buttons = (("Import from watch", self.start, "bold"), ("Edit sessions", self.open_editor, "normal"),
                   ("Show activities folder", self.show_folder, "normal"),
                   ("Export to CSV/JSON", self.export, "normal"), ("Help make it better", self.open_share, "bold"))
        bold = tkfont.nametofont("TkDefaultFont").copy()            # the system button font, bold
        bold.configure(weight="bold")
        for col, (text, command, weight) in enumerate(buttons):
            b = tk.Button(row, text=text, command=command, **({"font": bold} if weight == "bold" else {}))
            b.grid(row=0, column=col, padx=4, sticky="ew")
            row.grid_columnconfigure(col, uniform="main")             # all the same width
            Hint(b, HINTS[text])
            if col == 0:
                self.button = b
            if col == 1:
                self.edit_button = b
        self.out = scrolledtext.ScrolledText(root, height=12, state="disabled", bg=FIELD, fg=FG,
                                             highlightthickness=0)
        self.out.pack(fill="both", expand=True, padx=12, pady=(6, 4))
        bottom = tk.Frame(root, bg=BG)
        bottom.pack(pady=(0, 6))
        tk.Label(bottom, text=f"Version {__version__}", bg=BG, fg=MUTED).pack(side="left")
        self.update_button = tk.Button(bottom, command=self.update)   # shown when a newer version exists
        Hint(self.update_button, HINTS["update"])
        self.update_info = None
        root.after(100, self.poll)
        updater.clean_old()
        threading.Thread(target=self.check_update, daemon=True).start()
        threading.Thread(target=self.watch_usb, daemon=True).start()

    # updates ---------------------------------------------------------------
    def check_update(self):
        try:
            info = updater.check()
        except Exception:
            return                                   # offline or GitHub unreachable: try next start
        if info:
            self.q.put(("update", info))

    def update(self):
        info = self.update_info
        plan = updater.plan()
        if not plan:
            if messagebox.askyesno("Update", f"Version {info['version']} is available. This copy can't update "
                                   "itself (it isn't the packaged app). Open the download page?", parent=self.root):
                import webbrowser
                webbrowser.open(info["page"])
            return
        target, how = plan
        extra = {"admin": " macOS asks for an administrator password to replace it.",
                 "new": f" It goes to {target.parent}, as this copy's folder can't be changed."}.get(how, "")
        if not messagebox.askyesno("Update", f"Update to version {info['version']}?{extra} The app restarts "
                                   "when it's done.", parent=self.root):
            return
        self.update_plan = plan
        self.update_button.config(state="disabled")
        self.button.config(state="disabled")
        threading.Thread(target=self.do_update, args=(info,), daemon=True).start()

    def do_update(self, info):
        try:
            self.log(f"Downloading version {info['version']}...")
            new = updater.download(info, log=self.log)
            self.log("Installing...")
            target = updater.install_planned(new, *self.update_plan)
            self.log(f"Done ({target}). Restarting...")
            updater.launch(target)
            self.q.put(("quit", None))
        except Exception as e:
            self.log(f"Update failed ({e}). This version keeps working; "
                     f"the new one is also at {info['page']}")
            self.q.put(None)

    def log(self, text):
        self.q.put(text)

    def poll(self):
        while not self.q.empty():
            item = self.q.get()
            if item is None:
                self.edit_state()
                if self.update_info:
                    self.update_button.config(state="normal")
                continue
            if isinstance(item, tuple):
                kind, info = item
                if kind == "quit":
                    self.root.destroy()
                    return
                if kind == "watch":
                    self.attached = info
                    self.edit_state()
                    continue
                self.update_info = info
                self.update_button.config(text=f"Update to {info['version']}")
                self.update_button.pack(side="left", padx=8)
                item = f"Version {info['version']} is available: click \"Update to {info['version']}\" below."
            self.out.config(state="normal")
            self.out.insert("end", item + "\n")
            self.out.see("end")
            self.out.config(state="disabled")
        self.root.after(100, self.poll)

    def watch_usb(self):
        """Every 2 s: is a watch plugged in? Import and Edit sessions need one."""
        last = "unset"
        while True:
            now = self.attached if self.edit_busy else core.watch_attached()
            if now != last:
                self.q.put(("watch", now))
                last = now
            time.sleep(2)

    def edit_state(self):
        """Import and Edit sessions need a watch on USB and nothing else using it."""
        on = "normal" if self.attached is not False and not self.edit_busy else "disabled"
        self.button.config(state=on)
        self.edit_button.config(state=on)

    def open_editor(self):
        if self.editor and not self.editor.closed:              # already open: bring it forward
            self.editor.w.deiconify()
            self.editor.w.lift()
            self.editor.w.focus_force()
            return
        if self.edit_busy:
            self.log("The watch is busy (an import, or a window that was just closed). Try again in a few seconds.")
            return
        self.edit_busy = True                                     # one program at a time on the watch
        self.button.config(state="disabled")
        self.editor = editor.EditWindow(self)
        self.watch_free()

    def watch_free(self):
        """Import is allowed again once the editor has finished reading the watch."""
        if self.edit_busy:
            self.root.after(300, self.watch_free)
        else:
            self.edit_state()

    def start(self):
        if self.edit_busy or self.attached is False:
            return
        self.edit_busy = True
        self.edit_button.config(state="disabled")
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
            self.edit_busy = False
            self.q.put(None)

    def export(self):
        paths = export.write(core.data_dir())
        if not paths:
            kept = core.data_dir() / "sessions"
            text = ("Nothing new to export: every imported session is already in an earlier export."
                    if kept.exists() and any(kept.glob("*.json"))
                    else "Nothing to export yet: import sessions from the watch first.")
            messagebox.showinfo("Export to CSV/JSON", text, parent=self.root)
            return
        self.log(f"Exported {paths[2]} new session(s): {paths[0].name} (one row per attempt) and {paths[1].name}.")
        subprocess.Popen(["explorer" if sys.platform == "win32" else "open", str(paths[0].parent)])

    def show_folder(self):
        d = core.data_dir() / "activities"
        d.mkdir(exist_ok=True)
        subprocess.Popen(["explorer" if sys.platform == "win32" else "open", str(d)])


    def open_share(self):
        records = core.unshared()
        if not records:
            kept = core.data_dir() / "sessions"
            if kept.exists() and any(kept.glob("*.json")):
                text = "All imported sessions are already shared. New ones can be shared after their import."
            else:
                text = ("Nothing to share yet. A session can be shared once its import has finished, "
                        "with the activity copied to the watch.")
            messagebox.showinfo("Help make it better", text, parent=self.root)
            return
        ShareWindow(self.root, records, self.log)


class ShareWindow:
    """What would be sent, and why, before anything is sent."""

    def __init__(self, parent, records, log):
        self.records, self.log = records, log
        self.shares = share.build(records, __version__)
        w = self.win = tk.Toplevel(parent, bg=BG)
        w.title("Help make it better")
        w.minsize(1000, 680)
        style = ttk.Style(w)
        style.configure("Share.Treeview", background=FIELD, fieldbackground=FIELD, foreground=FG, rowheight=22)
        style.map("Share.Treeview", background=[("selected", SELECT)], foreground=[("selected", FG)])
        style.configure("Share.Treeview.Heading", background=BG, foreground=FG)
        intro = ("Your sessions can help improve JustGoUp's landing detection: false stops, missed landings.\n"
                 "This is everything that would be sent, and why. Nothing is sent until you click Send.")
        tk.Label(w, text=intro, justify="left", bg=BG, fg=FG).pack(anchor="w", padx=12, pady=(12, 6))

        tk.Label(w, text="What is sent, and why", font=("Helvetica", 13, "bold"), bg=BG, fg=FG).pack(anchor="w", padx=12)
        fields = ttk.Treeview(w, columns=("field", "why"), show="headings", height=len(share.FIELDS),
                              style="Share.Treeview")
        fields.heading("field", text="Field")
        fields.heading("why", text="Why")
        fields.column("field", width=360, anchor="w")
        fields.column("why", width=610, anchor="w")
        for name, why in share.FIELDS:
            fields.insert("", "end", values=(name, why))
        fields.pack(fill="x", padx=12)
        # "What we DO NOT collect: ...", with DO NOT in bold red
        never = tk.Text(w, height=2, wrap="word", bg=BG, fg=FG, relief="flat", borderwidth=0,
                        highlightthickness=0, font=("Helvetica", 11), cursor="arrow")
        never.tag_configure("no", foreground=RED, font=("Helvetica", 11, "bold"))
        head, rest = share.NEVER.split("DO NOT", 1)
        never.insert("end", head)
        never.insert("end", "DO NOT", "no")
        never.insert("end", rest)
        never.config(state="disabled")
        never.pack(fill="x", padx=12, pady=(6, 8))

        tk.Label(w, text=f"Your data: {len(records)} session(s)", font=("Helvetica", 13, "bold"), bg=BG, fg=FG).pack(anchor="w", padx=12)
        cols = ("n", "watch", "minutes", "attempts", "auto", "false", "caught")
        heads = ("#", "Watch family", "Minutes", "Attempts", "Auto-stops", "False stops", "Caught impacts")
        table = ttk.Treeview(w, columns=cols, show="headings", height=min(6, len(records)), style="Share.Treeview")
        for c, h in zip(cols, heads):
            table.heading(c, text=h)
            table.column(c, width=95, anchor="center")
        for n, r in enumerate(records, 1):
            a = share.anonymise(r["session"])
            codes = [e[1] for e in a["events"]]
            logged = bool(codes)      # sessions from before JustGoUp 1.0.2 have no event log
            table.insert("", "end", values=(n, r["family"], a["minutes"], len(a["attempts"]),
                                            sum(1 for x in a["attempts"] if x[2] == "landing"),
                                            codes.count("K") if logged else "–", codes.count("I") if logged else "–"))
        table.pack(fill="x", padx=12)

        tk.Label(w, text="Exactly what is sent:", bg=BG, fg=FG).pack(anchor="w", padx=12, pady=(8, 0))
        raw = scrolledtext.ScrolledText(w, height=10, bg=FIELD, fg=FG, highlightthickness=0)
        raw.insert("end", "\n\n".join(json.dumps(s, ensure_ascii=False, indent=1) for s in self.shares))
        raw.config(state="disabled")
        raw.pack(fill="both", expand=True, padx=12)

        row = tk.Frame(w, bg=BG)
        row.pack(pady=10)
        self.send_btn = tk.Button(row, text="Send", width=12, command=self.send)
        self.send_btn.pack(side="left", padx=6)
        tk.Button(row, text="Cancel", width=12, command=w.destroy).pack(side="left", padx=6)

    def send(self):
        self.send_btn.config(state="disabled")
        try:
            for s in self.shares:
                share.send(s)
        except Exception as e:
            messagebox.showerror("Help make it better", f"Sending failed: {e}\nNothing is marked as shared; try again later.",
                                 parent=self.win)
            self.send_btn.config(state="normal")
            return
        core.mark_shared([r["id"] for r in self.records])
        self.log(f"Shared {len(self.records)} session(s). Thank you!")
        messagebox.showinfo("Help make it better", "Sent. Thank you!", parent=self.win)
        self.win.destroy()


def main():
    root = tk.Tk()
    App(root)
    # macOS: a Tk window that opens without focus stays blank until clicked.
    # Draw now, come to the front and take focus.
    root.update_idletasks()
    root.lift()
    root.attributes("-topmost", True)
    root.after(300, lambda: root.attributes("-topmost", False))
    root.focus_force()
    root.after(100, root.update)
    root.mainloop()
