#!/usr/bin/env python3
"""
Box Clicker
-----------
Build a list of click steps, then play them back in order.

  1. Pick an action (Left click, Right click, ...)
  2. Press "Draw box" and drag a rectangle anywhere on your screen
  3. Optionally type a description, type a delay in seconds, press "Accept"
  4. Repeat for as many steps as you want, then press Play

On Play, each step waits its delay (plus or minus the random offset you set)
and then clicks a random point inside that step's box.

Loop groups: select a run of steps (click the first, shift-click the last),
press "Loop selected…" and give a count. Those steps repeat that many times
before the list carries on. "Repeat whole list" then repeats everything.

Walkthrough: shows each step's box on screen, one at a time, with its number
and description, so you can check the boxes before playing. Nothing is clicked.

Stop playback any time with F8, the Stop button, or by shoving the mouse into
the top-left corner of your main screen.

Needs Python 3.8+ and the "pynput" package (the program offers to install it).
"""
import json
import queue
import random
import subprocess
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog

IS_WIN = sys.platform == "win32"

if IS_WIN:
    # Work in real screen pixels so drawn boxes line up with clicks on
    # displays that use Windows scaling (125%, 150%, ...).
    try:
        import ctypes
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


def _ensure_pynput():
    try:
        import pynput  # noqa: F401
        return True
    except ImportError:
        pass
    r = tk.Tk()
    r.withdraw()
    ok = messagebox.askyesno(
        "One-time setup",
        "Box Clicker needs the free 'pynput' package to move and click the mouse.\n\n"
        "Install it now? (runs: pip install pynput)")
    if ok:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "pynput"])
            r.destroy()
            return True
        except Exception as e:
            messagebox.showerror("Install failed",
                                 f"Couldn't install pynput:\n{e}\n\n"
                                 "Open a terminal and run:\n    py -m pip install pynput")
    r.destroy()
    return False


if not _ensure_pynput():
    sys.exit(1)

from pynput import mouse, keyboard  # noqa: E402

ACTIONS = ["Left click", "Right click", "Middle click", "Double click"]
STOP_KEY = keyboard.Key.f8
CORNER_PX = 3  # mouse within this many px of the main screen's top-left = stop
GROUP_COLORS = ("#e3f1ff", "#e8f7e3")  # alternating row tints for loop groups
FONT = "Helvetica"


# ----------------------------------------------------------------- helpers
def screen_bounds(root):
    """x, y, width, height of the area the overlays cover
    (all monitors on Windows, the main screen elsewhere)."""
    if IS_WIN:
        try:
            import ctypes
            m = ctypes.windll.user32.GetSystemMetrics
            w, h = m(78), m(79)  # SM_CXVIRTUALSCREEN, SM_CYVIRTUALSCREEN
            if w and h:
                return m(76), m(77), w, h  # SM_XVIRTUALSCREEN, SM_YVIRTUALSCREEN
        except Exception:
            pass
    return 0, 0, root.winfo_screenwidth(), root.winfo_screenheight()


def fmt_box(b):
    x1, y1, x2, y2 = b
    return f"({x1}, {y1}) → ({x2}, {y2})   {x2 - x1}×{y2 - y1}px"


def fmt_num(v):
    return f"{v:g}"


def fmt_range(a, b):
    """1-based, human: 'step 3' or 'steps 1–5'."""
    return f"step {a + 1}" if a == b else f"steps {a + 1}–{b + 1}"


def step_title(i, s):
    d = s.get("desc", "").strip()
    return f"{i + 1}. {d}" if d else f"{i + 1}"


def do_click(ctrl, action, x, y):
    ctrl.position = (x, y)
    time.sleep(0.03)  # let the OS register the move before clicking
    if action == "Right click":
        ctrl.click(mouse.Button.right, 1)
    elif action == "Middle click":
        ctrl.click(mouse.Button.middle, 1)
    elif action == "Double click":
        ctrl.click(mouse.Button.left, 2)
    else:
        ctrl.click(mouse.Button.left, 1)


def build_plan(n_steps, groups):
    """Split the step list into segments (start, end, count, is_group),
    0-based and inclusive. Steps outside any loop group run once."""
    starts = {g["start"]: g for g in groups}
    segs, i = [], 0
    while i < n_steps:
        g = starts.get(i)
        if g:
            segs.append((g["start"], g["end"], g["count"], True))
            i = g["end"] + 1
        else:
            segs.append((i, i, 1, False))
            i += 1
    return segs


# ------------------------------------------------------- screen overlays
class _Overlay:
    """See-through full-screen layer. Esc or right-click closes it."""

    def __init__(self, root, on_done, cursor="arrow", alpha=0.35):
        self.root = root
        self.on_done = on_done
        self.finished = False
        self.ox, self.oy, self.w, self.h = screen_bounds(root)
        # main screen, in canvas coordinates
        self.main_cx = -self.ox + root.winfo_screenwidth() // 2
        self.main_top = -self.oy
        self.main_bottom = -self.oy + root.winfo_screenheight()

        win = self.win = tk.Toplevel(root)
        win.overrideredirect(True)
        win.geometry(f"{self.w}x{self.h}+{self.ox}+{self.oy}")
        win.attributes("-topmost", True)
        try:
            win.attributes("-alpha", alpha)
        except tk.TclError:
            pass
        c = self.c = tk.Canvas(win, bg="black", highlightthickness=0, cursor=cursor)
        c.pack(fill="both", expand=True)
        c.bind("<ButtonPress-3>", lambda e: self._finish(None))
        win.bind("<Escape>", lambda e: self._finish(None))
        win.after(50, win.focus_force)

    def local(self, box):
        x1, y1, x2, y2 = box
        return x1 - self.ox, y1 - self.oy, x2 - self.ox, y2 - self.oy

    def banner(self, text, bottom=False, tag="banner"):
        self.c.delete(tag)
        y = self.main_bottom - 70 if bottom else self.main_top + 50
        self.c.create_text(self.main_cx, y, text=text, fill="white",
                           font=(FONT, 20, "bold"), justify="center", tags=tag)

    def draw_step(self, i, s, color, tags=(), big=False, extra=""):
        """Box outline plus a label with the step number and description."""
        c = self.c
        x1, y1, x2, y2 = self.local(s["box"])
        if big:
            c.create_rectangle(x1, y1, x2, y2, outline="", fill=color, stipple="gray25", tags=tags)
            c.create_rectangle(x1 - 2, y1 - 2, x2 + 2, y2 + 2, outline=color, width=4, tags=tags)
        else:
            c.create_rectangle(x1, y1, x2, y2, outline=color, width=3, tags=tags)
        text = step_title(i, s) + (f"\n{extra}" if extra else "")
        size = 18 if big else 13
        above = y1 - 6 > self.main_top + 40 or y1 > 60
        t = c.create_text(x1, y1 - 6 if above else y2 + 6, anchor="sw" if above else "nw",
                          text=text, fill=color, font=(FONT, size, "bold"), tags=tags)
        # dark plate behind the label so it stays readable
        bx1, by1, bx2, by2 = c.bbox(t)
        plate = c.create_rectangle(bx1 - 4, by1 - 2, bx2 + 4, by2 + 2, fill="black", outline="", tags=tags)
        c.tag_raise(t, plate)

    def _finish(self, result):
        if self.finished:
            return
        self.finished = True
        self.win.destroy()
        self.on_done(result)


class ScreenOverlay(_Overlay):
    """Drag out a new box (draw=True), or just view all boxes (draw=False)."""

    def __init__(self, root, steps, on_done, draw=True, highlight=None):
        super().__init__(root, on_done, cursor="crosshair" if draw else "arrow")
        self.start = self.rect = self.size_txt = None
        for i, s in enumerate(steps):
            self.draw_step(i, s, "#ffd84d" if i == highlight else "#59c8ff")
        self.banner("Drag to draw a box   •   Esc or right-click to cancel" if draw
                    else "Your boxes   •   click anywhere or press Esc to close")
        c = self.c
        if draw:
            c.bind("<ButtonPress-1>", self._press)
            c.bind("<B1-Motion>", self._drag)
            c.bind("<ButtonRelease-1>", self._release)
        else:
            c.bind("<ButtonPress-1>", lambda e: self._finish(None))

    def _clamp(self, e):
        return max(0, min(e.x, self.w - 1)), max(0, min(e.y, self.h - 1))

    def _press(self, e):
        x, y = self._clamp(e)
        self.start = (x, y)
        self.rect = self.c.create_rectangle(x, y, x, y, outline="#ff3b3b", width=3)
        self.size_txt = self.c.create_text(x, y - 8, anchor="sw", text="",
                                           fill="white", font=(FONT, 12, "bold"))

    def _drag(self, e):
        if not self.start:
            return
        x, y = self._clamp(e)
        sx, sy = self.start
        self.c.coords(self.rect, sx, sy, x, y)
        self.c.coords(self.size_txt, min(sx, x), min(sy, y) - 8)
        self.c.itemconfigure(self.size_txt, text=f"{abs(x - sx)} × {abs(y - sy)}")

    def _release(self, e):
        if not self.start:
            return
        x, y = self._clamp(e)
        sx, sy = self.start
        x1, x2 = sorted((sx, x))
        y1, y2 = sorted((sy, y))
        # a plain click (no drag) gives a 1-pixel "box" = click exactly there
        self._finish([x1 + self.ox, y1 + self.oy, x2 + self.ox, y2 + self.oy])


class WalkthroughOverlay(_Overlay):
    """Shows each step's box by itself for a few seconds, then the next.
    Space / click / → = next now, ← = back, Esc = stop. Nothing is clicked."""

    def __init__(self, root, steps, groups, seconds, on_done):
        super().__init__(root, on_done, alpha=0.45)
        self.steps, self.groups = steps, groups
        self.ms = max(100, int(seconds * 1000))
        self.i = 0
        self.job = None
        self.c.bind("<ButtonPress-1>", lambda e: self.show(self.i + 1))
        for key in ("<space>", "<Right>", "<Return>"):
            self.win.bind(key, lambda e: self.show(self.i + 1))
        self.win.bind("<Left>", lambda e: self.show(max(0, self.i - 1)))
        self.win.after(60, lambda: self.show(0))

    def show(self, i):
        if self.finished:
            return
        if self.job:
            self.win.after_cancel(self.job)
            self.job = None
        n = len(self.steps)
        if i >= n:
            self._finish("done")
            return
        self.i = i
        s = self.steps[i]
        self.c.delete("cur")

        info = f"{s['action']} · after {fmt_num(s['delay'])}s"
        for g in self.groups:
            if g["start"] <= i <= g["end"]:
                info += f" · loop {fmt_range(g['start'], g['end'])} ×{g['count']}"
        self.draw_step(i, s, "#ffd84d", tags=("cur",), big=True, extra=info)

        # keep the banner out of the box's way
        _, y1, _, _ = self.local(s["box"])
        self.banner(f"Walkthrough · step {i + 1} of {n}\n"
                    f"Space / click = next   ← = back   Esc = stop",
                    bottom=y1 < self.main_top + 160)
        self.job = self.win.after(self.ms, lambda: self.show(i + 1))


# ----------------------------------------------------------------- app
class App:
    def __init__(self, root):
        self.root = root
        root.title("Box Clicker")
        root.minsize(820, 560)

        self.steps = []   # [{"action", "box": [x1,y1,x2,y2], "delay", "desc"}]
        self.groups = []  # [{"start": i, "end": j, "count": n}]  0-based, inclusive
        self.new_box = None
        self.edit_index = None
        self.playing = False
        self.stop_event = threading.Event()
        self.msgs = queue.Queue()
        self.mini = None
        self.hotkey_ok = False

        self._start_hotkey()
        self._build_ui()
        self.refresh()

    # ---------- UI
    def _build_ui(self):
        root = self.root
        pad = dict(padx=6, pady=4)

        menubar = tk.Menu(root)
        fm = tk.Menu(menubar, tearoff=0)
        fm.add_command(label="New (clear all steps)", command=self.clear_all)
        fm.add_command(label="Open…", command=self.load)
        fm.add_command(label="Save…", command=self.save)
        fm.add_separator()
        fm.add_command(label="Quit", command=root.destroy)
        menubar.add_cascade(label="File", menu=fm)
        root.config(menu=menubar)

        # New step
        f = self.step_frame = ttk.LabelFrame(root, text="New step")
        f.pack(fill="x", padx=10, pady=(10, 4))
        ttk.Label(f, text="Action").grid(row=0, column=0, sticky="w", **pad)
        self.action_var = tk.StringVar(value=ACTIONS[0])
        ttk.Combobox(f, textvariable=self.action_var, values=ACTIONS,
                     state="readonly", width=14).grid(row=0, column=1, sticky="w", **pad)
        ttk.Button(f, text="Draw box", command=self.draw_box).grid(row=0, column=2, sticky="w", **pad)
        self.box_var = tk.StringVar(value="no box yet")
        ttk.Label(f, textvariable=self.box_var, foreground="gray").grid(
            row=0, column=3, columnspan=2, sticky="w", **pad)

        ttk.Label(f, text="Description").grid(row=1, column=0, sticky="w", **pad)
        self.desc_var = tk.StringVar()
        dsc = ttk.Entry(f, textvariable=self.desc_var, width=52)
        dsc.grid(row=1, column=1, columnspan=4, sticky="w", **pad)
        dsc.bind("<Return>", lambda e: self.accept_step())

        ttk.Label(f, text="Delay (s)").grid(row=2, column=0, sticky="w", **pad)
        self.delay_var = tk.StringVar(value="1")
        de = ttk.Entry(f, textvariable=self.delay_var, width=10)
        de.grid(row=2, column=1, sticky="w", **pad)
        de.bind("<Return>", lambda e: self.accept_step())
        self.accept_btn = ttk.Button(f, text="Accept", command=self.accept_step)
        self.accept_btn.grid(row=2, column=2, sticky="w", **pad)
        self.cancel_edit_btn = ttk.Button(f, text="Cancel edit", command=self.reset_form)

        # Steps list
        lf = self.list_frame = ttk.LabelFrame(root, text="Steps")
        lf.pack(fill="both", expand=True, padx=10, pady=4)
        cols = ("n", "loop", "desc", "action", "delay", "box")
        self.tree = ttk.Treeview(lf, columns=cols, show="headings", height=10, selectmode="extended")
        for col, text, w, anchor, stretch in (("n", "#", 40, "center", False),
                                              ("loop", "Loop", 75, "w", False),
                                              ("desc", "Description", 220, "w", True),
                                              ("action", "Action", 95, "w", False),
                                              ("delay", "Delay (s)", 70, "center", False),
                                              ("box", "Box", 240, "w", False)):
            self.tree.heading(col, text=text)
            self.tree.column(col, width=w, anchor=anchor, stretch=stretch)
        for k, color in enumerate(GROUP_COLORS):
            self.tree.tag_configure(f"grp{k}", background=color)
        sb = ttk.Scrollbar(lf, orient="vertical", command=self.tree.yview)
        self.tree.configure(yscrollcommand=sb.set)
        self.tree.grid(row=0, column=0, sticky="nsew", padx=(6, 0), pady=6)
        sb.grid(row=0, column=1, sticky="ns", pady=6, padx=(0, 6))
        lf.columnconfigure(0, weight=1)
        lf.rowconfigure(0, weight=1)
        self.tree.bind("<Double-1>", lambda e: self.edit_selected())
        self.tree.bind("<Delete>", lambda e: self.delete_selected())

        bf = ttk.Frame(lf)
        bf.grid(row=1, column=0, columnspan=2, sticky="w", padx=6, pady=(0, 2))
        for text, cmd in (("Edit", self.edit_selected),
                          ("Delete", self.delete_selected),
                          ("Move up", lambda: self.move(-1)),
                          ("Move down", lambda: self.move(1)),
                          ("Show boxes", self.show_boxes)):
            ttk.Button(bf, text=text, command=cmd).pack(side="left", padx=(0, 4))
        ttk.Separator(bf, orient="vertical").pack(side="left", fill="y", padx=6)
        ttk.Button(bf, text="Loop selected…", command=self.loop_selected).pack(side="left", padx=(0, 4))
        ttk.Button(bf, text="Remove loop", command=self.remove_loop).pack(side="left", padx=(0, 4))
        ttk.Label(lf, foreground="gray",
                  text="Tip: click the first step, shift-click the last, then 'Loop selected…' "
                       "to repeat just those steps.").grid(
            row=2, column=0, columnspan=2, sticky="w", padx=6, pady=(0, 6))

        # Playback
        pf = ttk.LabelFrame(root, text="Playback")
        pf.pack(fill="x", padx=10, pady=(4, 10))
        ttk.Label(pf, text="Random ± (s)").grid(row=0, column=0, sticky="w", **pad)
        self.offset_var = tk.StringVar(value="0.25")
        ttk.Entry(pf, textvariable=self.offset_var, width=8).grid(row=0, column=1, sticky="w", **pad)
        ttk.Label(pf, text="Repeat whole list (0 = forever)").grid(row=0, column=2, sticky="w", **pad)
        self.loops_var = tk.StringVar(value="1")
        ttk.Spinbox(pf, from_=0, to=1000000, textvariable=self.loops_var, width=7).grid(
            row=0, column=3, sticky="w", **pad)
        self.play_btn = ttk.Button(pf, text="▶  Play", command=self.play)
        self.play_btn.grid(row=0, column=4, sticky="we", padx=(16, 6), pady=4)

        ttk.Label(pf, text="Walkthrough (s per box)").grid(row=1, column=2, sticky="w", **pad)
        self.walk_var = tk.StringVar(value="2")
        ttk.Spinbox(pf, from_=0.5, to=60, increment=0.5, textvariable=self.walk_var, width=7).grid(
            row=1, column=3, sticky="w", **pad)
        ttk.Button(pf, text="👁  Walkthrough", command=self.walkthrough).grid(
            row=1, column=4, sticky="we", padx=(16, 6), pady=4)

        self.status_var = tk.StringVar(value="Add some steps, then press Play.   Stop anytime: " + self.stop_hint)
        ttk.Label(pf, textvariable=self.status_var, foreground="gray").grid(
            row=2, column=0, columnspan=5, sticky="w", **pad)

    @property
    def stop_hint(self):
        return ("F8, the Stop button, or mouse into top-left corner" if self.hotkey_ok
                else "the Stop button, or mouse into top-left corner")

    def _start_hotkey(self):
        if sys.platform == "darwin":
            return  # pynput's key listener is unreliable alongside Tk on macOS
        try:
            def on_press(key):
                if key == STOP_KEY:
                    self.stop_event.set()
            listener = keyboard.Listener(on_press=on_press)
            listener.daemon = True
            listener.start()
            self.hotkey_ok = True
        except Exception:
            self.hotkey_ok = False

    # ---------- building steps
    def draw_box(self):
        if self.playing:
            return
        self.root.withdraw()
        # brief pause so this window is gone before the overlay appears
        self.root.after(250, lambda: ScreenOverlay(
            self.root, self.steps, self._box_drawn, draw=True, highlight=self.edit_index))

    def _box_drawn(self, box):
        self._show_main()
        if box:
            self.new_box = box
            self.box_var.set(fmt_box(box))

    def _show_main(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def _num(self, text, name):
        try:
            v = float(str(text).strip())
            if v < 0:
                raise ValueError
            return v
        except ValueError:
            messagebox.showerror("Check the number",
                                 f"{name} must be a number of seconds, 0 or more (e.g. 1.5).",
                                 parent=self.root)
            return None

    def accept_step(self):
        if not self.new_box:
            messagebox.showwarning("No box yet", "Press 'Draw box' and drag a rectangle first.",
                                   parent=self.root)
            return
        delay = self._num(self.delay_var.get(), "Delay")
        if delay is None:
            return
        step = {"action": self.action_var.get(), "box": list(self.new_box), "delay": delay,
                "desc": self.desc_var.get().strip()}
        if self.edit_index is not None:
            self.steps[self.edit_index] = step
            sel = self.edit_index
        else:
            self.steps.append(step)
            sel = len(self.steps) - 1
        self.refresh([sel])
        self.reset_form()

    def reset_form(self):
        """Clear box + description (keep action + delay so the next step is quick)."""
        self.new_box = None
        self.edit_index = None
        self.box_var.set("no box yet")
        self.desc_var.set("")
        self.accept_btn.config(text="Accept")
        self.step_frame.config(text="New step")
        self.cancel_edit_btn.grid_remove()

    # ---------- step list
    def refresh(self, select=None):
        n = len(self.steps)
        marks = [""] * n
        tags = [()] * n
        for gi, g in enumerate(sorted(self.groups, key=lambda g: g["start"])):
            s, e, c = g["start"], g["end"], g["count"]
            tag = (f"grp{gi % len(GROUP_COLORS)}",)
            for k in range(s, e + 1):
                marks[k] = "│"
                tags[k] = tag
            if s == e:
                marks[s] = f"⟲ ×{c}"
            else:
                marks[s] = f"┌ ×{c}"
                marks[e] = "└"

        self.tree.delete(*self.tree.get_children())
        for i, s in enumerate(self.steps):
            self.tree.insert("", "end", iid=str(i), tags=tags[i],
                             values=(i + 1, marks[i], s.get("desc", ""), s["action"],
                                     fmt_num(s["delay"]), fmt_box(s["box"])))
        if select:
            ids = [str(k) for k in select if 0 <= k < n]
            if ids:
                self.tree.selection_set(ids)
                self.tree.see(ids[0])

        clicks = sum((b - a + 1) * c for a, b, c, _ in build_plan(n, self.groups))
        title = "Steps (played top to bottom)"
        if n:
            title += f"  —  {n} steps, {clicks} clicks per pass"
        self.list_frame.config(text=title)

    def _selection(self):
        return sorted(int(i) for i in self.tree.selection())

    def _selected(self):
        sel = self._selection()
        return sel[0] if sel else None

    def edit_selected(self):
        i = self._selected()
        if i is None:
            return
        s = self.steps[i]
        self.edit_index = i
        self.new_box = list(s["box"])
        self.action_var.set(s["action"])
        self.delay_var.set(fmt_num(s["delay"]))
        self.desc_var.set(s.get("desc", ""))
        self.box_var.set(fmt_box(s["box"]))
        self.accept_btn.config(text="Update step")
        self.step_frame.config(text=f"Editing step {i + 1}")
        self.cancel_edit_btn.grid(row=2, column=3, sticky="w", padx=6, pady=4)
        self.tree.selection_set(str(i))

    def _drop_index_from_groups(self, i):
        new = []
        for g in self.groups:
            s, e = g["start"], g["end"]
            if i < s:
                s, e = s - 1, e - 1
            elif i <= e:
                e -= 1
            if e >= s:
                new.append({"start": s, "end": e, "count": g["count"]})
        self.groups = new

    def delete_selected(self):
        sel = self._selection()
        if not sel:
            return
        for i in reversed(sel):
            del self.steps[i]
            self._drop_index_from_groups(i)
        self.reset_form()
        self.refresh([min(sel[0], len(self.steps) - 1)])

    def move(self, d):
        """Swap the selected step with its neighbour. Loop groups cover
        positions, so a step moved across a group's edge joins/leaves it."""
        i = self._selected()
        if i is None:
            return
        j = i + d
        if 0 <= j < len(self.steps):
            self.steps[i], self.steps[j] = self.steps[j], self.steps[i]
            self.reset_form()
            self.refresh([j])

    def loop_selected(self):
        sel = self._selection()
        if not sel:
            messagebox.showinfo("Select steps",
                                "Select the steps to loop first: click the first one, "
                                "then shift-click the last one.", parent=self.root)
            return
        a, b = sel[0], sel[-1]
        overlap = [g for g in self.groups if g["start"] <= b and g["end"] >= a]
        same = len(overlap) == 1 and overlap[0]["start"] == a and overlap[0]["end"] == b
        if overlap and not same:
            names = ", ".join(fmt_range(g["start"], g["end"]) for g in overlap)
            if not messagebox.askyesno("Replace loop?",
                                       f"{names[0].upper() + names[1:]} already loop. "
                                       f"Replace with a new loop over {fmt_range(a, b)}?",
                                       parent=self.root):
                return
        count = simpledialog.askinteger(
            "Loop steps", f"How many times in a row should {fmt_range(a, b)} run?",
            parent=self.root, minvalue=1, maxvalue=1000000,
            initialvalue=overlap[0]["count"] if same else 10)
        if count is None:
            return
        self.groups = [g for g in self.groups if g not in overlap]
        self.groups.append({"start": a, "end": b, "count": count})
        self.groups.sort(key=lambda g: g["start"])
        self.refresh(list(range(a, b + 1)))

    def remove_loop(self):
        sel = set(self._selection())
        hit = [g for g in self.groups if any(g["start"] <= k <= g["end"] for k in sel)]
        if not hit:
            messagebox.showinfo("No loop", "None of the selected steps are in a loop.", parent=self.root)
            return
        self.groups = [g for g in self.groups if g not in hit]
        self.refresh(sorted(sel))

    def show_boxes(self):
        if not self.steps:
            messagebox.showinfo("No steps", "There are no boxes to show yet.", parent=self.root)
            return
        hl = self._selected()
        self.root.withdraw()
        self.root.after(250, lambda: ScreenOverlay(
            self.root, self.steps, lambda _: self._show_main(), draw=False, highlight=hl))

    def walkthrough(self):
        if self.playing:
            return
        if not self.steps:
            messagebox.showinfo("No steps", "There are no boxes to walk through yet.", parent=self.root)
            return
        secs = self._num(self.walk_var.get(), "Walkthrough seconds")
        if secs is None:
            return
        secs = secs or 2

        def done(result):
            self._show_main()
            self.status_var.set("Walkthrough finished." if result == "done" else "Walkthrough stopped.")
        self.root.withdraw()
        self.root.after(250, lambda: WalkthroughOverlay(self.root, self.steps, self.groups, secs, done))

    def clear_all(self):
        if self.steps and not messagebox.askyesno("Clear", "Remove all steps?", parent=self.root):
            return
        self.steps = []
        self.groups = []
        self.reset_form()
        self.refresh()

    # ---------- save / load
    def save(self):
        path = filedialog.asksaveasfilename(parent=self.root, defaultextension=".json",
                                            filetypes=[("Click sequence", "*.json")])
        if not path:
            return
        data = {"offset": self.offset_var.get(), "loops": self.loops_var.get(),
                "walk_seconds": self.walk_var.get(), "steps": self.steps, "groups": self.groups}
        with open(path, "w", encoding="utf-8") as f:
            json.dump(data, f, indent=2)
        self.status_var.set(f"Saved {len(self.steps)} steps.")

    def load(self):
        path = filedialog.askopenfilename(parent=self.root,
                                          filetypes=[("Click sequence", "*.json"), ("All files", "*.*")])
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
            steps = []
            for s in data["steps"]:
                if s["action"] not in ACTIONS:
                    raise ValueError(f"unknown action {s['action']!r}")
                box = [int(v) for v in s["box"]]
                if len(box) != 4:
                    raise ValueError("a box needs 4 numbers")
                steps.append({"action": s["action"], "box": box, "delay": max(0.0, float(s["delay"])),
                              "desc": str(s.get("desc", ""))})
            groups, last_end = [], -1
            for g in sorted(data.get("groups", []), key=lambda g: int(g["start"])):
                a, b, c = int(g["start"]), int(g["end"]), int(g["count"])
                if 0 <= a <= b < len(steps) and c >= 1 and a > last_end:
                    groups.append({"start": a, "end": b, "count": c})
                    last_end = b
        except Exception as e:
            messagebox.showerror("Couldn't open", f"That file isn't a valid sequence:\n{e}", parent=self.root)
            return
        self.steps = steps
        self.groups = groups
        self.offset_var.set(str(data.get("offset", self.offset_var.get())))
        self.loops_var.set(str(data.get("loops", self.loops_var.get())))
        self.walk_var.set(str(data.get("walk_seconds", self.walk_var.get())))
        self.reset_form()
        self.refresh([0] if steps else None)
        self.status_var.set(f"Loaded {len(steps)} steps.")

    # ---------- playback
    def play(self):
        if self.playing:
            return
        if not self.steps:
            messagebox.showinfo("No steps", "Add at least one step first.", parent=self.root)
            return
        offset = self._num(self.offset_var.get(), "Random ±")
        if offset is None:
            return
        try:
            loops = int(str(self.loops_var.get()).strip())
            if loops < 0:
                raise ValueError
        except ValueError:
            messagebox.showerror("Check the number",
                                 "Repeat whole list must be a whole number (0 = forever).",
                                 parent=self.root)
            return

        self.playing = True
        self.stop_event.clear()
        self._open_mini()
        self.root.withdraw()  # get out of the way of the boxes
        steps = [dict(s, box=list(s["box"])) for s in self.steps]
        plan = build_plan(len(steps), self.groups)
        threading.Thread(target=self._run, args=(steps, plan, offset, loops), daemon=True).start()
        self.root.after(50, self._poll)

    def stop(self):
        self.stop_event.set()

    def _open_mini(self):
        m = self.mini = tk.Toplevel(self.root)
        m.title("Box Clicker — playing")
        m.attributes("-topmost", True)
        m.resizable(False, False)
        m.protocol("WM_DELETE_WINDOW", self.stop)
        self.mini_var = tk.StringVar(value="Starting…")
        ttk.Label(m, textvariable=self.mini_var, width=48, justify="left",
                  wraplength=380).pack(padx=12, pady=(10, 2))
        ttk.Label(m, text="Stop: " + self.stop_hint, foreground="gray").pack(padx=12)
        ttk.Button(m, text="■  Stop", command=self.stop).pack(pady=(6, 10))
        m.update_idletasks()
        sw = self.root.winfo_screenwidth()
        m.geometry(f"+{sw - m.winfo_reqwidth() - 40}+60")

    def _run(self, steps, plan, offset, loops):
        ctrl = mouse.Controller()
        n = len(steps)
        last_set = None  # where *we* last put the mouse
        clicks = 0

        def user_hit_corner():
            try:
                x, y = ctrl.position
            except Exception:
                return False
            return x <= CORNER_PX and y <= CORNER_PX and (x, y) != last_set

        def run_step(k, ctx):
            """Wait, then click. Returns False if the user stopped playback."""
            nonlocal last_set, clicks
            s = steps[k]
            head = f"{ctx}\nStep {k + 1}/{n}" + (f" · {s['desc']}" if s.get("desc") else "")
            self.msgs.put(("step", k))
            wait = max(0.0, s["delay"] + random.uniform(-offset, offset))
            end = time.monotonic() + wait
            while True:
                if self.stop_event.is_set() or user_hit_corner():
                    return False
                left = end - time.monotonic()
                if left <= 0:
                    break
                self.msgs.put(("status", f"{head}\n{s['action']} in {left:.1f}s"))
                self.stop_event.wait(min(0.1, left))
            x1, y1, x2, y2 = s["box"]
            x, y = random.randint(x1, x2), random.randint(y1, y2)
            do_click(ctrl, s["action"], x, y)
            last_set = (x, y)
            clicks += 1
            self.msgs.put(("status", f"{head}\nclicked at ({x}, {y})"))
            return True

        try:
            rep = 0
            while loops == 0 or rep < loops:
                rep += 1
                rep_txt = f"Pass {rep}/{loops}" if loops else f"Pass {rep}"
                for a, b, count, is_group in plan:
                    for r in range(count):
                        ctx = (f"{rep_txt} · {fmt_range(a, b).capitalize()}: run {r + 1}/{count}"
                               if is_group else rep_txt)
                        for k in range(a, b + 1):
                            if not run_step(k, ctx):
                                self.msgs.put(("done", f"Stopped after {clicks} clicks."))
                                return
            self.msgs.put(("done", f"Finished — {clicks} clicks over {loops} pass(es)."))
        except Exception as e:
            self.msgs.put(("done", f"Stopped because of an error: {e}"))

    def _poll(self):
        done = None
        try:
            while True:
                kind, val = self.msgs.get_nowait()
                if kind == "status":
                    self.mini_var.set(val)
                elif kind == "step":
                    self.tree.selection_set(str(val))
                    self.tree.see(str(val))
                elif kind == "done":
                    done = val
        except queue.Empty:
            pass
        if done is not None:
            self._finish_play(done)
        else:
            self.root.after(50, self._poll)

    def _finish_play(self, msg):
        self.playing = False
        if self.mini is not None:
            self.mini.destroy()
            self.mini = None
        self._show_main()
        self.status_var.set(msg)


def main():
    root = tk.Tk()
    App(root)
    root.mainloop()


if __name__ == "__main__":
    main()
