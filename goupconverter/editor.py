"""Edit sessions: the sessions waiting on the watch on the left, the chosen
session's boulders and attempts on the right. Corrects a boulder's grade, an
attempt's Sent / Fell, and merges boulders climbed one after the other.
Every change can be undone. Save to watch writes the changes into JustGoUp's
settings file on the watch; saved or not, they are used at the next import."""
import datetime
import threading
import tkinter as tk
from tkinter import messagebox, ttk

from . import core, edits, sessions

from .theme import BG, FG, FIELD, MUTED, SELECT


def grade_names(line, circuits):
    head = line.split("|")[2].split(",") if line.count("|") >= 2 else []
    scale = int(head[15]) if len(head) > 15 and head[15].isdigit() else 0
    return sessions.FONT if scale == 0 else sessions.VSCALE if scale == 1 else circuits


class EditWindow:
    def __init__(self, app):
        self.app = app
        self.state = core.data_dir()
        self.found, self.circuits, self.session = [], [], None
        w = self.w = tk.Toplevel(app.root)
        w.title("Edit sessions")
        w.configure(bg=BG)
        w.minsize(1000, 560)
        self.closed = False
        self.saving = False
        w.protocol("WM_DELETE_WINDOW", self.close)
        self.status = tk.Label(w, text="Reading the sessions on the watch...", bg=BG, fg=FG, anchor="w")
        self.status.pack(fill="x", padx=12, pady=(10, 4))

        panes = tk.PanedWindow(w, orient="horizontal", sashwidth=6, bg=BG)
        panes.pack(fill="both", expand=True, padx=12, pady=4)
        left = tk.Frame(panes, bg=BG)
        tk.Label(left, text="Sessions on the watch", bg=BG, fg=FG, font=("Helvetica", 13, "bold")).pack(anchor="w")
        self.list = tk.Listbox(left, exportselection=False, activestyle="none", bg=FIELD, fg=FG,
                               highlightthickness=0, width=48, selectbackground=SELECT,
                               selectforeground=FG)
        self.list.pack(fill="both", expand=True, pady=(4, 0))
        self.list.bind("<<ListboxSelect>>", lambda _: self.pick())
        panes.add(left, minsize=330)

        right = tk.Frame(panes, bg=BG)
        tk.Label(right, text="Boulders and attempts", bg=BG, fg=FG, font=("Helvetica", 13, "bold")).pack(anchor="w")
        style = ttk.Style(w)                       # light like the rest of the window, also in dark mode
        style.configure("Edit.Treeview", background=FIELD, fieldbackground=FIELD, foreground=FG, rowheight=24)
        style.map("Edit.Treeview", background=[("selected", SELECT)], foreground=[("selected", FG)])
        style.configure("Edit.Treeview.Heading", background=BG, foreground=FG)
        cols = ("grade", "result", "ended", "climb")
        self.tree = ttk.Treeview(right, columns=cols, selectmode="extended", style="Edit.Treeview")
        for c, text, width in (("#0", "Boulder / try", 150), ("grade", "Grade", 80), ("result", "Result", 80),
                               ("ended", "Ended by", 90), ("climb", "Climb", 70)):
            self.tree.heading(c, text=text)
            self.tree.column(c, width=width, anchor="w" if c == "#0" else "center")
        self.tree.pack(fill="both", expand=True, pady=(4, 0))
        self.tree.bind("<<TreeviewSelect>>", lambda _: self.selected())
        panes.add(right, minsize=450)

        bar = tk.Frame(w, bg=BG)
        bar.pack(fill="x", padx=12, pady=(6, 2))
        tk.Label(bar, text="Grade:", bg=BG, fg=FG).pack(side="left")
        self.grade = tk.Button(bar, text="", width=8, command=self.grade_menu, state="disabled",
                               highlightbackground=BG)          # opens the list of grades
        self.grade.pack(side="left", padx=(4, 12))
        self.sent = tk.Button(bar, text="Sent", width=8, command=lambda: self.set_result(True))
        self.fell = tk.Button(bar, text="Fell", width=8, command=lambda: self.set_result(False))
        self.merge_btn = tk.Button(bar, text="Merge boulders", command=self.merge)
        self.split_btn = tk.Button(bar, text="Split boulder", command=self.split)
        self.delete_btn = tk.Button(bar, text="Delete try", command=self.delete)
        for b in (self.sent, self.fell, self.merge_btn, self.split_btn, self.delete_btn):
            b.pack(side="left", padx=3)
            b.config(highlightbackground=BG)
        self.save_btn = tk.Button(bar, text="Save to watch", command=self.save, highlightbackground=BG)
        self.save_btn.pack(side="right", padx=(12, 3))
        self.reset_btn = tk.Button(bar, text="Reset session", command=self.reset)
        self.undo_btn = tk.Button(bar, text="Undo", width=8, command=self.undo)
        self.reset_btn.pack(side="right", padx=3)
        self.reset_btn.config(highlightbackground=BG)
        self.undo_btn.config(highlightbackground=BG)
        self.undo_btn.pack(side="right", padx=3)
        tk.Label(w, text="Select a boulder to change its grade, or two or more next to each other to merge them. Select "
                         "tries to mark them Sent or Fell or delete them (a \"climb\" that wasn't one),\nor one try to "
                         "split its boulder in two there: that try starts the second boulder. Save to watch writes your changes into the "
                         "sessions on the watch. Until then they are kept on this computer; either way the next "
                         "import uses them.",
                 justify="left", bg=BG, fg=MUTED).pack(anchor="w", padx=12, pady=(2, 10))
        self.buttons(False)
        self.save_btn.config(state="disabled")
        threading.Thread(target=self.read, daemon=True).start()

    # reading the watch ------------------------------------------------------------
    def read(self):
        watch = None
        try:
            watch = core.open_watch(log=self.waiting, stop=lambda: self.closed)
            _, settings = core.read_watch(watch)
            done = core.imported_ids(self.state)
            found = [s for s in core.sessions_in(settings) if s["id"] not in done]
            result = (found, core.circuits_of(settings), None)
        except Exception as e:
            result = ([], [], e)
        finally:
            if watch:
                watch.close()
            self.app.edit_busy = False
        if not self.closed:
            self.w.after(0, lambda: self.show(*result))

    def unsaved(self):
        return [s for s in self.found if edits.unsaved(self.state, s["watch_line"])]

    def close(self):
        if self.saving:
            self.status.config(text="Saving to the watch: the window closes when it's done.")
            self.then_close = True
            return
        if not self.closed and self.unsaved():
            ans = messagebox.askyesnocancel(
                "Edit sessions", "Save your changes to the watch before closing?\n\nIf not, they stay on this "
                "computer and the next import still uses them.", parent=self.w)
            if ans is None:
                return
            if ans:
                self.save(then_close=True)
                return
        self.closed = True                               # stops waiting for the watch
        self.w.destroy()

    # saving to the watch ------------------------------------------------------------
    def save(self, then_close=False):
        if self.app.edit_busy:
            self.status.config(text="The watch is busy (an import is running). Try again when it has finished.")
            return
        self.saving, self.then_close = True, then_close
        self.app.edit_busy = True                       # one program at a time on the watch
        self.app.edit_state()
        self.app.watch_free()
        self.selected()
        self.status.config(text="Saving your changes to the watch...")
        threading.Thread(target=self.write_watch, daemon=True).start()

    def write_watch(self):
        watch = None
        try:
            watch = core.open_watch(log=self.waiting)
            n = core.save_edits(watch, log=self.waiting)
            _, settings = core.read_watch(watch)
            done = core.imported_ids(self.state)
            result = ([s for s in core.sessions_in(settings) if s["id"] not in done],
                      core.circuits_of(settings), None, n)
        except Exception as e:
            result = (None, None, e, 0)
        finally:
            if watch:
                watch.close()
            self.app.edit_busy = False
        if not self.closed:
            self.w.after(0, lambda: self.saved(*result))

    def saved(self, found, circuits, error, n):
        self.saving = False
        if error:
            self.status.config(text=f"Couldn't save to the watch: {str(error).rstrip('.')}. Your changes are still kept on this "
                                    "computer and used at the next import.")
            self.selected()
            return
        sid = self.session["id"] if self.session else None
        self.found, self.circuits = found, circuits
        if self.then_close:
            self.close()
            return
        self.status.config(text=f"Saved: {n} session(s) changed on the watch." if n
                           else "The watch already has all your changes.")
        self.fill_list()
        self.list.selection_clear(0, "end")
        pos = next((i for i, s in enumerate(found) if s["id"] == sid), len(found) - 1)
        if found:
            self.list.selection_set(pos)
            self.pick(list(self.tree.selection()))
        else:
            self.tree.delete(*self.tree.get_children())
            self.session = None
            self.selected()

    def waiting(self, text):
        if not self.closed:
            self.w.after(0, lambda: None if self.closed else self.status.config(text=text))

    def show(self, found, circuits, error):
        if self.closed:
            return
        if error:
            self.status.config(text=f"Couldn't read the watch: {error}")
            return
        self.found, self.circuits = found, circuits
        if not found:
            self.status.config(text="No sessions waiting on the watch: there is nothing to edit.")
            return
        self.status.config(text=f"{len(found)} session(s) waiting on the watch. Pick one to see its boulders.")
        self.fill_list()
        self.list.selection_set(len(found) - 1)          # the newest
        self.pick()

    def fill_list(self):
        sel = self.list.curselection()
        self.list.delete(0, "end")
        for s in self.found:
            t = datetime.datetime.fromtimestamp(s["start"] + s["tz"], datetime.timezone.utc)
            mark = ("  · changed, not saved" if edits.unsaved(self.state, s["watch_line"])
                    else "  · edited, saved" if edits.edited(self.state, s["id"]) else "")
            self.list.insert("end", f"{t:%a %d %b %H:%M} · {s['place'] or 'no place'} · "
                                    f"{len(s['attempts'])} tries{mark}")
        for i in sel:
            self.list.selection_set(i)

    # the chosen session -----------------------------------------------------------
    def pick(self, keep=None):
        sel = self.list.curselection()
        if not sel:
            return
        raw = self.found[sel[0]]["watch_line"]
        self.session = sessions.parse_line(edits.current(self.state, raw), self.circuits)
        self.session["watch_line"] = raw
        self.tree.delete(*self.tree.get_children())
        att = self.session["attempts"]
        _, fields = edits.split(self.session["line"])
        for pos, (_, idx) in enumerate(edits.boulders(fields)):
            sent = any(att[i]["result"] != "Fell" for i in idx)
            proj = att[idx[0]]["project"]
            label = f"Boulder {pos + 1}" + (f" ({proj['colour']} project)" if proj else "")
            self.tree.insert("", "end", iid=f"b{pos}", text=label, open=True,
                             values=(att[idx[0]]["grade"], "Sent" if sent else "Not sent",
                                     f"{len(idx)} {'try' if len(idx) == 1 else 'tries'}", ""))
            for n, i in enumerate(idx, 1):
                a = att[i]
                self.tree.insert(f"b{pos}", "end", iid=f"a{i}", text=f"Try {n}",
                                 values=(a["grade"], a["result"], a["ended_by"], f"{a['climb_ms'] / 1000:.0f} s"))
        if keep:
            keep = [k for k in keep if self.tree.exists(k)]
            self.tree.selection_set(keep)
            if keep:
                self.tree.see(keep[0])
        self.selected()
        self.fill_list()

    def picked(self):
        """(boulder positions, attempt indexes) of the selection; a boulder row counts as all its tries."""
        bs, att = set(), set()
        for iid in self.tree.selection():
            if iid.startswith("b"):
                bs.add(int(iid[1:]))
                att.update(int(c[1:]) for c in self.tree.get_children(iid))
            else:
                att.add(int(iid[1:]))
                bs.add(int(self.tree.parent(iid)[1:]))
        return sorted(bs), sorted(att)

    def buttons(self, on):
        for b in (self.sent, self.fell, self.merge_btn, self.split_btn, self.delete_btn):
            b.config(state="normal" if on else "disabled")

    def selected(self):
        if self.saving:
            for b in (self.sent, self.fell, self.merge_btn, self.split_btn, self.delete_btn, self.grade,
                      self.undo_btn, self.reset_btn, self.save_btn):
                b.config(state="disabled")
            return
        self.save_btn.config(state="normal" if self.unsaved() else "disabled")
        rows = self.tree.selection() if self.session else ()
        boulder_rows = [r for r in rows if r.startswith("b")]
        try_rows = [r for r in rows if r.startswith("a")]
        # Sent / Fell: only tries selected; grade: exactly one boulder; merge: two or more boulders
        self.buttons(bool(try_rows) and not boulder_rows)
        self.merge_btn.config(state="normal" if len(boulder_rows) >= 2 and not try_rows else "disabled")
        # split: one try that isn't its boulder's first (that try starts the second boulder)
        one = try_rows[0] if len(try_rows) == 1 and not boulder_rows else None
        can_split = one is not None and self.tree.get_children(self.tree.parent(one))[0] != one
        self.split_btn.config(state="normal" if can_split else "disabled")
        if len(boulder_rows) == 1 and not try_rows:
            first = self.tree.get_children(boulder_rows[0])[0]
            self.grade.config(state="normal", text=self.session["attempts"][int(first[1:])]["grade"] + "  ▾")
        else:
            self.grade.config(state="disabled", text="")
        has = self.session and edits.edited(self.state, self.session["id"])
        self.undo_btn.config(state="normal" if has else "disabled")
        self.reset_btn.config(state="normal" if has else "disabled")

    # edits --------------------------------------------------------------------------
    def change(self, edit, *args, keep=None):
        try:
            edits.apply(self.state, self.session["watch_line"], edit, *args)
        except ValueError as e:
            messagebox.showinfo("Edit sessions", str(e).capitalize() + ".", parent=self.w)
            return
        self.pick(keep if keep is not None else list(self.tree.selection()))

    def grade_menu(self):
        names = list(grade_names(self.session["line"], self.circuits))
        menu = tk.Menu(self.w, tearoff=0)
        for n in names:
            menu.add_command(label=n, command=lambda n=n: self.set_grade(n))
        menu.tk_popup(self.grade.winfo_rootx(), self.grade.winfo_rooty() + self.grade.winfo_height())

    def set_grade(self, name):
        bs, _ = self.picked()
        names = list(grade_names(self.session["line"], self.circuits))
        if len(bs) == 1 and name in names:
            self.change(edits.set_grade, bs[0], names.index(name))

    def set_result(self, sent):
        _, att = self.picked()
        self.change(edits.set_result, att, sent)

    def merge(self):
        bs, _ = self.picked()
        if bs != list(range(bs[0], bs[-1] + 1)):
            messagebox.showinfo("Edit sessions", "Only boulders next to each other can be merged: Garmin Connect "
                                "shows each route as one stretch of time.", parent=self.w)
            return
        self.change(edits.merge, bs[0], bs[-1], keep=[f"b{bs[0]}"])

    def split(self):
        _, att = self.picked()
        self.change(edits.split_boulder, att[0], keep=[])

    def delete(self):
        _, att = self.picked()
        self.change(edits.delete, att, keep=[])

    def undo(self):
        edits.undo(self.state, self.session["id"])
        self.pick([])

    def reset(self):
        if messagebox.askyesno("Edit sessions", "Undo all changes to this session?", parent=self.w):
            edits.reset(self.state, self.session["id"])
            self.pick([])
