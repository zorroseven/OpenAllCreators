"""
OPEN ALL CREATORS - window version.

Search for a creator, click them to mark SKIP (red), press START. Every
creator not marked SKIP gets opened as a tab in the Infloww Messages window.
Skips are saved to excluded_creators.txt next to the exe right away.
The creator list is cached in creators.json; "Refresh from Infloww"
re-reads it from Infloww's own Creator list.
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

BG = "#1b1b1f"
PANEL = "#26262b"
FG = "#e8e8ea"
DIM = "#9a9aa3"
RED = "#e5484d"
GREEN = "#30a46c"
BLUE = "#3e7bfa"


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


class App:
    def __init__(self, root):
        self.root = root
        root.title("Open All Creators")
        root.geometry("560x820")
        root.minsize(460, 560)
        root.configure(bg=BG)

        self.creators = load_creators()
        self.skips = {n.lower() for n in core.load_excluded()}
        self.log_q = queue.Queue()
        self.worker = None
        self.stop_flag = threading.Event()

        self._style()
        self._build()
        self.refresh_list()
        self.root.after(100, self._drain_log)
        if not self.creators:
            self.log("No saved creator list yet - press 'Refresh from Infloww'.")

    # --- layout ---------------------------------------------------------
    def _style(self):
        st = ttk.Style()
        st.theme_use("clam")
        st.configure("Treeview", background=PANEL, fieldbackground=PANEL,
                     foreground=FG, rowheight=30, borderwidth=0, font=("Segoe UI", 11))
        st.configure("Treeview.Heading", background=BG, foreground=DIM,
                     font=("Segoe UI", 9, "bold"), borderwidth=0)
        st.map("Treeview", background=[("selected", PANEL)], foreground=[("selected", FG)])
        st.configure("Vertical.TScrollbar", background=PANEL, troughcolor=BG, borderwidth=0)

    def _button(self, parent, text, cmd, color=PANEL, fg=FG, bold=False):
        b = tk.Button(parent, text=text, command=cmd, bg=color, fg=fg,
                      activebackground=color, activeforeground=fg, relief="flat",
                      bd=0, padx=12, pady=7, cursor="hand2",
                      font=("Segoe UI", 10, "bold" if bold else "normal"))
        return b

    def _build(self):
        pad = dict(padx=14)
        tk.Label(self.root, text="Open All Creators", bg=BG, fg=FG,
                 font=("Segoe UI", 15, "bold")).pack(anchor="w", pady=(12, 0), **pad)
        tk.Label(self.root, text="Click a creator to mark it SKIP. Everyone else gets opened;\n"
                                 "SKIP creators that are already open get their tab closed (x).",
                 justify="left",
                 bg=BG, fg=DIM, font=("Segoe UI", 9)).pack(anchor="w", **pad)

        # search
        sf = tk.Frame(self.root, bg=BG)
        sf.pack(fill="x", pady=(10, 6), **pad)
        self.search = tk.StringVar()
        self.search.trace_add("write", lambda *_: self.refresh_list())
        e = tk.Entry(sf, textvariable=self.search, bg=PANEL, fg=FG, insertbackground=FG,
                     relief="flat", font=("Segoe UI", 12))
        e.pack(side="left", fill="x", expand=True, ipady=6)
        e.focus_set()
        self._button(sf, "x", lambda: self.search.set("")).pack(side="left", padx=(6, 0))

        # bulk buttons for what's shown
        bf = tk.Frame(self.root, bg=BG)
        bf.pack(fill="x", pady=(0, 6), **pad)
        self._button(bf, "Skip all shown", lambda: self.set_shown(True)).pack(side="left")
        self._button(bf, "Unskip all shown", lambda: self.set_shown(False)).pack(side="left", padx=6)
        self._button(bf, "Refresh from Infloww", self.refresh_from_infloww).pack(side="right")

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
        self.tree.tag_configure("open", foreground=FG)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.pack(side="left", fill="both", expand=True)
        sb.pack(side="right", fill="y")
        self.tree.bind("<Button-1>", self.on_click)

        self.count = tk.Label(self.root, bg=BG, fg=DIM, font=("Segoe UI", 10))
        self.count.pack(anchor="w", pady=(6, 0), **pad)

        # start / stop
        rf = tk.Frame(self.root, bg=BG)
        rf.pack(fill="x", pady=8, **pad)
        self.start_btn = self._button(rf, "START", self.start, color=GREEN, fg="white", bold=True)
        self.start_btn.pack(side="left", fill="x", expand=True)
        self.stop_btn = self._button(rf, "STOP", self.stop, color=PANEL, fg=DIM, bold=True)
        self.stop_btn.pack(side="left", padx=(6, 0))
        self.stop_btn.configure(state="disabled")

        # remove: close the tabs of SKIP creators, open nobody
        self.remove_btn = self._button(self.root, "REMOVE SKIPPED  (close their tabs, open nobody)",
                                       self.remove, color=RED, fg="white", bold=True)
        self.remove_btn.pack(fill="x", pady=(0, 8), **pad)

        # log
        self.logbox = tk.Text(self.root, height=8, bg=PANEL, fg=DIM, relief="flat",
                              font=("Consolas", 9), wrap="word", state="disabled")
        self.logbox.pack(fill="x", pady=(0, 12), **pad)

    # --- list -----------------------------------------------------------
    def refresh_list(self):
        q = self.search.get().strip().lower() if hasattr(self, "search") else ""
        self.tree.delete(*self.tree.get_children())
        for n in self.creators:
            if q and q not in n.lower():
                continue
            skip = n.lower() in self.skips
            self.tree.insert("", "end", iid=n, text="  " + n,
                             values=("SKIP" if skip else "open",),
                             tags=("skip" if skip else "open",))
        total = len(self.creators)
        n_skip = sum(1 for n in self.creators if n.lower() in self.skips)
        self.count.configure(text=f"{total} creators  ·  {n_skip} skipped  ·  "
                                  f"{total - n_skip} will be opened")

    def on_click(self, event):
        iid = self.tree.identify_row(event.y)
        if not iid or self.busy():
            return
        low = iid.lower()
        self.skips.symmetric_difference_update({low})
        self._save_skips()
        self.refresh_list()

    def set_shown(self, skip):
        if self.busy():
            return
        for iid in self.tree.get_children():
            (self.skips.add if skip else self.skips.discard)(iid.lower())
        self._save_skips()
        self.refresh_list()

    def _save_skips(self):
        names = [n for n in self.creators if n.lower() in self.skips]
        # keep skips for names not in the current list too
        known = {n.lower() for n in self.creators}
        names += [s for s in self.skips if s not in known]
        core.save_excluded(names)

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
        self.start_btn.configure(state="disabled" if running else "normal",
                                 bg=PANEL if running else GREEN)
        self.remove_btn.configure(state="disabled" if running else "normal",
                                  bg=PANEL if running else RED)
        self.stop_btn.configure(state="normal" if running else "disabled",
                                bg=RED if running else PANEL, fg="white" if running else DIM)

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
                    self.creators = names
                    save_creators(names)
                    self._save_skips()
                    self.refresh_list()
                self.log_q.put(apply)
        self._spawn(job)

    def start(self):
        if self.busy():
            return
        self.log("Starting - leave the mouse and keyboard alone until it's done.")
        skips = set(self.skips)

        def job():
            done, failed = core.run(skips, log=self.log, should_stop=self.stop_flag.is_set)
            if done or failed:
                msg = f"Opened {len(done)} creators."
                if failed:
                    msg += f"\n\nNot opened: {', '.join(failed)}\nPress START again to retry them."
                self.log_q.put(lambda: messagebox.showinfo("Open All Creators", msg))
        self._spawn(job)

    def remove(self):
        if self.busy():
            return
        names = [n for n in self.creators if n.lower() in self.skips]
        if not names:
            messagebox.showinfo("Open All Creators", "Nobody is marked SKIP.")
            return
        if not messagebox.askyesno("Remove creators",
                                   f"Close the tabs of these {len(names)} creators in Infloww?\n\n"
                                   + ", ".join(names)):
            return
        self.log("Removing - leave the mouse and keyboard alone until it's done.")

        def job():
            closed, failed = core.remove_creators(names, log=self.log,
                                                  should_stop=self.stop_flag.is_set)
            msg = f"Closed {len(closed)} creator tabs."
            if failed:
                msg += f"\n\nNot closed: {', '.join(failed)}\nPress REMOVE again to retry them."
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
