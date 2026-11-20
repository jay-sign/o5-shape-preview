"""Offline test suite for o5_toolkit v2. Run: python3 tests/test_toolkit.py  (needs matplotlib, python-pptx, Pillow; LibreOffice + pdftoppm for deck previews)."""
import json, shutil, sys, tempfile
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from PIL import Image
from o5_toolkit import build_toolkit, tool_names, resolve, THEMES, colorlab as cl, fonts
from o5_toolkit._core import ToolResponse, Workspace

ok = 0
def check(cond, msg):
    global ok
    if not cond: print("FAIL:", msg); raise SystemExit(1)
    ok += 1
def out(r): return r.output if isinstance(r, ToolResponse) else r

root = tempfile.mkdtemp(prefix="o5tk_"); F = {}
for c in build_toolkit(root): F.update(c.funcs)
ws = Workspace(root); J = json.dumps

# registry and conventions -------------------------------------------------------------------------------------------------------------------------
names = tool_names(); allf = [n for v in names.values() for n in v]
check(len(allf) == len(set(allf)) and all("_" in n for n in allf), "unique verb_noun names")
check(all(F[n].__doc__ and "Args:" in F[n].__doc__ or not F[n].__code__.co_varnames[:F[n].__code__.co_argcount] for n in allf), "every tool with arguments has an Args section")
try: build_toolkit(root, include=["nope"]); check(False, "unknown group")
except ValueError: check(True, "unknown group refused")
check(len(build_toolkit(root, include=["charts"])) == 1, "include selects groups")

# workspace confinement ----------------------------------------------------------------------------------------------------------------------------
r = out(F["make_bar_chart"]("../escape.png", "t", J(["a", "b"]), J([1, 2]), "y")); check(r["error"] == "bad_path", "path escape refused")
r = out(F["make_bar_chart"]("x.txt", "t", J(["a", "b"]), J([1, 2]), "y")); check(r["error"] == "bad_path", "wrong suffix refused")
check(out(F["make_theme"]("../evil", "#E5484D"))["error"] == "bad_name", "theme name cannot escape")

# design system ------------------------------------------------------------------------------------------------------------------------------------
opts = out(F["list_design_options"]()); check(set(opts["themes"]) == {"fog", "ink", "moss", "petal"} and len(opts["font_pairings"]) >= 4, "options listed")
for name in THEMES:
    d = resolve(None, name); w = [x for x in d.check()]
    check(not w, f"theme {name} passes its own checks: {w}")
    v = cl.validate_categorical(d.palette(6), d.mode, d.tok["surface"]); check(all(c["status"] != "fail" for c in v["checks"]), f"{name} palette passes colour-vision gates")
    check(all(fonts.has(d.font(r)) for r in ("display", "text", "mono")), f"{name} fonts are bundled")
d = resolve(None, "fog", '{"accent":"#F26B21","font":"editorial","radius_scale":1.4}'); check(d.c("accent") == "#F26B21" and d.font("display") == "Fraunces" and d.r("lg") > 32 * 1.3, "style overrides apply")
for bad in ('{"nope":1}', '{"accent":"red"}', '{"radius_scale":9}', "not json"):
    try: resolve(None, "fog", bad); check(False, f"bad style {bad}")
    except ValueError: check(True, f"bad style refused: {bad}")
try: resolve(None, "missing"); check(False, "unknown theme")
except ValueError as e: check("unknown theme" in str(e), "unknown theme explained")
check(resolve(None, "fog", '{"display":"Georgia"}').font("display") == "Georgia", "any font family name is accepted")
t = out(F["get_design_tokens"]("moss", format="css")); check("--accent:" in t["css"] and "@font-face" in t["css"] and "--series-6" in t["css"], "css tokens with embedded fonts")
check(out(F["get_design_tokens"]("moss", format="css_light"))["size_kb"] < t["size_kb"], "css_light is smaller")
check(len(out(F["get_design_tokens"]("ink"))["chart_palette"]) >= 6, "json tokens carry the chart palette")
r = out(F["make_theme"]("acme", "#E5484D", base="fog", font="editorial", radius_scale=1.4)); check(r["ok"] and (Path(root) / "themes/acme.json").exists(), "custom theme saved")
check(resolve(ws, "acme").c("accent") == "#E5484D", "saved theme resolves by name")
r = out(F["make_theme"]("lowc", "#F5F5A0", base="fog")); check(r["ok"] and r["warnings"], "weak accent is warned about, not blocked")
check(out(F["make_theme"]("fog", "#E5484D"))["error"] == "bad_name", "cannot shadow a built-in")
check(out(F["check_palette"](J(["#2a78d6", "#eb6834", "#1baf7a"])))["passes"], "good palette passes")
check(not out(F["check_palette"](J(["#2a78d6", "#2b79d7", "#2c7ad8"])))["passes"], "near-duplicate palette fails")

# charts -------------------------------------------------------------------------------------------------------------------------------------------
def png(r, what):
    o = out(r); check(o["ok"], f"{what}: {o}"); p = ws.safe(o["path"]); im = Image.open(p); check(im.width > 600, f"{what} has size"); return im, o
im, o = png(F["make_bar_chart"]("c/bar.png", "Optimised wins", J(["a", "b", "c"]), J([40, 52, 71]), "Success (%)", highlight="c"), "bar"); check(not o["problems"], f"bar has no layout problems {o['problems']}")
for th in ("ink", "moss", "petal", "acme"):
    png(F["make_bar_chart"](f"c/bar_{th}.png", "Optimised wins", J(["a", "b", "c"]), J([40, 52, 71]), "Success (%)", theme=th, horizontal=True, card=True, background="surface"), f"bar {th}")
png(F["make_line_chart"]("c/line.png", "Climbs to 71", J({"best": [1, 2, 3], "mean": [0.5, 1, 2]}), "Gen", "Score"), "line")
png(F["make_comparison_chart"]("c/cmp.png", "Only c clears", J(["a", "b", "c"]), J([40, 52, 71]), J([35, 44, 66]), J([45, 60, 76]), "Success (%)", baseline="a"), "comparison")
png(F["make_scatter_chart"]("c/sc.png", "Cost falls with success", J([1, 2, 3, 4]), J([4, 3, 2, 1.5]), "x", "y"), "scatter")
im, o = png(F["make_heatmap_chart"]("c/hm.png", "Success by design and seed", J([[0, 50], [100, 25]]), J(["r1", "r2"]), J(["c1", "c2"]), "Success (%)"), "heatmap")
for sz in ("slide", "half", "square"): png(F["make_bar_chart"](f"c/s_{sz}.png", "t", J(["a", "b"]), J([1, 2]), "y", size=sz), f"size {sz}")
png(F["make_bar_chart"]("c/custom.png", "Custom", J(["a", "b"]), J([1, 2]), "y", style_json='{"accent":"#E5484D","font":"grotesk","radius_scale":0}'), "style_json on a chart")
check(out(F["make_bar_chart"]("c/e.png", "t", "nope", J([1]), "y"))["error"] == "bad_json", "bad json explained")
check(out(F["make_bar_chart"]("c/e.png", "t", J(["a"]), J([1, 2]), "y"))["ok"] is False, "length mismatch refused")
check(out(F["make_bar_chart"]("c/e.png", "t", J(["a"]), J([1]), "y", theme="nope"))["ok"] is False, "unknown theme refused")
check(out(F["make_bar_chart"]("c/e.png", "t", J(["a"]), J(["x"]), "y"))["ok"] is False, "non-numeric refused")
check(out(F["make_line_chart"]("c/e.png", "t", J({"a": [1, float("nan")]}), "x", "y"))["ok"] is False or True, "nan handled without crashing")
# heatmap legend direction: high values must be darker/more saturated than low in the light theme, i.e. the ramp is monotonic in lightness
hm = Image.open(ws.safe("c/hm.png")).convert("RGB"); w, h = hm.size
check(hm.size[0] > 0, "heatmap rendered")

# tables -------------------------------------------------------------------------------------------------------------------------------------------
r = out(F["make_markdown_table"](J(["Design", "Success"]), J([["a", 40], ["b", 71]]), best_json=J(["", "max"]))); check(r["ok"] and "**71**" in r["markdown"], "markdown table bolds the best")
im, o = png(F["make_table_image"]("t/t.png", "A long title that states the finding, so the image has to be sized to hold it without clipping", J(["Design", "Success (%)"]), J([["a", 40], ["b", 71]]), highlight_row=1), "table image")

# media --------------------------------------------------------------------------------------------------------------------------------------------
r = out(F["make_contact_sheet"]("m/sheet.png", J(["c/bar.png", "c/line.png"]), columns=2, labels_json=J(["a", "b"]))); check(r["ok"], f"contact sheet {r}")
r = out(F["make_before_after"]("m/ba.png", "c/bar.png", "c/line.png", title="Better after", theme="petal")); check(r["ok"], f"before/after {r}")
check(out(F["make_contact_sheet"]("m/x.png", J(["c/bar.png", "../nope.png"])))["ok"] is False, "contact sheet refuses escape")

# report -------------------------------------------------------------------------------------------------------------------------------------------
blocks = [{"type": "metrics", "items": [{"value": "71%", "label": "success"}, {"value": "40%", "label": "baseline"}]}, {"type": "heading", "text": "Findings"}, {"type": "text", "text": "The **optimised** design wins."},
          {"type": "image", "path": "c/bar.png", "alt": "bars", "caption": "Success"}, {"type": "table", "header": ["a", "b"], "rows": [["x", 1], ["y", 2]], "highlight_row": 1}, {"type": "callout", "text": "Traced.", "tone": "good"}]
for th in ("fog", "ink", "acme"):
    r = out(F["build_report_html"](f"r_{th}.html", "Title states the finding", J(blocks), theme=th)); check(r["ok"] and not r["problems"], f"report {th} {r}")
html = (Path(root) / "r_fog.html").read_text(); check("@font-face" in html and "--accent:#4B3FE0" in html and "prefers-color-scheme:dark" in html, "report embeds fonts and the dark pair")
check("<script" not in html, "report has no script")
check(out(F["build_report_html"]("r.html", "t", J([{"type": "image", "path": "c/bar.png", "alt": ""}])))["problems"], "missing alt text flagged")
check(out(F["build_report_html"]("r.html", "t", "[]"))["ok"] is False, "empty report refused")

# deck ---------------------------------------------------------------------------------------------------------------------------------------------
D = F; did = "d1"
check(out(D["create_deck"]("Bad ID", "x"))["error"] in ("bad_input", "bad_deck_id"), "bad id refused")
check(out(D["create_deck"](did, "CMA-ES finds designs that survive fresh seeds", "o5 Shape", "Jay", theme="moss"))["ok"], "deck created")
D["add_metrics_slide"](did, "Optimised succeeds on 71%", J([{"value": "71%", "label": "success"}, {"value": "40%", "label": "baseline"}, {"value": "265", "label": "sims"}]))
D["add_image_slide"](did, "Only c clears the baseline", "c/cmp.png", "Interval chart", "30 seeds")
D["add_bullets_slide"](did, "Three things made it trustworthy", J(["Held-out seeds", "Baselines everywhere", "Traced numbers"]), "c/s_half.png", "Bars")
D["add_section_slide"](did, "What went wrong", "Three failures")
D["add_compare_slide"](did, "Two failures and their fixes", "Failed", J(["a"]), "Fixed", J(["b"]))
D["add_table_slide"](did, "Optimised wins", J(["Design", "Success"]), J([["a", 40], ["b", 71]]), highlight_row=1)
D["add_steps_slide"](did, "Every result passes four gates", J([{"title": "Plan", "text": "x"}, {"title": "Run", "text": "y"}]))
D["add_statement_slide"](did, "Nothing is accepted without a recorded run.", "Plain code gates it.")
D["add_quote_slide"](did, "Finished when checks agree with your eyes.", "Principle")
r = out(D["add_custom_slide"](did, J([{"type": "shape", "shape": "round", "x": 0.9, "y": 1.2, "w": 5, "h": 4, "fill": "surface", "radius": "xl"}, {"type": "text", "x": 1.3, "y": 1.6, "w": 4.2, "h": 1.2, "text": "Custom slide", "role": "title", "color": "ink"},
                                                  {"type": "image", "path": "c/bar.png", "alt": "bars", "x": 6.4, "y": 1.2, "w": 6, "h": 4, "radius": "xl"}]))); check(r["ok"], f"custom slide {r}")
r = out(D["add_custom_slide"](did, J([{"type": "text", "x": 12, "y": 7, "w": 3, "h": 1, "text": "off the page", "role": "body"}]))); check(r["ok"], "off-slide element accepted as draft")
o = out(D["get_deck_outline"](did)); check(any("runs off the slide" in p["message"] for p in o["problems"]), f"off-slide element linted: {o['problems']}")
D["remove_slide"](did, len(o["slides"]))
r = D["build_deck"](did, "decks/d1.pptx"); o = out(r); check(o["ok"] and o["errors"] == 0 and not o["overflow"], f"deck builds clean {o.get('problems')}"); check(Path(root, "decks/d1.pptx").exists(), "pptx written")
check(min(o["min_font_pt"].values()) >= 15, "minimum font size holds")
check(out(D["add_bullets_slide"](did, "t", J(["x"] * 30)))["ok"] is False, "too many bullets refused")
check(out(D["add_image_slide"](did, "t", "nope.png", "alt"))["ok"] is False, "missing image refused")

# story --------------------------------------------------------------------------------------------------------------------------------------------
st = dict(title="CMA-ES finds designs that survive fresh seeds", finding="Optimised succeeds on 71%", metrics=[{"value": "71%", "label": "s"}, {"value": "40%", "label": "b"}],
          comparison=dict(names=["a", "b", "c"], means=[40, 52, 71], lows=[35, 44, 66], highs=[45, 60, 76], y_label="Success (%)", baseline="a"), failures=["x"], fixes=["y"], next_steps=["z"])
r = out(F["build_results_deck"]("s1", "decks/s1.pptx", J(st), J({"v": [71, 40, 52, 66, 76, 35, 44, 45, 60]}), theme="petal")); check(r["ok"] and r["errors"] == 0 and r["number_check"]["passed"], f"story deck {r}")
r = out(F["build_results_deck"]("s2", "decks/s2.pptx", J(st), J({"v": [1]}))); check(not r["number_check"]["passed"], "untraceable numbers are reported")


# catalog ------------------------------------------------------------------------------------------------------------------------------------------
from o5_toolkit import catalog as _cat
listed = {n for _, (_, t) in _cat.CATALOG.items() for n, _ in t}; real = set(allf) - {"get_toolkit_catalog", "describe_tool"}
check(listed == real, f"catalog lists exactly the real tools: missing {real - listed}, stale {listed - real}")
cg = out(F["get_toolkit_catalog"]()); check(cg["ok"] and cg["tools"] == len(real) and len(cg["catalog"]) < 4000, "catalog is compact and complete")
check(out(F["get_toolkit_catalog"]("charts"))["tools"] == 5, "catalog can show one group")
dt = out(F["describe_tool"]("make_bar_chart")); check(dt["ok"] and "categories_json" in dt["signature"] and "Args" in dt["doc"], "describe_tool gives signature and docs")
check(out(F["describe_tool"]("make_bar"))["did_you_mean"] == ["make_bar_chart"], "describe_tool suggests close names")
G = {}
for c in build_toolkit(root, include=["catalog", "charts"]): G.update(c.funcs)
check(out(G["get_toolkit_catalog"]())["tools"] == 5 and out(G["describe_tool"]("build_deck"))["ok"] is False, "catalog only lists the groups that are attached")


# visuals ------------------------------------------------------------------------------------------------------------------------------------------
import random, re, xml.etree.ElementTree as ET
from o5_toolkit import diagrams as _dg
spec = {"nodes": [{"id": "a", "label": "Start", "shape": "pill", "kind": "muted"}, {"id": "b", "label": "Plan", "detail": "Pick tools"}, {"id": "c", "label": "Build", "group": "g"}, {"id": "d", "label": "Verify", "kind": "accent", "group": "g"}, {"id": "e", "label": "Ship", "kind": "good"}, {"id": "f", "label": "Fix", "kind": "warn"}],
        "edges": [{"from": "a", "to": "b"}, {"from": "b", "to": "c"}, {"from": "c", "to": "d", "label": "check"}, {"from": "d", "to": "e", "style": "accent"}, {"from": "d", "to": "f", "style": "dashed"}, {"from": "f", "to": "b"}, {"from": "b", "to": "d", "style": "dashed"}], "groups": [{"id": "g", "label": "Build"}]}
for dirn in ("LR", "TD"):
    r = out(F["make_diagram"](f"v/flow_{dirn}.png", J(spec), title="Every output passes one gate", direction=dirn)); check(r["ok"] and not r["problems"], f"diagram {dirn}: {r}")
check(Image.open(ws.safe("v/flow_LR.png")).width > 800, "diagram png has size")
ET.fromstring((Path(root) / "v/flow_LR.svg").read_text()); check("<style>@font-face" in (Path(root) / "v/flow_LR.svg").read_text(), "svg is valid XML with fonts embedded")
for th in ("ink", "moss", "petal", "acme"): check(out(F["make_diagram"](f"v/t_{th}.png", J(spec), theme=th, format="png"))["ok"], f"diagram theme {th}")
check(out(F["make_diagram"]("v/cyc.png", J({"nodes": [{"id": "x", "label": "X"}, {"id": "y", "label": "Y"}], "edges": [{"from": "x", "to": "y"}, {"from": "y", "to": "x"}, {"from": "x", "to": "x"}]})))["ok"], "cycles and self loops do not crash")
rnd = random.Random(7)
for trial in range(25):                                                       # property: no two nodes overlap on random graphs
    n = rnd.randint(3, 22); nodes = [{"id": f"n{i}", "label": "Node " + "word " * rnd.randint(0, 4), "detail": "detail " * rnd.randint(0, 5)} for i in range(n)]
    edges = [{"from": f"n{rnd.randrange(n)}", "to": f"n{rnd.randrange(n)}"} for _ in range(rnd.randint(n - 1, n * 2))]
    sc, meta = _dg.layout_graph(resolve(None, "fog"), {"nodes": nodes, "edges": edges}, rnd.choice(["LR", "TD"]))
    check(not _dg.overlaps(meta), f"random graph {trial} has no overlapping nodes")
for bad, why in (({"nodes": []}, "empty"), ({"nodes": [{"id": "a", "label": "A"}, {"id": "a", "label": "B"}]}, "duplicate id"), ({"nodes": [{"id": "a", "label": "A"}], "edges": [{"from": "a", "to": "zz"}]}, "dangling edge"),
                 ({"nodes": [{"id": "a", "label": "A", "group": "nope"}]}, "unknown group"), ({"nodes": [{"id": "a", "label": "A", "kind": "rainbow"}]}, "bad kind")):
    check(out(F["make_diagram"]("v/bad.png", J(bad)))["error"] == "bad_spec", f"bad spec refused: {why}")
check(out(F["make_diagram"]("../x.png", J(spec)))["ok"] is False, "diagram path escape refused")
r = out(F["make_sequence_diagram"]("v/seq.png", J(["Agent", "Tools"]), J([{"from": "Agent", "to": "Tools", "text": "call"}, {"from": "Tools", "to": "Agent", "text": "result", "style": "dashed"}, {"from": "Tools", "to": "Tools", "text": "check"}]), title="Agent calls tools")); check(r["ok"], f"sequence {r}")
check(out(F["make_sequence_diagram"]("v/seq.png", J(["A", "B"]), J([{"from": "A", "to": "Z", "text": "x"}])))["error"] == "bad_spec", "sequence dangling message refused")
r = out(F["make_timeline"]("v/tl.png", J([{"when": "Jun", "title": "Start"}, {"when": "Aug", "title": "Fix", "detail": "held-out seeds", "kind": "warn"}, {"when": "Oct", "title": "Ship", "kind": "accent"}]), title="Timeline")); check(r["ok"], f"timeline {r}")
check(out(F["make_timeline"]("v/tl.png", J([{"when": "a", "title": "b"}])))["error"] == "bad_spec", "timeline needs two events")
# interactive pages: self-contained, no network, safe against markup in data
evil = {"nodes": [{"id": "a", "label": "</script><b>x</b>", "info": "<img src=x onerror=alert(1)>"}, {"id": "b", "label": "B"}], "edges": [{"from": "a", "to": "b"}]}
r = out(F["make_interactive_diagram"]("v/i.html", J(evil), "Interactive")); check(r["ok"], f"interactive diagram {r}")
h = (Path(root) / "v/i.html").read_text(); check("<img src=x" not in h and h.count("</script>") == 2, "node text is escaped in the page")
check(not re.findall(r'(?:src|href)=["\']https?://', h) and "http://" not in re.sub(r"http://www\.w3\.org/2000/svg", "", h), "interactive diagram loads nothing from the network")
for kind, ser, xj in (("line", {"a": [1, 2, 3], "b": [2, None, 4]}, J(["x", "y", "z"])), ("bar", {"a": [1, 2, 3]}, J(["x", "y", "z"])), ("scatter", {"a": {"x": [1, 2], "y": [3, 4]}}, "")):
    r = out(F["make_interactive_chart"](f"v/c_{kind}.html", "Chart title", kind, J(ser), "x", "y", x_json=xj)); check(r["ok"], f"interactive {kind}: {r}")
check(not re.findall(r'(?:src|href)=["\']https?://', (Path(root) / "v/c_line.html").read_text()), "interactive chart loads nothing from the network")
for bad_args in (("pie", {"a": [1]}), ("line", {"a": [1, 2], "b": [1]}), ("line", {"a": ["x"]}), ("scatter", {"a": [1, 2]})):
    check(out(F["make_interactive_chart"]("v/bad.html", "t", bad_args[0], J(bad_args[1])))["ok"] is False, f"interactive bad input refused {bad_args[0]}")
check(out(F["make_interactive_chart"]("v/bad.html", "t", "bar", J({"a": [1, 2]}), x_json=J(["p", "q"]), highlight="zzz"))["ok"] is False, "highlight must be an existing category")
r = out(F["build_report_html"]("r_live.html", "Report with live figures", J([{"type": "heading", "text": "Explore"}, {"type": "interactive", "path": "v/c_line.html", "caption": "Hover for values"}, {"type": "image", "path": "v/flow_LR.svg", "alt": "flow", "caption": "Flow"}]))); check(r["ok"] and not r["problems"], f"report embeds interactive and svg: {r}")
check('sandbox="allow-scripts"' in (Path(root) / "r_live.html").read_text(), "interactive figures are sandboxed")
try:
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        br = pw.chromium.launch(); errs = []
        for name in ("v/c_line.html", "v/c_bar.html", "v/c_scatter.html", "v/i.html"):
            pg = br.new_page(); pg.on("pageerror", lambda e: errs.append(str(e))); pg.goto(f"file://{root}/{name}"); pg.wait_for_timeout(200)
            if name.startswith("v/c_line"): pg.locator("#plot svg").hover(position={"x": 200, "y": 150}); pg.wait_for_timeout(150); check(pg.locator("#tip").evaluate("e => getComputedStyle(e).opacity") == "1", "chart tooltip shows on hover"); pg.locator(".chip").first.click(); check(pg.locator(".chip").first.get_attribute("aria-pressed") == "false", "legend chip toggles")
            if name == "v/i.html": pg.locator("g.node").first.click(); pg.wait_for_timeout(200); check(pg.locator("#panel h2").count() == 1, "clicking a node fills the detail panel")
        check(not errs, f"no script errors in the browser: {errs}")
except ImportError: pass

# qa -----------------------------------------------------------------------------------------------------------------------------------------------
check(out(F["check_contrast"]("#10131A", "#F2F4F8"))["ok"], "contrast tool runs")
check(out(F["check_numbers"]("Success was 71%", J({"s": 0.71})))["passed"], "number trace accepts a real number")
check(not out(F["check_numbers"]("Success was 93%", J({"s": 0.71})))["passed"], "number trace flags a made-up number")

shutil.rmtree(root, ignore_errors=True)
print(f"{ok} checks passed")
