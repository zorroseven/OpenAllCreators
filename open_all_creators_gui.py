"""
OPEN ALL CREATORS - window version. Three modes:

  1. OPEN ALL EXCEPT - click the creators you don't want opened (SKIP).
     Everyone else gets opened. Nobody clicked = open everyone.
     Never closes anything.
  2. CLOSE THESE     - click the creators whose tabs you want closed.
     Never opens anything.
  3. CLEAR CHATS     - closes the fan chat tabs (the row under the
     creator tabs) on every open creator, leaving just 'Home'. Click
     creators to keep their chats. Fewer tabs = less lag.

Each mode keeps its own selection, saved next to the exe right away
(excluded_creators.txt, close_creators.txt, keep_chats.txt). The creator list is cached
in creators.json; "Refresh from Infloww" re-reads it from Infloww.
"""
import os
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk, messagebox

import uiautomation as auto

import open_all_creators as core

CREATORS_FILE = os.path.join(core.APP_DIR, "creators.json")
CLOSE_FILE = os.path.join(core.APP_DIR, "close_creators.txt")
KEEP_CHATS_FILE = os.path.join(core.APP_DIR, "keep_chats.txt")

BG = "#1b1b1f"
PANEL = "#26262b"
FG = "#e8e8ea"
DIM = "#9a9aa3"
RED = "#e5484d"
GREEN = "#30a46c"
ORANGE = "#f08c2e"
BLUE = "#3e7bfa"

OPEN, CLOSE, CHATS = "open", "close", "chats"


def load_creators():
    try:
        with open(CREATORS_FILE, encoding="utf-8") as f:
            names = json.load(f)
        return [n for n in names if isinstance(n, str) and n.strip()]
    except Exception:
        return []


def save_creators(names):
    with open(CREATORS_FILE, "w", encoding="utf-8") as f:
        json.dump(names, f, indent=1, ensure_ascii=False)


def load_name_file(path):
    try:
        with open(path, encoding="utf-8") as f:
            return {l.split("#", 1)[0].strip().lower() for l in f if l.split("#", 1)[0].strip()}
    except Exception:
        return set()


def save_name_file(path, header, names):
    with open(path, "w", encoding="utf-8") as f:
        f.write(header + "\n")
        for n in sorted(names, key=str.lower):
            f.write(n + "\n")


class App:
    def __init__(self, root):
        self.root = root
        root.title("Open All Creators")
        root.geometry("620x820")
        root.minsize(460, 560)
        root.configure(bg=BG)

        self.creators = load_creators()
        self.selected = {OPEN: {n.lower() for n in core.load_excluded()},
                         CLOSE: load_name_file(CLOSE_FILE),
                         CHATS: load_name_file(KEEP_CHATS_FILE)}
        self.mode = OPEN
        self.log_q = queue.Queue()
        self.worker = None
        self.stop_flag = threading.Event()

        self._style()
        self._build()
        self.set_mode(OPEN)
        self.root.after(100, self._drain_log)
        if not self.creators:
            # First launch: fill the list from this user's own Infloww.
            self.root.after(600, self._first_load)

    def _first_load(self):
        # Starts Infloww and opens Messages Pro first if they aren't open.
        self.log("First start - loading your creators from Infloww "
                 "(leave the mouse alone until the list appears).")
        self.refresh_from_infloww()

    # --- layout ---------------------------------------------------------
    def _style(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                     foreground=FG, rowheight=30, borderwidth=0, font=("Segoe UI", 11))
        st.configure("Treeview.Heading", background=BG, foreground=DIM,
                     font=("Segoe UI", 9, "bold"), borderwidth=0)
        st.map("Treeview", background=[("selected", PANEL)], foreground=[("selected", FG)])

    def _button(self, parent, text, cmd, color=PANEL, fg=FG, bold=False, size=10):
        return tk.Button(parent, text=text, command=cmd, bg=color, fg=fg,
                         activebackground=color, activeforeground=fg, relief="flat",
                         bd=0, padx=12, pady=7, cursor="hand2",
                         font=("Segoe UI", size, "bold" if bold else "normal"))

    def _build(self):
        pad = dict(padx=14)
        tk.Label(self.root, text="Open All Creators", bg=BG, fg=FG,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w", pady=(12, 8), **pad)

        # the two modes
        mf = tk.Frame(self.root, bg=BG)
        mf.pack(fill="x", **pad)
        self.open_tab = self._button(mf, "1   OPEN ALL EXCEPT", lambda: self.set_mode(OPEN),
                                     bold=True, size=11)
        self.open_tab.pack(side="left", fill="x", expand=True)
        self.close_tab = self._button(mf, "2   CLOSE THESE", lambda: self.set_mode(CLOSE),
                                      bold=True, size=11)
        self.close_tab.pack(side="left", fill="x", expand=True, padx=(6, 0))
        self.chats_tab = self._button(mf, "3   CLEAR CHATS", lambda: self.set_mode(CHATS),
                                      bold=True, size=11)
        self.chats_tab.pack(side="left", fill="x", expand=True, padx=(6, 0))

        self.hint = tk.Label(self.root, bg=BG, fg=DIM, font=("Segoe UI", 9), justify="left")
        self.hint.pack(anchor="w", pady=(8, 0), **pad)

        # search + refresh
        sf = tk.Frame(self.root, bg=BG)
        sf.pack(fill="x", pady=(8, 6), **pad)
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh_list())
        e = tk.Entry(sf, textvariable=self.search, bg=PANEL, fg=FG, insertbackground=FG,
                     relief="flat", font=("Segoe UI", 12))
        e.pack(side="left", fill="x", expand=True, ipady=6)
        e.focus_set()
        e.bind("<Return>", lambda _e: self.add_creator())
        self._button(sf, "x", lambda: self.search.set("")).pack(side="left", padx=(6, 0))
        self._button(sf, "+ Add", self.add_creator).pack(side="left", padx=(6, 0))
        self._button(sf, "Refresh from Infloww", self.refresh_from_infloww).pack(
            side="left", padx=(6, 0))
        tk.Label(self.root, text="Type a name and press + Add to add a creator.  "
                                 "Right-click a name to remove it.",
                 bg=BG, fg=DIM, font=("Segoe UI", 8)).pack(anchor="w", **pad)

        # list
        lf = tk.Frame(self.root, bg=BG)
        lf.pack(fill="both", expand=True, **pad)
        self.tree = ttk.Treeview(lf, columns=("status",), show="tree headings",
                                 selectmode="none")
        self.tree.heading("#0", text="CREATOR", anchor="w")
        self.tree.heading("status", text="", anchor="e")
        self.tree.column("#0", stretch=True)
        self.tree.column("status", width=110, stretch=False, anchor="e")
        self.tree.tag_configure("skip", foreground=RED)
        self.tree.tag_configure("close", foreground=ORANGE)
        self.tree.tag_configure("keep", foreground=BLUE)
        self.tree.tag_configure("plain", foreground=FG)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self.on_click)
        self.tree.bind("<Button-3>", self.on_right_click)

        self.count = tk.Label(self.root, bg=BG, fg=DIM, font=("Segoe UI", 10))
        self.count.pack(anchor="w", pady=(6, 0), **pad)

        # go / stop
        rf = tk.Frame(self.root, bg=BG)
        rf.pack(fill="x", pady=8, **pad)
        self.go_btn = self._button(rf, "", self.go, color=GREEN, fg="white", bold=True, size=11)
        self.go_btn.pack(side="left", fill="x", expand=True)
        self.stop_btn = self._button(rf, "STOP", self.stop, color=PANEL, fg=DIM, bold=True)
        self.stop_btn.pack(side="left", padx=(6, 0))
        self.stop_btn.configure(state="disabled")

        # log
        self.logbox = tk.Text(self.root, height=8, bg=PANEL, fg=DIM, relief="flat",
                              font=("Consolas", 9), wrap="word", state="disabled")
        self.logbox.pack(fill="x", pady=(0, 12), **pad)

    # --- mode -----------------------------------------------------------
    def set_mode(self, mode):
        if self.busy():
            return
        self.mode = mode
        for btn, m, color in ((self.open_tab, OPEN, GREEN), (self.close_tab, CLOSE, ORANGE),
                              (self.chats_tab, CHATS, BLUE)):
            on = m == mode
            btn.configure(bg=color if on else PANEL, fg="white" if on else DIM,
                          activebackground=color if on else PANEL)
        self.hint.configure(text={
            OPEN: "Click who to skip. Nobody clicked = open everyone.",
            CLOSE: "Click who to close.",
            CHATS: "Closes the fan chat tabs on every open creator (keeps 'Home').\n"
                   "Click who to KEEP chats for. Nobody clicked = clear everyone.",
        }[mode])
        self.refresh_list()

    # --- list -----------------------------------------------------------
    def refresh_list(self):
        if not hasattr(self, "go_btn"):
            return
        q = self.search.get().strip().lower()
        sel = self.selected[self.mode]
        label, tag = {OPEN: ("SKIP", "skip"), CLOSE: ("CLOSE", "close"),
                      CHATS: ("KEEP", "keep")}[self.mode]
        self.tree.delete(*self.tree.get_children())
        for n in self.creators:
            if q and q not in n.lower():
                continue
            on = n.lower() in sel
            self.tree.insert("", "end", iid=n, text="  " + n,
                             values=(label if on else "",), tags=(tag if on else "plain",))
        total = len(self.creators)
        n_sel = sum(1 for n in self.creators if n.lower() in sel)
        if self.mode == OPEN:
            self.count.configure(text=f"{n_sel} skipped  ·  {total - n_sel} will open")
            self.go_btn.configure(text=f"OPEN ALL  (except {n_sel})" if n_sel else "OPEN ALL",
                                  bg=GREEN, activebackground=GREEN)
        elif self.mode == CLOSE:
            self.count.configure(text=f"{n_sel} will close")
            self.go_btn.configure(text=f"CLOSE {n_sel}" if n_sel else "CLOSE",
                                  bg=ORANGE, activebackground=ORANGE)
        else:
            self.count.configure(text=f"{n_sel} kept  ·  every other open creator gets cleared")
            self.go_btn.configure(text=f"CLEAR ALL CHATS  (except {n_sel})" if n_sel
                                  else "CLEAR ALL CHATS",
                                  bg=BLUE, activebackground=BLUE)

    def on_click(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid or self.busy():
            return
        self.selected[self.mode].symmetric_difference_update({iid.lower()})
        self._save()
        self.refresh_list()

    def add_creator(self):
        if self.busy():
            return
        name = " ".join(self.search.get().split())
        if not name:
            messagebox.showinfo("Open All Creators", "Type the creator's name first, then press + Add.")
            return
        existing = {n.lower(): n for n in self.creators}
        if name.lower() in existing:
            self.log(f"'{existing[name.lower()]}' is already in the list.")
            return
        self.creators.append(name)
        save_creators(self.creators)
        self.log(f"Added '{name}'.")
        self.search.set("")
        self.root.after(10, lambda: self.tree.see(name) if self.tree.exists(name) else None)

    def on_right_click(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid or self.busy():
            return
        if not messagebox.askyesno("Remove creator", f"Remove '{iid}' from the list?"):
            return
        self.creators = [n for n in self.creators if n != iid]
        for sel in self.selected.values():
            sel.discard(iid.lower())
        save_creators(self.creators)
        self._save()
        self.refresh_list()
        self.log(f"Removed '{iid}'.")

    def _save(self):
        known = {n.lower(): n for n in self.creators}
        def names(sel):
            return [known.get(s, s) for s in sel]
        core.save_excluded(names(self.selected[OPEN]))
        save_name_file(CLOSE_FILE, "# Creators selected in 'CLOSE THESE' - one per line.",
                       names(self.selected[CLOSE]))
        save_name_file(KEEP_CHATS_FILE, "# Creators whose chat tabs 'CLEAR CHATS' leaves open.",
                       names(self.selected[CHATS]))

    # --- log ------------------------------------------------------------
    def log(self, text):
        self.log_q.put(text)

    def _drain_log(self):
        try:
            while True:
                item = self.log_q.get_nowait()
                if callable(item):
                    item()
                    continue
                self.logbox.configure(state="normal")
                self.logbox.insert("end", item + "\n")
                self.logbox.see("end")
                self.logbox.configure(state="disabled")
        except queue.Empty:
            pass
        self.root.after(100, self._drain_log)

    # --- background work ------------------------------------------------
    def busy(self):
        return self.worker is not None and self.worker.is_alive()

    def _set_running(self, running):
        self.go_btn.configure(state="disabled" if running else "normal")
        if running:
            self.go_btn.configure(bg=PANEL)
        self.stop_btn.configure(state="normal" if running else "disabled",
                                bg=RED if running else PANEL, fg="white" if running else DIM)
        if not running:
            self.refresh_list()

    def _spawn(self, job):
        self.stop_flag.clear()
        self._set_running(True)

        def wrapper():
            try:
                with auto.UIAutomationInitializerInThread():
                    job()
            except (RuntimeError, SystemExit) as e:
                self.log(f"! {e}")
            except Exception as e:
                self.log(f"! Unexpected error: {e!r}")
            finally:
                self.log_q.put(lambda: self._set_running(False))
                self.log_q.put(self._bring_to_front)

        self.worker = threading.Thread(target=wrapper, daemon=True)
        self.worker.start()

    def _bring_to_front(self):
        self.root.deiconify()
        self.root.lift()
        self.root.attributes("-topmost", True)
        self.root.after(300, lambda: self.root.attributes("-topmost", False))

    def refresh_from_infloww(self):
        if self.busy():
            return
        self.log("Reading the Creator list from Infloww...")

        def job():
            cards = core.read_creator_names(log=self.log)
            names = [n for n, _ in cards]
            if names:
                def apply():
                    # Keep names the user added by hand that Infloww didn't list.
                    seen = {n.lower() for n in names}
                    extra = [n for n in self.creators if n.lower() not in seen]
                    self.creators = names + extra
                    save_creators(self.creators)
                    self._save()
                    self.refresh_list()
                self.log_q.put(apply)
        self._spawn(job)

    def go(self):
        if self.busy():
            return
        if self.mode == OPEN:
            self._open_all()
        elif self.mode == CLOSE:
            self._close_these()
        else:
            self._clear_chats()

    def _open_all(self):
        skips = set(self.selected[OPEN])
        self.log("Opening - leave the mouse and keyboard alone until it's done.")

        def job():
            done, failed = core.run(skips, log=self.log, should_stop=self.stop_flag.is_set)
            msg = f"Opened {len(done)} creators." if (done or failed) else \
                "Everyone (except the skipped ones) was already open."
            if failed:
                msg += f"\n\nNot opened: {', '.join(failed)}\nPress OPEN ALL again to retry them."
            self.log_q.put(lambda: messagebox.showinfo("Open All Creators", msg))
        self._spawn(job)

    def _close_these(self):
        names = [n for n in self.creators if n.lower() in self.selected[CLOSE]]
        if not names:
            messagebox.showinfo("Open All Creators",
                                "Click the creators you want closed first.")
            return
        self.log("Closing - leave the mouse and keyboard alone until it's done.")

        def job():
            closed, failed = core.remove_creators(names, log=self.log,
                                                  should_stop=self.stop_flag.is_set)
            msg = f"Closed {len(closed)} creator tabs."
            if failed:
                msg += f"\n\nNot closed: {', '.join(failed)}\nPress CLOSE again to retry them."
            self.log_q.put(lambda: messagebox.showinfo("Open All Creators", msg))
        self._spawn(job)

    def _clear_chats(self):
        keep = set(self.selected[CHATS])
        self.log("Clearing chat tabs - leave the mouse and keyboard alone until it's done.")

        def job():
            total, problems = core.clear_chats(keep, log=self.log,
                                               should_stop=self.stop_flag.is_set)
            msg = f"Closed {total} chat tabs."
            if problems:
                msg += (f"\n\nCheck these: {', '.join(problems)}\n"
                        "Press CLEAR ALL CHATS again to retry them.")
            self.log_q.put(lambda: messagebox.showinfo("Open All Creators", msg))
        self._spawn(job)

    def stop(self):
        self.stop_flag.set()
        self.log("Stopping after the current creator...")


def main():
    try:   # sharp text on high-DPI screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
    except Exception:
        pass
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
