"""Graphical interface (Tkinter + Matplotlib).

Tabs on the left: Place · Edit · Simulate · Scenarios · View.  Tool bar above the map.
Mouse: left click = use tool (drag on empty space with Select = pan) · right/middle drag = pan ·
wheel or +/- buttons = zoom · Enter/double-click = finish a shape · Esc = cancel · Delete = delete selection ·
Ctrl+Z / Ctrl+Y = undo / redo.
"""
from __future__ import annotations

import math
import queue
import threading
import tkinter as tk
import warnings
import webbrowser
from pathlib import Path
from tkinter import ttk

import numpy as np
from matplotlib.backends.backend_tkagg import FigureCanvasTkAgg
from matplotlib.figure import Figure
from matplotlib.patches import Rectangle
from matplotlib.path import Path as MPath

from .artifacts import Workspace
from .compare import compare
from .config import AREA_KINDS, CONTROLS, LAND_USES, ROAD_CLASSES, THEME
from .model import City
from .render import MODES, CityRenderer
from .shapes import SHAPES
from .templates import KINDS as TEMPLATES

warnings.filterwarnings("ignore", message="Ignoring fixed")
BG, PANEL, FG, MUTED, ACC = "#0d1217", "#141b23", "#cdd5dd", "#7d8794", "#62c77a"

TOOLS = [
    ("select", "Select", "Click a road, building or junction to inspect it. Drag a building or junction to move it. "
                         "Drag empty space to pan. Delete key removes the selection."),
    ("road", "Road", "Click points along the new road. Double-click or press Enter to finish, Esc to cancel. "
                     "Ends snap to nearby junctions and split roads they touch."),
    ("erase", "Erase", "Click a road, building or land area to delete it. Drag a box to clear everything inside."),
    ("region", "Region", "Drag a box, then use the Region buttons in the Edit tab: clear, fill with a street grid, "
                         "fill with buildings."),
    ("junction", "Junction", "Click a junction to set its control (chosen in the Edit tab): signal, stop, roundabout..."),
    ("building", "Building", "Click to place a building with the use, shape, size and floors chosen in the Edit tab."),
    ("shape", "Shape", "Click corners of any footprint. Enter/double-click finishes: becomes a building or a "
                       "land area (water, park, wood, field, paved)."),
    ("zone", "Trip zone", "Click anywhere to place a trip generator: stadium gate, factory, car park, port..."),
    ("flow", "Flow", "Click an origin, then a destination: adds a fixed flow in vehicles per hour."),
    ("incident", "Incident", "Click a road to add a crash / lane closure / roadworks for a time window."),
]


class ScrollFrame(ttk.Frame):
    """A frame with a vertical scrollbar and mouse-wheel support, so no control can end up off-screen."""

    def __init__(self, parent):
        super().__init__(parent)
        self.canvas = tk.Canvas(self, bg=PANEL, highlightthickness=0, width=330)
        bar = ttk.Scrollbar(self, orient="vertical", command=self.canvas.yview)
        self.inner = ttk.Frame(self.canvas)
        self.win = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.canvas.configure(yscrollcommand=bar.set)
        self.canvas.pack(side="left", fill="both", expand=True)
        bar.pack(side="right", fill="y")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(self.win, width=e.width))
        for w in (self.canvas, self.inner):
            w.bind("<Enter>", self._bind_wheel)
            w.bind("<Leave>", self._unbind_wheel)

    def _bind_wheel(self, _):
        self.canvas.bind_all("<MouseWheel>", lambda e: self.canvas.yview_scroll(int(-e.delta / 40) or -1, "units"))
        self.canvas.bind_all("<Button-4>", lambda e: self.canvas.yview_scroll(-2, "units"))
        self.canvas.bind_all("<Button-5>", lambda e: self.canvas.yview_scroll(2, "units"))

    def _unbind_wheel(self, _):
        for ev in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.canvas.unbind_all(ev)


class App(tk.Tk):
    def __init__(self, city: City | None = None, workspace="urbansim_workspace"):
        super().__init__()
        self.title("urbansim")
        sw, sh = self.winfo_screenwidth(), self.winfo_screenheight()
        self.geometry(f"{min(1480, sw - 60)}x{min(920, sh - 90)}+20+20")
        self.minsize(900, 560)
        self.configure(bg=BG)
        self.ws = Workspace(workspace)
        self.q: queue.Queue = queue.Queue()
        self.scenarios: dict[str, City] = {}
        self.base: City | None = None
        self.city: City | None = None
        self.renderer: CityRenderer | None = None
        self.places, self.micro = [], None
        self.sel = None  # ("edge"|"building"|"node", id)
        self.path_pts: list = []
        self.region = None
        self.flow_from = None
        self._drag = self._pan = self._rb = None
        self.playing, self.frame, self.bg = False, 0, None
        self._quiet = False
        self.tool = tk.StringVar(value="select")
        self.mode = tk.StringVar(value="style")
        self.status = tk.StringVar(value="Search for a place, enter coordinates, or open a template.")
        self.hint = tk.StringVar(value=TOOLS[0][2])
        self._style()
        self._build()
        self.bind("<Control-z>", lambda e: self._undo())
        self.bind("<Control-y>", lambda e: self._redo())
        self.bind("<Delete>", lambda e: self._delete_selection())
        self.bind("<Escape>", lambda e: self._cancel())
        self.after(100, self._poll)
        if city is not None:
            self.set_city(city, base=True)
        else:
            self._blank()

    # ------------------------------------------------------------------ widgets
    def _style(self):
        s = ttk.Style(self)
        s.theme_use("clam")
        s.configure(".", background=PANEL, foreground=FG, fieldbackground="#0f151b", bordercolor="#202b36",
                    lightcolor=PANEL, darkcolor=PANEL, troughcolor="#0f151b", font=("Helvetica", 10))
        s.configure("TButton", padding=(8, 4), background="#1c2631")
        s.map("TButton", background=[("active", "#26323f")])
        s.configure("Accent.TButton", background="#2b7343", foreground="#ffffff")
        s.map("Accent.TButton", background=[("active", "#35905a")])
        s.configure("Tool.Toolbutton", padding=(9, 5), background="#18212b", foreground=FG)
        s.map("Tool.Toolbutton", background=[("selected", "#2b7343"), ("active", "#26323f")],
              foreground=[("selected", "#ffffff")])
        s.configure("TLabelframe", background=PANEL, bordercolor="#202b36")
        s.configure("TLabelframe.Label", background=PANEL, foreground=ACC, font=("Helvetica", 10, "bold"))
        s.configure("TNotebook", background=BG, borderwidth=0)
        s.configure("TNotebook.Tab", padding=(10, 5), background="#18212b", foreground=MUTED)
        s.map("TNotebook.Tab", background=[("selected", PANEL)], foreground=[("selected", ACC)])
        s.configure("Muted.TLabel", foreground=MUTED)
        s.configure("TCombobox", arrowcolor=FG, padding=3)
        s.map("TCombobox", fieldbackground=[("readonly", "#0f151b")], foreground=[("readonly", FG)],
              background=[("readonly", "#1c2631")], selectbackground=[("readonly", "#0f151b")],
              selectforeground=[("readonly", FG)])
        s.configure("TSpinbox", arrowcolor=FG)
        self.option_add("*TCombobox*Listbox.background", "#0f151b")
        self.option_add("*TCombobox*Listbox.foreground", FG)
        self.option_add("*TCombobox*Listbox.selectBackground", "#2b7343")

    def _lf(self, parent, text):
        f = ttk.LabelFrame(parent, text=text)
        f.pack(fill="x", padx=8, pady=5)
        return f

    def _row(self, parent, pad=6):
        r = ttk.Frame(parent)
        r.pack(fill="x", padx=pad, pady=2)
        return r

    def _num(self, parent, label, var, lo, hi, inc=1, w=6):
        ttk.Label(parent, text=label).pack(side="left", padx=(0, 2))
        ttk.Spinbox(parent, from_=lo, to=hi, increment=inc, width=w, textvariable=var).pack(side="left", padx=(0, 8))

    def _combo(self, parent, var, values, w=11):
        c = ttk.Combobox(parent, values=list(values), textvariable=var, width=w, state="readonly")
        c.pack(side="left", padx=(0, 6))
        return c

    def _build(self):
        side = ttk.Frame(self, width=360)
        side.pack(side="left", fill="y")
        side.pack_propagate(False)
        nb = ttk.Notebook(side)
        nb.pack(fill="both", expand=True)
        tabs = {}
        for name in ("Place", "Edit", "Simulate", "Scenarios", "View"):
            sf = ScrollFrame(nb)
            nb.add(sf, text=name)
            tabs[name] = sf.inner
        self._tab_place(tabs["Place"]); self._tab_edit(tabs["Edit"]); self._tab_sim(tabs["Simulate"])
        self._tab_scen(tabs["Scenarios"]); self._tab_view(tabs["View"])
        self.nb = nb

        main = tk.Frame(self, bg=BG)
        main.pack(side="left", fill="both", expand=True)
        tb = tk.Frame(main, bg=BG)
        tb.pack(fill="x", padx=6, pady=(6, 2))
        for key, label, hint in TOOLS:
            ttk.Radiobutton(tb, text=label, value=key, variable=self.tool, style="Tool.Toolbutton",
                            command=self._tool_changed).pack(side="left", padx=1)
        ttk.Button(tb, text="Undo", width=5, command=self._undo).pack(side="left", padx=(12, 1))
        ttk.Button(tb, text="Redo", width=5, command=self._redo).pack(side="left", padx=1)
        for t, f in (("+", 0.7), ("-", 1.4)):
            ttk.Button(tb, text=t, width=2, command=lambda f=f: self._zoom(f)).pack(side="right", padx=1)
        ttk.Button(tb, text="Fit", width=4, command=lambda: self.redraw(True)).pack(side="right", padx=1)
        tk.Label(main, textvariable=self.hint, bg=BG, fg=MUTED, anchor="w", justify="left",
                 wraplength=1000).pack(fill="x", padx=10)
        self.fig = Figure(facecolor=THEME["bg"])
        self.ax = self.fig.add_axes([0, 0, 1, 1])
        self.canvas = FigureCanvasTkAgg(self.fig, master=main)
        self.canvas.get_tk_widget().pack(fill="both", expand=True)
        for ev, fn in (("button_press_event", self._press), ("button_release_event", self._release),
                       ("motion_notify_event", self._motion), ("scroll_event", self._scroll),
                       ("key_press_event", self._key), ("resize_event", lambda e: self._invalidate())):
            self.canvas.mpl_connect(ev, fn)
        bar = tk.Frame(main, bg=PANEL)
        bar.pack(fill="x")
        self.play_btn = ttk.Button(bar, text="Play", width=7, command=self._toggle_play)
        self.play_btn.pack(side="left", padx=6, pady=4)
        self.scrub = tk.Scale(bar, from_=0, to=1, orient="horizontal", showvalue=False, bg=PANEL, fg=FG,
                              troughcolor="#0f151b", highlightthickness=0, command=self._scrub, length=260)
        self.scrub.pack(side="left")
        tk.Label(bar, textvariable=self.status, bg=PANEL, fg=MUTED, anchor="w").pack(side="left", fill="x",
                                                                                      expand=True, padx=10)

    # ---- Place tab
    def _tab_place(self, t):
        f = self._lf(t, "Find any place")
        self.q_entry = ttk.Entry(f)
        self.q_entry.pack(fill="x", padx=6, pady=(6, 2))
        self.q_entry.bind("<Return>", lambda e: self._search())
        ttk.Label(f, text="A name (Jaipur, Heathrow Airport, a village...) or coordinates like 26.91, 75.79",
                  style="Muted.TLabel", wraplength=300).pack(anchor="w", padx=6)
        r = self._row(f)
        ttk.Button(r, text="Search", command=self._search).pack(side="left")
        self.radius = tk.IntVar(value=1200)
        ttk.Label(r, text="  radius m").pack(side="left")
        ttk.Spinbox(r, from_=300, to=5000, increment=100, width=6, textvariable=self.radius).pack(side="left", padx=4)
        self.res_list = tk.Listbox(f, height=5, bg="#0f151b", fg=FG, selectbackground="#2b7343", relief="flat",
                                   highlightthickness=0, activestyle="none", exportselection=False)
        self.res_list.pack(fill="x", padx=6, pady=4)
        self.res_list.bind("<Double-Button-1>", lambda e: self._load_selected())
        self.detail = tk.BooleanVar(value=False)
        ttk.Checkbutton(f, text="Include driveways and parking aisles (slower, more detail)",
                        variable=self.detail).pack(anchor="w", padx=6)
        ttk.Button(f, text="Download and open selected", style="Accent.TButton",
                   command=self._load_selected).pack(fill="x", padx=6, pady=6)

        f = self._lf(t, "Start from scratch")
        r = self._row(f)
        self.tpl = tk.StringVar(value="roundabout")
        self._combo(r, self.tpl, TEMPLATES, 13)
        ttk.Button(r, text="Create template", command=self._template).pack(side="left")
        r = self._row(f)
        self.blank_size = tk.IntVar(value=1500)
        self._num(r, "canvas m", self.blank_size, 200, 8000, 100)
        ttk.Button(r, text="Blank canvas", command=self._blank_canvas).pack(side="left")
        ttk.Button(f, text="Demo city (offline)", command=self._demo).pack(fill="x", padx=6, pady=(2, 6))

        f = self._lf(t, "Connection")
        ttk.Button(f, text="Test search and map servers", command=self._diagnose).pack(fill="x", padx=6, pady=6)

    # ---- Edit tab
    def _tab_edit(self, t):
        f = self._lf(t, "Selection")
        self.sel_lbl = ttk.Label(f, text="Nothing selected. Use the Select tool.", wraplength=300)
        self.sel_lbl.pack(anchor="w", padx=8, pady=3)
        self.insp = ttk.Frame(f)
        self.insp.pack(fill="x", padx=6, pady=(0, 6))
        # edge inspector
        self.fe = ttk.Frame(self.insp)
        self.i_lanes, self.i_speed, self.i_cap, self.i_class, self.i_name = (tk.StringVar() for _ in range(5))
        r = ttk.Frame(self.fe); r.pack(fill="x")
        self._num(r, "lanes", self.i_lanes, 1, 8, 1, 4); self._num(r, "km/h", self.i_speed, 5, 200, 5, 5)
        self._num(r, "veh/h", self.i_cap, 0, 20000, 100, 6)
        r = ttk.Frame(self.fe); r.pack(fill="x", pady=2)
        self._combo(r, self.i_class, ROAD_CLASSES, 11)
        ttk.Entry(r, textvariable=self.i_name, width=14).pack(side="left")
        r = ttk.Frame(self.fe); r.pack(fill="x", pady=2)
        ttk.Button(r, text="Apply", style="Accent.TButton", command=self._apply_road).pack(side="left")
        for txt, m in (("Two-way", "both"), ("One-way", "forward"), ("Flip", "reverse")):
            ttk.Button(r, text=txt, command=lambda m=m: self._dir(m)).pack(side="left", padx=2)
        ttk.Button(r, text="Delete", command=self._delete_selection).pack(side="left", padx=2)
        # building inspector
        self.fb = ttk.Frame(self.insp)
        self.ib_use, self.ib_floors, self.ib_scale, self.ib_rot = tk.StringVar(), tk.StringVar(), tk.StringVar(value="1.0"), tk.StringVar(value="0")
        r = ttk.Frame(self.fb); r.pack(fill="x")
        self._combo(r, self.ib_use, LAND_USES, 11); self._num(r, "floors", self.ib_floors, 1, 80, 1, 4)
        r = ttk.Frame(self.fb); r.pack(fill="x", pady=2)
        self._num(r, "scale", self.ib_scale, 0.3, 4, 0.1, 5); self._num(r, "rotate°", self.ib_rot, -180, 180, 15, 5)
        r = ttk.Frame(self.fb); r.pack(fill="x", pady=2)
        ttk.Button(r, text="Apply", style="Accent.TButton", command=self._apply_building).pack(side="left")
        ttk.Button(r, text="Delete", command=self._delete_selection).pack(side="left", padx=4)
        # node inspector
        self.fn = ttk.Frame(self.insp)
        self.in_ctrl, self.in_cycle, self.in_split = tk.StringVar(), tk.StringVar(value="60"), tk.StringVar(value="0.5")
        r = ttk.Frame(self.fn); r.pack(fill="x")
        self._combo(r, self.in_ctrl, CONTROLS, 11); self._num(r, "cycle s", self.in_cycle, 20, 180, 5, 5)
        r = ttk.Frame(self.fn); r.pack(fill="x", pady=2)
        self._num(r, "east-west share", self.in_split, 0.1, 0.9, 0.05, 5)
        ttk.Button(r, text="Apply", style="Accent.TButton", command=self._apply_node).pack(side="left")

        f = self._lf(t, "Road tool")
        r = self._row(f)
        self.road_cls, self.bridge, self.oneway, self.road_lanes = tk.StringVar(value="secondary"), tk.BooleanVar(), tk.BooleanVar(), tk.IntVar(value=0)
        self._combo(r, self.road_cls, ROAD_CLASSES, 11); self._num(r, "lanes (0=auto)", self.road_lanes, 0, 8, 1, 3)
        r = self._row(f)
        ttk.Checkbutton(r, text="bridge / flyover", variable=self.bridge).pack(side="left")
        ttk.Checkbutton(r, text="one-way", variable=self.oneway).pack(side="left", padx=8)

        f = self._lf(t, "Junction and building tools")
        r = self._row(f)
        self.ctrl = tk.StringVar(value="signal")
        ttk.Label(r, text="junction →").pack(side="left"); self._combo(r, self.ctrl, CONTROLS, 11)
        r = self._row(f)
        self.b_use, self.b_shape = tk.StringVar(value="office"), tk.StringVar(value="rect")
        self.b_floors, self.b_w, self.b_d, self.b_align = tk.IntVar(value=12), tk.IntVar(value=32), tk.IntVar(value=26), tk.BooleanVar(value=True)
        self._combo(r, self.b_use, LAND_USES, 11); self._combo(r, self.b_shape, SHAPES, 9)
        r = self._row(f)
        self._num(r, "floors", self.b_floors, 1, 80, 1, 4); self._num(r, "w", self.b_w, 6, 300, 2, 4); self._num(r, "d", self.b_d, 6, 300, 2, 4)
        ttk.Checkbutton(f, text="align to nearest road", variable=self.b_align).pack(anchor="w", padx=8, pady=(0, 4))
        r = self._row(f)
        self.shape_kind = tk.StringVar(value="building")
        ttk.Label(r, text="shape tool makes").pack(side="left"); self._combo(r, self.shape_kind, ["building", *AREA_KINDS], 10)

        f = self._lf(t, "Region (drag a box with the Region tool)")
        r = self._row(f)
        ttk.Button(r, text="Clear all", command=lambda: self._region_op("clear")).pack(side="left")
        ttk.Button(r, text="Roads", command=lambda: self._region_op("roads")).pack(side="left", padx=3)
        ttk.Button(r, text="Buildings", command=lambda: self._region_op("buildings")).pack(side="left")
        r = self._row(f)
        self.g_space, self.g_class = tk.IntVar(value=110), tk.StringVar(value="residential")
        self._num(r, "grid m", self.g_space, 30, 500, 10, 5); self._combo(r, self.g_class, ROAD_CLASSES, 10)
        ttk.Button(r, text="Fill grid", command=lambda: self._region_op("grid")).pack(side="left")
        r = self._row(f)
        self.f_dens, self.f_use = tk.DoubleVar(value=0.7), tk.StringVar(value="mixed")
        self._num(r, "density", self.f_dens, 0.1, 2.0, 0.1, 4); self._combo(r, self.f_use, LAND_USES, 10)
        ttk.Button(r, text="Fill", command=lambda: self._region_op("fill")).pack(side="left")

        f = self._lf(t, "Custom demand tools")
        r = self._row(f)
        self.z_out, self.z_in, self.fl_vph = tk.IntVar(value=400), tk.IntVar(value=400), tk.IntVar(value=500)
        self._num(r, "zone out", self.z_out, 0, 20000, 50, 6); self._num(r, "in", self.z_in, 0, 20000, 50, 6)
        r = self._row(f)
        self._num(r, "flow veh/h", self.fl_vph, 10, 20000, 50, 6)
        r = self._row(f)
        self.inc_start, self.inc_end, self.inc_speed = tk.IntVar(value=60), tk.IntVar(value=240), tk.DoubleVar(value=0.15)
        self._num(r, "incident from s", self.inc_start, 0, 3600, 30, 5); self._num(r, "to", self.inc_end, 0, 3600, 30, 5)
        r = self._row(f)
        self._num(r, "speed ×", self.inc_speed, 0.02, 1.0, 0.05, 5)
        self.cust_list = tk.Listbox(f, height=4, bg="#0f151b", fg=FG, selectbackground="#2b7343", relief="flat",
                                    highlightthickness=0, exportselection=False)
        self.cust_list.pack(fill="x", padx=6, pady=3)
        ttk.Button(f, text="Remove selected zone / flow / incident", command=self._remove_custom).pack(fill="x", padx=6, pady=(0, 6))

    # ---- Simulate tab
    def _tab_sim(self, t):
        f = self._lf(t, "What does the traffic come from?")
        self.dmode = tk.StringVar(value="auto")
        ttk.Radiobutton(f, text="Buildings (plus anything custom)", value="auto", variable=self.dmode).pack(anchor="w", padx=8)
        ttk.Radiobutton(f, text="Only my custom zones and flows", value="custom", variable=self.dmode).pack(anchor="w", padx=8, pady=(0, 4))
        f = self._lf(t, "Run")
        r = self._row(f)
        ttk.Button(r, text="Traffic assignment", style="Accent.TButton", command=self._run_assign).pack(side="left")
        ttk.Button(r, text="Microsimulation", style="Accent.TButton", command=self._run_micro).pack(side="left", padx=4)
        r = self._row(f)
        from .sumo_bridge import sumo_available
        self.engine = tk.StringVar(value="builtin")
        self._combo(r, self.engine, ["builtin"] + (["sumo"] if sumo_available() else []), 8)
        self.dur, self.warm = tk.IntVar(value=300), tk.IntVar(value=240)
        self._num(r, "run s", self.dur, 60, 3600, 60, 5); self._num(r, "warm-up", self.warm, 0, 1200, 60, 5)
        r = self._row(f)
        self.dmult, self.trucks, self.buses = tk.DoubleVar(value=1.0), tk.IntVar(value=6), tk.IntVar(value=2)
        self._num(r, "demand ×", self.dmult, 0.1, 3.0, 0.1, 4); self._num(r, "trucks %", self.trucks, 0, 60, 1, 3)
        self._num(r, "buses %", self.buses, 0, 40, 1, 3)
        r = self._row(f)
        self.profile = tk.StringVar(value="flat")
        ttk.Label(r, text="demand over time").pack(side="left", padx=(0, 4))
        self._combo(r, self.profile, ["flat", "rush hour peak", "surge", "fading"], 13)
        self.prog = ttk.Progressbar(f, mode="determinate")
        self.prog.pack(fill="x", padx=6, pady=6)
        self.metrics = tk.Text(t, height=16, bg="#0f151b", fg=FG, relief="flat", highlightthickness=0,
                               font=("Courier", 9), wrap="none")
        self.metrics.pack(fill="x", padx=8, pady=5)

    # ---- Scenarios tab
    def _tab_scen(self, t):
        f = self._lf(t, "Scenarios in this session")
        self.sc_name = ttk.Entry(f)
        self.sc_name.insert(0, "my-scenario")
        self.sc_name.pack(fill="x", padx=6, pady=(6, 3))
        r = self._row(f)
        ttk.Button(r, text="Fork from active", style="Accent.TButton", command=self._fork).pack(side="left")
        ttk.Button(r, text="Save", command=self._save).pack(side="left", padx=4)
        self.sc_list = tk.Listbox(f, height=6, bg="#0f151b", fg=FG, selectbackground="#2b7343", relief="flat",
                                  highlightthickness=0, exportselection=False)
        self.sc_list.pack(fill="x", padx=6, pady=4)
        self.sc_list.bind("<<ListboxSelect>>", self._switch)
        ttk.Button(f, text="Compare all with baseline (HTML report)", command=self._compare).pack(fill="x", padx=6, pady=(0, 6))
        f = self._lf(t, "Saved on disk")
        r = self._row(f)
        self.saved = tk.StringVar()
        self.saved_box = self._combo(r, self.saved, self.ws.list_scenarios(), 18)
        ttk.Button(r, text="Open", command=self._open_saved).pack(side="left")

    # ---- View tab
    def _tab_view(self, t):
        f = self._lf(t, "Map colouring")
        ttk.Combobox(f, values=list(MODES), textvariable=self.mode, state="readonly").pack(fill="x", padx=6, pady=6)
        self.mode.trace_add("write", lambda *a: None if self._quiet else self.redraw())
        self.show_b, self.show_bn, self.show_d = tk.BooleanVar(value=True), tk.BooleanVar(value=True), tk.BooleanVar(value=True)
        for txt, v in (("Buildings", self.show_b), ("Fine detail (roof units, markings, trees)", self.show_d),
                       ("Circle worst bottlenecks", self.show_bn)):
            ttk.Checkbutton(f, text=txt, variable=v, command=self.redraw).pack(anchor="w", padx=8, pady=1)
        ttk.Label(f, text="Colour modes need a simulation run first.", style="Muted.TLabel").pack(anchor="w", padx=8, pady=6)

    # ------------------------------------------------------------------ background work (thread-safe)
    def _bg(self, fn, done, busy="Working..."):
        self.status.set(busy)
        self.prog.configure(mode="indeterminate"); self.prog.start(12)

        def work():
            try:
                self.q.put(("done", (done, fn(lambda m: self.q.put(("status", m))), None)))
            except Exception as exc:
                self.q.put(("done", (done, None, exc)))
        threading.Thread(target=work, daemon=True).start()

    def _poll(self):
        try:
            while True:
                tag, payload = self.q.get_nowait()
                if tag == "status":
                    self.status.set(payload)
                else:
                    done, val, err = payload
                    self.prog.stop(); self.prog.configure(mode="determinate", value=0)
                    if err:
                        self.status.set("Failed")
                        self._error(str(err))
                    else:
                        done(val)
        except queue.Empty:
            pass
        self.after(100, self._poll)

    def _error(self, msg):
        w = tk.Toplevel(self)
        w.title("urbansim: something went wrong")
        w.configure(bg=PANEL)
        t = tk.Text(w, width=84, height=12, bg="#0f151b", fg=FG, wrap="word", relief="flat")
        t.insert("1.0", msg)
        t.pack(padx=10, pady=10)
        ttk.Button(w, text="Close", command=w.destroy).pack(pady=(0, 10))

    def _safe(self, fn):
        try:
            return fn()
        except Exception as exc:
            self._error(str(exc))

    # ------------------------------------------------------------------ place actions
    def _search(self):
        q = self.q_entry.get().strip()
        if q:
            self._bg(lambda say: City.search(q), self._show_results, f"Searching for {q}...")

    def _show_results(self, places):
        self.places = places
        self.res_list.delete(0, "end")
        for p in places:
            self.res_list.insert("end", p.name[:70])
        if places:
            self.res_list.selection_set(0)
        self.status.set(f"{len(places)} found. Press 'Download and open selected'." if places else
                        "No places found. Try a nearby larger town, or type coordinates.")

    def _load_selected(self):
        if not self.places:
            return self._search()
        sel = self.res_list.curselection() or (0,)
        p, r, det = self.places[sel[0]], self.radius.get(), "full" if self.detail.get() else "normal"
        self._bg(lambda say: City.load(p, radius=r, progress=say, detail=det), lambda c: self.set_city(c, base=True),
                 f"Downloading {p.short}...")

    def _demo(self):
        self._bg(lambda say: City.synthetic(), lambda c: self.set_city(c, base=True), "Building demo city...")

    def _template(self):
        k = self.tpl.get()
        self._bg(lambda say: City.template(k), lambda c: self.set_city(c, base=True), f"Creating {k}...")

    def _blank_canvas(self):
        self.set_city(City.blank(self.blank_size.get()).finalize(False), base=True)
        self.nb.select(1)
        self.tool.set("road"); self._tool_changed()

    def _diagnose(self):
        from .osm import diagnose
        import io, contextlib

        def work(say):
            buf = io.StringIO()
            with contextlib.redirect_stdout(buf):
                diagnose()
            return buf.getvalue()
        self._bg(work, lambda txt: self._error("Connection test\n\n" + txt), "Testing servers...")

    def set_city(self, city: City, base: bool = False):
        if base:
            self.scenarios.clear()
            self.base = city
            city.scenario = "baseline"
        self.scenarios[city.scenario] = city
        self.city = city
        self.micro, self.playing, self.sel, self.region = None, False, None, None
        self.dmode.set(city.sim_opts.get("demand_mode", "auto"))
        self._refresh_list()
        self._show_inspector()
        self._quiet = True
        self.mode.set("style")
        self._quiet = False
        self.redraw(reset_view=True)
        n = len(city.buildings)
        self.show_d.set(n < 6000)
        self.status.set(f"{city.name}: {len(city.edges)} road segments, {n} buildings. Pick a tool above to edit.")

    def _refresh_list(self):
        self.sc_list.delete(0, "end")
        for i, n in enumerate(self.scenarios):
            self.sc_list.insert("end", n + ("  (baseline)" if self.scenarios[n] is self.base else ""))
            if self.scenarios[n] is self.city:
                self.sc_list.selection_set(i)
        self.saved_box["values"] = self.ws.list_scenarios()
        self._refresh_custom()

    def _refresh_custom(self):
        self.cust_list.delete(0, "end")
        if not self.city:
            return
        c = self.city.custom
        for z in c["zones"]:
            self.cust_list.insert("end", f"zone: {z['name']}  out {z['produces']:.0f} / in {z['attracts']:.0f}")
        for f in c["flows"]:
            self.cust_list.insert("end", f"flow: {f['name']}  {f['vph']:.0f} veh/h")
        for i in c["incidents"]:
            self.cust_list.insert("end", f"incident: road {i['edge']}  {i['start']:.0f}-{i['end']:.0f}s")

    def _remove_custom(self):
        s = self.cust_list.curselection()
        if not (s and self.city):
            return
        i, c = s[0], self.city.custom
        for kind in ("zones", "flows", "incidents"):
            if i < len(c[kind]):
                self.city.remove_custom(kind, i); break
            i -= len(c[kind])
        self.redraw()

    # ------------------------------------------------------------------ drawing
    def _blank(self):
        self.ax.clear(); self.ax.set_facecolor(THEME["bg"]); self.ax.set_axis_off()
        self.ax.text(0.5, 0.5, "Search for any place on the left,\nor start from a template or blank canvas.",
                     color=MUTED, ha="center", va="center", transform=self.ax.transAxes, fontsize=14)
        self.canvas.draw_idle()

    def _result(self):
        if not self.city:
            return None
        return self.city.results.get("assignment") or self.city.results.get("micro")

    def _subtitle(self):
        r = self.city.results.get("assignment") if self.city else None
        if not r:
            return None
        m = r.metrics
        return (f"{m['avg_speed_kmh']:.0f} km/h average · delay {m['total_delay_veh_h']:.0f} veh-h · "
                f"{m['pct_over_capacity']:.1f}% of network over capacity · {m['trips_per_hour']:.0f} trips/h")

    def redraw(self, reset_view: bool = False):
        if not self.city:
            return
        ext = None
        if not reset_view and self.renderer is not None:
            (a, b), (c, d) = self.ax.get_xlim(), self.ax.get_ylim()
            ext = (a, c, b, d)
        self.renderer = CityRenderer(self.city)
        mode = self.mode.get()
        base = self.base if self.base is not self.city else None
        self.renderer.draw(self.ax, mode, self._result() if mode != "style" else None, base, self.show_b.get(), ext,
                           f"{self.city.name} · {self.city.scenario}", 6 if self.show_bn.get() else 0,
                           details=self.show_d.get(), subtitle=self._subtitle(), region=self.region)
        self.ax.set_aspect("equal", adjustable="datalim")
        self.ax.apply_aspect()
        self.renderer.rescale(self.ax)
        self._apply_selection_highlight()
        self._invalidate()
        self.canvas.draw_idle()
        self._show_metrics()
        self._refresh_custom()

    def _apply_selection_highlight(self):
        if not self.sel or not self.renderer:
            return
        k, i = self.sel
        c = self.city
        if (k == "edge" and i not in c.edges) or (k == "building" and i not in c.buildings) or (k == "node" and i not in c.nodes):
            self.sel = None; self._show_inspector(); return
        self.renderer.select(edges=[i] if k == "edge" else None, building=i if k == "building" else None,
                             node=i if k == "node" else None)

    def _invalidate(self):
        self.bg = None

    def _show_metrics(self):
        t = self.metrics
        t.delete("1.0", "end")
        if not self.city:
            return
        res = self.city.results.get("assignment")
        lines = [f"scenario: {self.city.scenario}"]
        for e in self.city.edit_log[-5:]:
            lines.append(f" · {e['text'][:46]}")
        base_res = self.base.results.get("assignment") if self.base is not self.city and self.base else None
        if res:
            m, bm = res.metrics, (base_res.metrics if base_res else None)

            def row(label, key, fmt="{:.1f}"):
                s = f"{label:<16}{fmt.format(m[key]):>9}"
                if bm and abs(bm[key]) > 1e-9:
                    s += f"  {(m[key] - bm[key]) / bm[key] * 100:+.1f}%"
                lines.append(s)
            lines.append(f"demand from: {res.demand.source}")
            row("avg speed km/h", "avg_speed_kmh"); row("trip time min", "avg_trip_time_min")
            row("delay veh-h", "total_delay_veh_h", "{:.0f}"); row("over capacity %", "pct_over_capacity")
            row("worst v/c", "max_vc", "{:.2f}")
            if m["unserved_trips"] > 1:
                lines.append(f"unreachable trips: {m['unserved_trips']:.0f}/h")
        mc = self.city.results.get("micro")
        if mc:
            mm = mc.metrics
            lines += ["", f"microsim ({mc.params.get('engine')}):", f"  speed {mm['avg_speed_kmh']:.1f} km/h",
                      f"  trip {mm['mean_travel_time_min']:.1f} min", f"  throughput {mm['throughput_per_hour']:.0f}/h"]
        t.insert("1.0", "\n".join(lines))

    # ------------------------------------------------------------------ picking
    def _tol(self, px=11):
        x0, x1 = self.ax.get_xlim()
        return px * (x1 - x0) / max(self.ax.bbox.width, 1)

    def _pick(self, x, y):
        c = self.city
        n, d = c.nearest_node(x, y, self._tol(12))
        if n is not None:
            return ("node", n)
        b, d = c.nearest_building(x, y, 90.0)
        if b is not None and (MPath(c.buildings[b].poly).contains_point((x, y)) or d < self._tol(12)):
            return ("building", b)
        e, d, _ = c.nearest_edge(x, y, self._tol(10))
        if e is not None:
            return ("edge", e)
        return None

    # ------------------------------------------------------------------ canvas events
    def _press(self, ev):
        if not self.city or ev.inaxes is not self.ax or ev.xdata is None:
            return
        if ev.button in (2, 3):
            return self._start_pan(ev)
        x, y, c, tool = ev.xdata, ev.ydata, self.city, self.tool.get()
        try:
            if tool == "select":
                hit = self._pick(x, y)
                self._set_selection(hit)
                if hit and hit[0] in ("node", "building"):
                    self._drag = dict(kind=hit[0], id=hit[1], x0=x, y0=y, px=(ev.x, ev.y), moved=False)
                elif not hit:
                    self._start_pan(ev)
            elif tool in ("erase", "region"):
                self._drag = dict(kind=tool, x0=x, y0=y, px=(ev.x, ev.y), moved=False)
            elif tool == "road":
                self.path_pts.append((x, y))
                if ev.dblclick and len(self.path_pts) >= 2:
                    self._finish_road()
                else:
                    self._preview()
            elif tool == "shape":
                self.path_pts.append((x, y))
                if ev.dblclick and len(self.path_pts) >= 3:
                    self._finish_shape()
                else:
                    self._preview()
            elif tool == "junction":
                n, d = c.nearest_node(x, y, self._tol(16))
                if n is not None:
                    c.set_intersection(n, self.ctrl.get()); self._set_selection(("node", n)); self.redraw()
            elif tool == "building":
                self._place_building(x, y)
            elif tool == "zone":
                c.add_zone(x, y, self.z_out.get(), self.z_in.get()); self.redraw()
            elif tool == "flow":
                if self.flow_from is None:
                    self.flow_from = (x, y); self.status.set("Now click the destination.")
                else:
                    c.add_flow(self.flow_from, (x, y), self.fl_vph.get()); self.flow_from = None; self.redraw()
            elif tool == "incident":
                e, d, _ = c.nearest_edge(x, y, self._tol(14))
                if e is not None:
                    c.add_incident(e, self.inc_start.get(), self.inc_end.get(), self.inc_speed.get(),
                                   max(self.inc_speed.get(), 0.1)); self.redraw()
        except Exception as exc:
            self._error(str(exc))

    def _release(self, ev):
        if self._pan:
            self._pan = None
            if self.renderer:
                for a in self.renderer.bld_artists:
                    a.set_visible(self.show_b.get())
            self._invalidate(); self.canvas.draw_idle()
        d, self._drag = self._drag, None
        if not d or ev.xdata is None:
            if d:
                self._clear_rubber()
            return
        x, y, c = ev.xdata, ev.ydata, self.city
        self._clear_rubber()
        try:
            far = math.hypot(ev.x - d["px"][0], ev.y - d["px"][1]) > 7
            if d["kind"] == "node" and far:
                c.move_node(d["id"], x, y); self.redraw()
            elif d["kind"] == "building" and far:
                c.move_building(d["id"], x - d["x0"], y - d["y0"]); self.redraw()
            elif d["kind"] == "region" and far:
                self.region = (min(d["x0"], x), min(d["y0"], y), max(d["x0"], x), max(d["y0"], y))
                self.status.set("Region set. Use the Region buttons in the Edit tab."); self.redraw()
            elif d["kind"] == "erase":
                if far:
                    bb = (min(d["x0"], x), min(d["y0"], y), max(d["x0"], x), max(d["y0"], y))
                    c.clear_area(bb, roads=True, buildings=True, areas=True)
                else:
                    self._erase_at(x, y)
                self.sel = None; self._show_inspector(); self.redraw()
            else:
                self.redraw() if far else None
        except Exception as exc:
            self._error(str(exc))

    def _erase_at(self, x, y):
        c = self.city
        hit = self._pick(x, y)
        if hit and hit[0] == "building":
            c.remove_building(hit[1])
        elif hit and hit[0] in ("edge", "node"):
            e = hit[1] if hit[0] == "edge" else c.nearest_edge(x, y, self._tol(16))[0]
            if e is not None:
                c.remove_road(e)
        else:
            c.remove_area_at(x, y)

    def _start_pan(self, ev):
        self._pan = (ev.x, ev.y, self.ax.get_xlim(), self.ax.get_ylim())
        if self.renderer:
            for a in self.renderer.bld_artists:
                a.set_visible(False)

    def _motion(self, ev):
        if self._pan:
            x0, y0, xl, yl = self._pan
            k = (xl[1] - xl[0]) / max(self.ax.bbox.width, 1)
            self.ax.set_xlim(xl[0] - (ev.x - x0) * k, xl[1] - (ev.x - x0) * k)
            self.ax.set_ylim(yl[0] - (ev.y - y0) * k, yl[1] - (ev.y - y0) * k)
            self.canvas.draw_idle()
            return
        if ev.inaxes is not self.ax or ev.xdata is None or not self.city:
            return
        d = self._drag
        if d:
            if math.hypot(ev.x - d["px"][0], ev.y - d["px"][1]) > 7:
                d["moved"] = True
                if d["kind"] in ("erase", "region"):
                    self._rubber(d["x0"], d["y0"], ev.xdata, ev.ydata)
                elif d["kind"] == "building":
                    b = self.city.buildings[d["id"]]
                    self.renderer.selb.set_verts([b.poly + np.array([ev.xdata - d["x0"], ev.ydata - d["y0"]])])
                    self.canvas.draw_idle()
                elif d["kind"] == "node":
                    self.renderer.seln.set_offsets([[ev.xdata, ev.ydata]]); self.canvas.draw_idle()
            return
        e, dist, _ = self.city.nearest_edge(ev.xdata, ev.ydata, self._tol(10))
        if e is not None and self.tool.get() in ("select", "erase", "incident"):
            ed = self.city.edges[e]
            res, extra = self._result(), ""
            if res is not None:
                fl, vc = res.edge_values("flow").get(e), res.edge_values("vc").get(e)
                extra = f" · {fl:.0f} veh/h · v/c {vc:.2f}" if fl is not None else ""
            self.status.set(f"{ed.label} · {ed.road} · {ed.lanes} lane(s) · {ed.speed:.0f} km/h{extra}")

    def _rubber(self, x0, y0, x1, y1):
        self._clear_rubber()
        self._rb = Rectangle((min(x0, x1), min(y0, y1)), abs(x1 - x0), abs(y1 - y0), fill=True,
                             fc=(1, 0.42, 0.42, 0.10) if self.tool.get() == "erase" else (1, 0.82, 0.4, 0.10),
                             ec=THEME["bad"] if self.tool.get() == "erase" else THEME["select"], ls="--", lw=1.2, zorder=30)
        self.ax.add_patch(self._rb)
        self.canvas.draw_idle()

    def _clear_rubber(self):
        if self._rb is not None:
            try:
                self._rb.remove()
            except Exception:
                pass
            self._rb = None

    def _scroll(self, ev):
        if ev.inaxes is self.ax and ev.xdata is not None:
            self._zoom(0.8 if ev.button == "up" else 1.25, ev.xdata, ev.ydata)

    def _zoom(self, f, cx=None, cy=None):
        if not self.city:
            return
        (x0, x1), (y0, y1) = self.ax.get_xlim(), self.ax.get_ylim()
        cx = (x0 + x1) / 2 if cx is None else cx
        cy = (y0 + y1) / 2 if cy is None else cy
        self.ax.set_xlim(cx + (x0 - cx) * f, cx + (x1 - cx) * f)
        self.ax.set_ylim(cy + (y0 - cy) * f, cy + (y1 - cy) * f)
        self.ax.apply_aspect()
        if self.renderer:
            self.renderer.rescale(self.ax)
        self._invalidate(); self.canvas.draw_idle()

    def _key(self, ev):
        if ev.key == "enter":
            if self.tool.get() == "road" and len(self.path_pts) >= 2:
                self._finish_road()
            elif self.tool.get() == "shape" and len(self.path_pts) >= 3:
                self._finish_shape()

    def _cancel(self):
        self.path_pts, self.flow_from = [], None
        if self.city:
            self.redraw()

    def _tool_changed(self):
        self.path_pts, self.flow_from = [], None
        self.hint.set(next(h for k, _, h in TOOLS if k == self.tool.get()))
        if self.tool.get() in ("road", "junction", "building", "shape", "region", "zone", "flow", "incident"):
            self.nb.select(1)

    def _preview(self):
        xs, ys = zip(*self.path_pts)
        self.ax.plot(xs, ys, color=THEME["select"], lw=2, marker="o", ms=4, zorder=30)
        self._invalidate(); self.canvas.draw_idle()

    # ------------------------------------------------------------------ editing actions
    def _place_building(self, x, y):
        c, ang = self.city, 0.0
        if self.b_align.get():
            _, a = c._nearest_segment(np.array([[x, y]]))
            ang = float(a[0])
        c.add_building(x, y, self.b_w.get(), self.b_d.get(), self.b_use.get(), self.b_floors.get(),
                       self.b_shape.get(), angle=ang)
        self.redraw()

    def _finish_road(self):
        pts, self.path_pts = self.path_pts, []
        try:
            ids = self.city.add_road(pts, road=self.road_cls.get(), lanes=self.road_lanes.get() or None,
                                     oneway=self.oneway.get(), bridge=self.bridge.get(), snap=self._tol(16),
                                     name="New road")
            self._set_selection(("edge", ids[0]))
        except Exception as exc:
            self._error(str(exc))
        self.redraw()

    def _finish_shape(self):
        pts, self.path_pts = self.path_pts, []
        try:
            if self.shape_kind.get() == "building":
                b = self.city.add_polygon_building(pts, self.b_use.get(), self.b_floors.get())
                self._set_selection(("building", b))
            else:
                self.city.add_area(self.shape_kind.get(), pts)
        except Exception as exc:
            self._error(str(exc))
        self.redraw()

    def _set_selection(self, sel):
        self.sel = sel
        self._show_inspector()
        if self.renderer and sel:
            self._apply_selection_highlight()
            self.canvas.draw_idle()
        elif self.renderer:
            self.renderer.select()
            self.canvas.draw_idle()

    def _show_inspector(self):
        for f in (self.fe, self.fb, self.fn):
            f.pack_forget()
        if not self.sel or not self.city:
            self.sel_lbl.config(text="Nothing selected. Use the Select tool.")
            return
        k, i, c = *self.sel, self.city
        if k == "edge" and i in c.edges:
            e = c.edges[i]
            self.sel_lbl.config(text=f"{e.label}: {e.road}, {e.length:.0f} m"
                                     f"{', bridge' if e.elevated else ''}{', one-way' if c.twin(i) is None else ''}")
            self.i_lanes.set(str(e.lanes)); self.i_speed.set(f"{e.speed:.0f}")
            self.i_cap.set("" if e.cap_override is None else f"{e.cap_override:.0f}")
            self.i_class.set(e.road); self.i_name.set(e.name)
            self.fe.pack(fill="x")
        elif k == "building" and i in c.buildings:
            b = c.buildings[i]
            self.sel_lbl.config(text=f"Building #{i}: {b.area:.0f} m², {b.floors:g} floors")
            self.ib_use.set(b.use); self.ib_floors.set(f"{b.floors:g}"); self.ib_scale.set("1.0"); self.ib_rot.set("0")
            self.fb.pack(fill="x")
        elif k == "node" and i in c.nodes:
            n = c.nodes[i]
            self.sel_lbl.config(text=f"Junction #{i}")
            self.in_ctrl.set(n.control); self.in_cycle.set(f"{n.cycle:.0f}"); self.in_split.set(f"{n.split:.2f}")
            self.fn.pack(fill="x")

    def _apply_road(self):
        if not self.sel or self.sel[0] != "edge":
            return
        try:
            cap = float(self.i_cap.get()) if self.i_cap.get().strip() else None
            self.city.set_road(self.sel[1], lanes=int(float(self.i_lanes.get())), speed=float(self.i_speed.get()),
                               capacity=cap, road=self.i_class.get() or None, name=self.i_name.get())
            self.redraw(); self._show_inspector()
        except ValueError:
            self._error("Lanes, speed and capacity must be numbers.")

    def _apply_building(self):
        if not self.sel or self.sel[0] != "building":
            return
        try:
            i = self.sel[1]
            self.city.set_building(i, use=self.ib_use.get(), floors=float(self.ib_floors.get()))
            sc, rot = float(self.ib_scale.get()), math.radians(float(self.ib_rot.get()))
            if abs(sc - 1) > 1e-6 or abs(rot) > 1e-6:
                self.city.transform_building(i, sc, rot)
            self.redraw(); self._show_inspector()
        except ValueError:
            self._error("Floors, scale and rotation must be numbers.")

    def _apply_node(self):
        if not self.sel or self.sel[0] != "node":
            return
        i, ctrl = self.sel[1], self.in_ctrl.get()
        try:
            if ctrl == "signal":
                self.city.set_signal(i, float(self.in_cycle.get()), float(self.in_split.get()))
            else:
                self.city.set_intersection(i, ctrl)
            self.redraw()
        except ValueError:
            self._error("Cycle and share must be numbers.")

    def _dir(self, mode):
        if self.sel and self.sel[0] == "edge":
            e = self.sel[1]
            self.city.set_direction(e, mode)
            if e not in self.city.edges:
                self.sel = None
            self.redraw(); self._show_inspector()

    def _delete_selection(self):
        if not (self.sel and self.city):
            return
        k, i = self.sel
        c = self.city
        if k == "edge" and i in c.edges:
            c.remove_road(i)
        elif k == "building" and i in c.buildings:
            c.remove_building(i)
        elif k == "node":
            for e in {e.id for e in c.edges.values() if i in (e.u, e.v)}:
                if e in c.edges:
                    c.remove_road(e)
        self.sel = None
        self._show_inspector(); self.redraw()

    def _region_op(self, op):
        if not self.region or not self.city:
            self._error("Draw a region first: choose the Region tool and drag a box on the map.")
            return
        c, bb = self.city, self.region
        try:
            if op == "clear":
                c.clear_area(bb, roads=True, buildings=True, areas=True)
            elif op == "roads":
                c.clear_area(bb, roads=True, buildings=False)
            elif op == "buildings":
                c.clear_area(bb, roads=False, buildings=True)
            elif op == "grid":
                c.generate_grid(bb, self.g_space.get(), self.g_class.get(), jitter=self.g_space.get() * 0.06)
            elif op == "fill":
                n = c.fill_buildings(bb, density=self.f_dens.get(), use=self.f_use.get())
                self.status.set(f"Added {n} buildings")
            self.redraw()
        except Exception as exc:
            self._error(str(exc))

    def _undo(self):
        if self.city and self.city.undo():
            self.sel = None; self._show_inspector(); self.redraw()

    def _redo(self):
        if self.city and self.city.redo():
            self.redraw()

    # ------------------------------------------------------------------ scenarios
    def _fork(self):
        if not self.city:
            return
        name = self.sc_name.get().strip() or "scenario"
        base_name, k = name, 2
        while name in self.scenarios:
            name, k = f"{base_name}-{k}", k + 1
        self.set_city(self.city.fork(name))
        self.status.set(f"Forked '{name}'. Edit freely; the baseline is untouched.")

    def _switch(self, ev):
        s = self.sc_list.curselection()
        if s:
            name = list(self.scenarios)[s[0]]
            if self.scenarios[name] is not self.city:
                self.city, self.micro, self.sel = self.scenarios[name], None, None
                self.dmode.set(self.city.sim_opts.get("demand_mode", "auto"))
                self._show_inspector(); self.redraw(True)

    def _save(self):
        if self.city:
            d = self.ws.save_scenario(self.city)
            self.saved_box["values"] = self.ws.list_scenarios()
            self.status.set(f"Saved to {d}")

    def _open_saved(self):
        n = self.saved.get()
        if n:
            c = self.ws.load_scenario(n)
            self.scenarios[c.scenario] = c
            self.base = self.base or c
            self.set_city(c)

    def _compare(self):
        if not self.base or self.base is self.city and len(self.scenarios) < 2:
            self._error("Fork a scenario, edit it, then compare it with the baseline.")
            return
        others = [c for c in self.scenarios.values() if c is not self.base]

        def work(say):
            say("Simulating all scenarios and building the report...")
            return self.ws.save_comparison(compare(self.base, *others))
        self._bg(work, lambda d: (webbrowser.open((Path(d) / "report.html").resolve().as_uri()),
                                  self.status.set(f"Report saved: {d}/report.html")), "Building report...")

    # ------------------------------------------------------------------ simulation + playback
    def _sim_setup(self):
        c = self.city
        t, b = self.trucks.get() / 100, self.buses.get() / 100
        prof = {"flat": None, "rush hour peak": [0.5, 1.0, 1.7, 1.0, 0.6], "surge": [0.4, 0.4, 2.0, 0.4],
                "fading": [1.8, 1.2, 0.7, 0.3]}[self.profile.get()]
        c.set_sim(demand_mode=self.dmode.get(), vehicle_mix={"car": max(1 - t - b, 0.05), "truck": t, "bus": b},
                  profile=prof or [])

    def _run_assign(self):
        if self.city:
            self._sim_setup()
            c = self.city
            self._bg(lambda say: c.assign(), lambda r: (self.mode.set("vc"), self.redraw(), self.status.set(repr(r))),
                     "Solving traffic equilibrium...")

    def _run_micro(self):
        if not self.city:
            return
        self._sim_setup()
        c, eng, dur, wu, dm = self.city, self.engine.get(), self.dur.get(), self.warm.get(), self.dmult.get()
        self._bg(lambda say: c.simulate(engine=eng, duration=dur, warmup=wu, demand_fraction=dm), self._micro_done,
                 f"Running {eng} microsimulation...")

    def _micro_done(self, res):
        self.micro, self.frame = res, 0
        self.scrub.configure(to=max(res.n_frames - 1, 1))
        self.redraw()
        self.playing = True
        self.play_btn.config(text="Pause")
        self._tick()

    def _toggle_play(self):
        self.playing = not self.playing
        self.play_btn.config(text="Pause" if self.playing else "Play")
        if self.playing:
            self._tick()

    def _scrub(self, v):
        if self.micro and not self.playing:
            self.frame = int(float(v)); self._draw_frame()

    def _tick(self):
        if not (self.playing and self.micro):
            return
        self.frame = (self.frame + 1) % self.micro.n_frames
        self.scrub.set(self.frame)
        self._draw_frame()
        self.after(50, self._tick)

    def _draw_frame(self):
        if not (self.micro and self.renderer):
            return
        if self.bg is None:
            self.renderer.veh.set_visible(False)
            self.canvas.draw()
            self.bg = self.canvas.copy_from_bbox(self.ax.bbox)
            self.renderer.veh.set_visible(True)
        x, y, v = self.micro.vehicle_positions(self.frame)
        self.renderer.set_vehicles(x, y, v, 50.0, self.micro.vehicle_kinds(self.frame))
        self.canvas.restore_region(self.bg)
        self.ax.draw_artist(self.renderer.veh)
        self.canvas.blit(self.ax.bbox)
        self.status.set(f"t = {int(self.micro.frames['t'][self.frame])} s · {len(x)} vehicles")


def launch(city: City | None = None, workspace="urbansim_workspace"):
    app = App(city, workspace)
    app.mainloop()
    return app


if __name__ == "__main__":
    launch()
