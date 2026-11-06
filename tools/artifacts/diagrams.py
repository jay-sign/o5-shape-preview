"""Diagram tools. A layered auto-layout (ranks, crossing reduction, curved routing through long-edge waypoints) draws flows, architectures, pipelines and trees from a plain
node and edge list; the agent never places a coordinate. Also sequence diagrams and timelines. Output is SVG (embeds in reports and pages) and PNG (for decks)."""
from __future__ import annotations
from pathlib import Path
import json, math, re
from . import colorlab as cl, design as dz, fonts
from .scene import Scene
from ._core import ToolCollection, ToolResponse, Workspace, err, parse_json

KINDS = ("default", "accent", "muted", "good", "warn", "bad")
LABEL_PX, DETAIL_PX, EDGE_PX = 19, 15, 14
MAX_W = 250


def _wrap(s, font, width):
    words, lines, cur = str(s).split(), [], ""
    for w in words:
        t = (cur + " " + w).strip()
        if font.getlength(t) <= width or not cur: cur = t
        else: lines.append(cur); cur = w
    if cur: lines.append(cur)
    return lines or [""]


def _style(d, kind):
    t = lambda k: d.c(k)
    if kind == "accent": return dict(fill=t("accent"), ink=t("on_accent"), sub=t("on_accent"), dot=None, sub_op=0.82)
    if kind == "muted": return dict(fill=t("surface2"), ink=t("ink2"), sub=t("muted"), dot=None, sub_op=1)
    if kind in ("good", "warn", "bad"):
        _, _, hue = cl.oklch(t(kind)); return dict(fill=cl.from_oklch(0.93 if d.mode == "light" else 0.30, 0.045 if d.mode == "light" else 0.05, hue), ink=t("ink"), sub=t("ink2"), dot=t(kind), sub_op=1)
    return dict(fill=t("surface"), ink=t("ink"), sub=t("muted"), dot=None, sub_op=1)


def validate_graph(spec):
    if not isinstance(spec, dict) or not isinstance(spec.get("nodes"), list) or not spec["nodes"]: return "spec needs a non-empty 'nodes' list"
    nodes, edges = spec["nodes"], spec.get("edges", [])
    if len(nodes) > 60 or len(edges) > 120: return "at most 60 nodes and 120 edges; split the diagram or group detail into one node"
    ids = set()
    for n in nodes:
        if not isinstance(n, dict) or not str(n.get("id", "")).strip() or not str(n.get("label", "")).strip(): return "each node needs 'id' and 'label'"
        if n["id"] in ids: return f"duplicate node id '{n['id']}'"
        ids.add(n["id"])
        if n.get("kind", "default") not in KINDS: return f"node kind is one of {list(KINDS)}"
    for e in edges:
        if not isinstance(e, dict) or e.get("from") not in ids or e.get("to") not in ids: return f"edge {e} must reference existing node ids"
    gids = {g.get("id") for g in spec.get("groups", []) if isinstance(g, dict)}
    for n in nodes:
        if n.get("group") and n["group"] not in gids: return f"node '{n['id']}' uses unknown group '{n['group']}'; define it in 'groups'"
    return None


def layout_graph(d, spec, direction="LR", title="", background="canvas", min_gap=0):
    """Returns (scene, meta). meta has nodes {id: box}, edges, problems."""
    f_lab, f_det, f_edge = fonts.pil(d.font("text"), 600, LABEL_PX), fonts.pil(d.font("text"), 400, DETAIL_PX), fonts.pil(d.font("text"), 500, EDGE_PX)
    LR = direction == "LR"; nodes = {n["id"]: dict(n) for n in spec["nodes"]}; order = [n["id"] for n in spec["nodes"]]
    for n in nodes.values():
        n["_lab"] = _wrap(n["label"], f_lab, MAX_W); n["_det"] = _wrap(n["detail"], f_det, MAX_W) if n.get("detail") else []
        tw = max([f_lab.getlength(s) for s in n["_lab"]] + [f_det.getlength(s) for s in n["_det"]] + [0]); n["w"] = max(132, tw + 52); n["h"] = max(58, 36 + len(n["_lab"]) * 25 + len(n["_det"]) * 20 + (4 if n["_det"] else 0))
        n["shape"] = n.get("shape", "round")
    # cycle-safe layering ----------------------------------------------------------------------------------------------------------------------------
    E = [(e["from"], e["to"], e) for e in spec.get("edges", [])]; adj = {i: [] for i in nodes}
    for a, b, _ in E: adj[a].append(b)
    state, back = {}, set()
    def dfs(u):
        state[u] = 1
        for v in adj[u]:
            if state.get(v) == 1: back.add((u, v))
            elif v not in state: dfs(v)
        state[u] = 2
    for u in order:
        if u not in state: dfs(u)
    le = [((b, a) if (a, b) in back else (a, b), a != b and (a, b) in back, e) for a, b, e in E if a != b]
    rank = {i: 0 for i in nodes}
    for _ in range(len(nodes) + 1):
        ch = False
        for (a, b), _, _ in le:
            if rank[b] < rank[a] + 1: rank[b] = rank[a] + 1; ch = True
        if not ch: break
    for i, n in nodes.items():
        if isinstance(n.get("layer"), int) and n["layer"] >= 0: rank[i] = n["layer"]
    # dummies for long edges -------------------------------------------------------------------------------------------------------------------------
    chains = []; dum = {}; rk = dict(rank)
    for k, ((a, b), rev, e) in enumerate(le):
        ra, rb = rk[a], rk[b]
        if rb <= ra: chains.append((e, rev, [a, b])); continue
        ch = [a]
        for r in range(ra + 1, rb): did = f"~{k}_{r}"; dum[did] = r; rk[did] = r; ch.append(did)
        ch.append(b); chains.append((e, rev, ch))
    maxr = max(rk.values()) if rk else 0; layers = [[] for _ in range(maxr + 1)]
    for i in order: layers[rk[i]].append(i)
    for i in dum: layers[rk[i]].append(i)
    up, down = {i: [] for i in rk}, {i: [] for i in rk}
    for e, rev, ch in chains:
        for a, b in zip(ch, ch[1:]):
            if rk[b] == rk[a] + 1: down[a].append(b); up[b].append(a)
    gorder = {g.get("id"): i for i, g in enumerate(spec.get("groups", []))}; gof = lambda i: gorder.get(nodes[i].get("group"), -1) if i in nodes else -1
    pos = {i: j for L in layers for j, i in enumerate(L)}
    def sweep(seq, nbr):
        for r in seq:
            L = layers[r]; bc = {i: (sum(pos[x] for x in nbr[i]) / len(nbr[i]) if nbr[i] else pos[i]) for i in L}
            if gorder: gm = {}; [gm.setdefault(gof(i), []).append(bc[i]) for i in L]; L.sort(key=lambda i: (sum(gm[gof(i)]) / len(gm[gof(i)]) if gof(i) >= 0 else bc[i], gof(i), bc[i]))
            else: L.sort(key=lambda i: bc[i])
            for j, i in enumerate(L): pos[i] = j
    for _ in range(8): sweep(range(1, maxr + 1), up); sweep(range(maxr - 1, -1, -1), down)
    # coordinates -----------------------------------------------------------------------------------------------------------------------------------
    msz = lambda i: (nodes[i]["w"] if LR else nodes[i]["h"]) if i in nodes else 0
    csz = lambda i: (nodes[i]["h"] if LR else nodes[i]["w"]) if i in nodes else 10
    gap_c = lambda a, b: (10 if (a in dum and b in dum) else 40 if (a in dum or b in dum) else 44) + min_gap
    rgap = 130 + min_gap; m0, cx = [], {}; cur = 0
    for L in layers: wmax = max([msz(i) for i in L] + [0]); m0.append((cur, wmax)); cur += wmax + rgap
    for L in layers:
        c = 0
        for j, i in enumerate(L): cx[i] = c + csz(i) / 2; c += csz(i) + (gap_c(i, L[j + 1]) if j + 1 < len(L) else 0)
        mid = (cx[L[-1]] + csz(L[-1]) / 2) / 2 if L else 0
        for i in L: cx[i] -= mid
    def relax(seq, nbr):
        for r in seq:
            L = layers[r]; want = {i: (sum(cx[x] for x in nbr[i]) / len(nbr[i]) if nbr[i] else cx[i]) for i in L}
            for _ in range(2):
                cur_ = {i: 0.5 * cx[i] + 0.5 * want[i] for i in L}; pr = None
                for i in L:
                    if pr is not None: cur_[i] = max(cur_[i], cur_[pr] + csz(pr) / 2 + csz(i) / 2 + gap_c(pr, i))
                    pr = i
                nx = None
                for i in reversed(L):
                    if nx is not None: cur_[i] = min(cur_[i], cur_[nx] - csz(nx) / 2 - csz(i) / 2 - gap_c(i, nx))
                    nx = i
                for i in L: cx[i] = cur_[i]
    for _ in range(6): relax(range(1, maxr + 1), up); relax(range(maxr - 1, -1, -1), down)
    for r, L in enumerate(layers):                                               # final overlap repair, left to right
        for j in range(1, len(L)):
            need = cx[L[j - 1]] + csz(L[j - 1]) / 2 + csz(L[j]) / 2 + gap_c(L[j - 1], L[j])
            if cx[L[j]] < need: cx[L[j]] = need
    allc = [cx[i] - csz(i) / 2 for i in cx] + [cx[i] + csz(i) / 2 for i in cx]; c_lo, c_hi = min(allc), max(allc)
    box = {}
    for i in nodes:
        r = rk[i]; ms, mw = m0[r]; m_c = ms + mw / 2
        x, y = (m_c, cx[i]) if LR else (cx[i], m_c); box[i] = (x - nodes[i]["w"] / 2, y - nodes[i]["h"] / 2, nodes[i]["w"], nodes[i]["h"])
    # groups ----------------------------------------------------------------------------------------------------------------------------------------
    gb, problems, PAD = {}, [], 30
    for g in spec.get("groups", []):
        mem = [i for i in nodes if nodes[i].get("group") == g["id"]]
        if not mem: continue
        x0 = min(box[i][0] for i in mem) - PAD; y0 = min(box[i][1] for i in mem) - PAD - 30; x1 = max(box[i][0] + box[i][2] for i in mem) + PAD; y1 = max(box[i][1] + box[i][3] for i in mem) + PAD
        gb[g["id"]] = (x0, y0, x1 - x0, y1 - y0)
        for i in nodes:
            if i not in mem:
                bx = box[i]
                if not (bx[0] + bx[2] < x0 or bx[0] > x1 or bx[1] + bx[3] < y0 or bx[1] > y1): problems.append(f"node '{i}' sits inside group '{g['id']}' without belonging to it; give it that group or set 'layer' values to separate them")
    # edge paths ------------------------------------------------------------------------------------------------------------------------------------
    def anchor(i, side):                                                          # side 'out' or 'in' on the main axis
        x, y, w, h = box[i]
        return ((x + w, y + h / 2) if side == "out" else (x, y + h / 2)) if LR else ((x + w / 2, y + h) if side == "out" else (x + w / 2, y))
    def wp(i):
        r = rk[i]; ms, mw = m0[r]; m_c = ms + mw / 2; return (m_c, cx[i]) if LR else (cx[i], m_c)
    edges_out = []
    for e, rev, ch in chains:
        a, b = ch[0], ch[-1]
        if rk[b] <= rk[a]:                                                         # same layer: arc around the cross axis
            pa, pb = box[a], box[b]; ca = (pa[0] + pa[2] / 2, pa[1] + pa[3] / 2); cb = (pb[0] + pb[2] / 2, pb[1] + pb[3] / 2); bulge = 60
            p0 = (ca[0], pa[1]) if LR else (pa[0] + pa[2], ca[1]); p1 = (cb[0], pb[1]) if LR else (pb[0] + pb[2], cb[1])
            c1 = (p0[0], p0[1] - bulge) if LR else (p0[0] + bulge, p0[1]); c2 = (p1[0], p1[1] - bulge) if LR else (p1[0] + bulge, p1[1]); pts = [p0, (c1, c2, p1)]
            if rev: pts = [p1, (c2, c1, p0)]
            edges_out.append((e, pts, (p1 if not rev else p0), (c2 if not rev else c1))); continue
        P = [anchor(a, "out")] + [wp(i) for i in ch[1:-1]] + [anchor(b, "in")]; segs = []
        for p, q in zip(P, P[1:]):
            t = (abs(q[0] - p[0]) if LR else abs(q[1] - p[1])) * 0.5
            c1 = (p[0] + t, p[1]) if LR else (p[0], p[1] + t); c2 = (q[0] - t, q[1]) if LR else (q[0], q[1] - t); segs.append((c1, c2, q))
        if rev:                                                                    # the real edge points backwards: draw from b's out side to a's in side
            P2 = list(reversed(P)); P2[0] = anchor(b, "in") if False else P2[0]; segs = []
            for p, q in zip(P2, P2[1:]):
                t = (abs(q[0] - p[0]) if LR else abs(q[1] - p[1])) * 0.5
                c1 = (p[0] - t, p[1]) if LR else (p[0], p[1] - t); c2 = (q[0] + t, q[1]) if LR else (q[0], q[1] + t); segs.append((c1, c2, q))
            edges_out.append((e, [P2[0], segs], P2[-1], segs[-1][1])); continue
        edges_out.append((e, [P[0], segs], P[-1], segs[-1][1]))
    # canvas ----------------------------------------------------------------------------------------------------------------------------------------
    xs = [b[0] for b in box.values()] + [b[0] + b[2] for b in box.values()] + [g[0] for g in gb.values()] + [g[0] + g[2] for g in gb.values()]
    ys = [b[1] for b in box.values()] + [b[1] + b[3] for b in box.values()] + [g[1] for g in gb.values()] + [g[1] + g[3] for g in gb.values()]
    for e, pts, *_ in edges_out:
        ys += [pts[0][1]] + [s[2][1] for s in pts[1]] + [c[1] for s in pts[1] for c in s[:2]]; xs += [pts[0][0]] + [s[2][0] for s in pts[1]] + [c[0] for s in pts[1] for c in s[:2]]
    M = 56; head = 84 if title else 0; ox, oy = M - min(xs), M + head - min(ys); W, H = max(xs) - min(xs) + 2 * M, max(ys) - min(ys) + 2 * M + head
    if title: W = max(W, fonts.pil(d.font("display"), d.pairing["display_weight"], 34).getlength(title) + 2 * M)
    sc = Scene(W, H, d, background); S = lambda p: (p[0] + ox, p[1] + oy)
    if title: sc.text(M, M + 30, title, 34, d.pairing["display_weight"], d.c("ink"), role="display", track=d.pairing["tracking"])
    for g in spec.get("groups", []):
        if g["id"] not in gb: continue
        x, y, w, h = gb[g["id"]]; sc.group("group", "group", dict(id=g["id"])); sc.rect(x + ox, y + oy, w, h, d.r("lg", 0.8) + 8, d.c("surface2"), 0.55 if d.mode == "light" else 0.5, "gbox"); sc.end()
    edge_col, acc = d.c("muted"), d.c("accent")
    for e, pts, endp, ctrl in edges_out:
        accent = e.get("style") == "accent"; col = acc if accent else edge_col; dash = "7,7" if e.get("style") == "dashed" else None; sw = 2.4 if accent else 1.9
        p0 = S(pts[0]); segs = [(S(a), S(b), S(c)) for a, b, c in pts[1]]; end_, ct = S(endp), S(ctrl)
        sc.group("edge", "edge", dict(**{"from": e["from"], "to": e["to"]})); sc.path([p0, segs], col, sw, dash, "epath")
        ang = math.atan2(end_[1] - ct[1], end_[0] - ct[0]); L_, Wd = 11, 6
        tip = end_; base = (tip[0] - L_ * math.cos(ang), tip[1] - L_ * math.sin(ang)); nx, ny = -math.sin(ang) * Wd, math.cos(ang) * Wd
        sc.poly([tip, (base[0] + nx, base[1] + ny), (base[0] - nx, base[1] - ny)], col, "ehead")
        if e.get("label"):
            lab = str(e["label"]); mid = segs[len(segs) // 2][2] if len(segs) % 2 == 0 and len(segs) > 1 else None
            if mid is None:                                                       # midpoint of the middle bezier
                s_i = len(segs) // 2; a = p0 if s_i == 0 else segs[s_i - 1][2]; c1, c2, c3 = segs[s_i]; mid = ((a[0] + 3 * c1[0] + 3 * c2[0] + c3[0]) / 8, (a[1] + 3 * c1[1] + 3 * c2[1] + c3[1]) / 8)
            tw = f_edge.getlength(lab); sc.rect(mid[0] - tw / 2 - 10, mid[1] - 13, tw + 20, 26, 13, d.c("canvas" if background == "canvas" else background)); sc.text(mid[0], mid[1] + 5, lab, EDGE_PX, 500, d.c("ink2"), "middle", cls="elabel")
        sc.end()
    for g in spec.get("groups", []):
        if g["id"] in gb:
            x, y, w, h = gb[g["id"]]; lab = str(g.get("label", g["id"])); lw = fonts.pil(d.font("text"), 600, 15).getlength(lab)
            sc.rect(x + ox + 14, y + oy + 12, lw + 22, 30, 15, d.c("canvas" if background == "canvas" else background)); sc.text(x + ox + 25, y + oy + 32, lab, 15, 600, d.c("ink2"), cls="glabel")
    for i in order:
        n = nodes[i]; x, y, w, h = box[i]; x += ox; y += oy; st = _style(d, n.get("kind", "default")); r = h / 2 if n["shape"] == "pill" else d.r("md", 0.9)
        sc.group("node", "node", dict(id=i)); sc.rect(x, y, w, h, r, st["fill"], 1.0, "nbox")
        ty = y + (h - (len(n["_lab"]) * 25 + (len(n["_det"]) * 20 + 4 if n["_det"] else 0))) / 2 + 19
        tx = x + w / 2 if not n["_det"] else x + 26; anc = "middle" if not n["_det"] else "start"
        if st["dot"]: sc.rect(x + 16, y + h / 2 - 5, 10, 10, 5, st["dot"]); tx += 14 if n["_det"] else 8
        for s in n["_lab"]: sc.text(tx, ty, s, LABEL_PX, 600, st["ink"], anc); ty += 25
        if n["_det"]:
            ty += 4 - 2
            for s in n["_det"]: sc.text(tx, ty - 3, s, DETAIL_PX, 400, st["sub"], anc); ty += 20
        sc.end()
    return sc, dict(nodes={i: dict(x=box[i][0] + ox, y=box[i][1] + oy, w=box[i][2], h=box[i][3]) for i in nodes}, groups=gb, problems=problems, size=(W, H))


def overlaps(meta):
    ids = list(meta["nodes"]); bad = []
    for a in range(len(ids)):
        for b in range(a + 1, len(ids)):
            p, q = meta["nodes"][ids[a]], meta["nodes"][ids[b]]
            if p["x"] < q["x"] + q["w"] and q["x"] < p["x"] + p["w"] and p["y"] < q["y"] + q["h"] and q["y"] < p["y"] + p["h"]: bad.append((ids[a], ids[b]))
    return bad


def _save(ws, d, sc, path, fmt, rounded_px=0):
    outs = []
    if fmt in ("png", "both"): p = ws.out(path if path.endswith(".png") else re.sub(r"\.svg$", ".png", path), ".png"); sc.png(p, 2, rounded_px); outs.append(p)
    if fmt in ("svg", "both"): p = ws.out(path if path.endswith(".svg") else re.sub(r"\.png$", ".svg", path), ".svg"); p.write_text(sc.svg(True), encoding="utf-8"); outs.append(p)
    return outs


def build(root) -> ToolCollection:
    ws = root if isinstance(root, Workspace) else Workspace(root); tc = ToolCollection()

    @tc
    def make_diagram(path: str, spec_json: str, title: str = "", direction: str = "LR", format: str = "both", theme: str = "fog", style_json: str = "", background: str = "canvas", card: bool = False) -> ToolResponse:
        """Draw a flow, pipeline, architecture, hierarchy or dependency diagram from a node and edge list. Layout, routing and spacing are automatic: rounded nodes, curved edges,
        arrowheads, edge labels and optional group containers. Saves SVG (for pages and reports) and/or PNG (for decks).

        Args:
            path: Output path inside the workspace ending in .png or .svg; the other format gets the same name when format is both.
            spec_json: JSON object {"nodes": [{"id","label","detail"(optional second line),"kind": default|accent|muted|good|warn|bad,"group","shape": round|pill,"layer": int to force a column}],
                "edges": [{"from","to","label","style": solid|dashed|accent}], "groups": [{"id","label"}]}. At most 60 nodes and 120 edges. Mark the one thing that matters with kind accent.
            title: Optional headline as a sentence that states the point of the diagram.
            direction: LR (left to right, default) or TD (top to bottom).
            format: png, svg or both.
            theme: Built-in theme (fog, ink, moss, petal) or a saved custom theme.
            style_json: Optional one-off token overrides, e.g. {"accent": "#E5484D", "radius_scale": 1.4}.
            background: canvas or surface (use surface when the diagram sits on a card in a deck).
            card: Round the corners of the PNG so it sits as a card on a slide.
        """
        p_str = str(path).lower()
        if not (p_str.endswith(".png") or p_str.endswith(".svg")):
            return err("bad_option", f"path must end with .png or .svg (received '{Path(path).suffix or path}'); diagrams do not support 3D formats like .glb")
        spec, e = parse_json(spec_json, "spec_json")
        if e: return e
        bad = validate_graph(spec)
        if bad: return err("bad_spec", bad)
        if direction not in ("LR", "TD") or format not in ("png", "svg", "both") or background not in ("canvas", "surface"): return err("bad_option", "direction LR or TD, format png/svg/both, background canvas/surface")
        try: d = dz.resolve(ws, theme, style_json); ws.safe(path)
        except ValueError as ex: return err("bad_input", str(ex))
        sc, meta = layout_graph(d, spec, direction, title, background); probs = list(meta["problems"]) + [f"nodes '{a}' and '{b}' overlap" for a, b in overlaps(meta)]
        if meta["size"][0] > 3200 or meta["size"][1] > 2400: probs.append("very large diagram; consider grouping steps or use direction TD so it fits a slide")
        if meta["size"][0] / meta["size"][1] > 3.2: probs.append("very wide: on a slide the text will be small; use direction TD, fewer nodes, or the 'layer' field to fold it into more rows")
        try: files = _save(ws, d, sc, path, format, int(d.r("lg") / 2) if card else 0)
        except ValueError as ex: return err("bad_path", str(ex))
        return ToolResponse(output=dict(ok=True, files=[ws.rel(p) for p in files], size=[round(meta["size"][0]), round(meta["size"][1])], nodes=len(spec["nodes"]), problems=probs), files=[str(p) for p in files if p.suffix == ".png"] or [str(files[0])])

    @tc
    def make_sequence_diagram(path: str, participants_json: str, messages_json: str, title: str = "", format: str = "both", theme: str = "fog", style_json: str = "", background: str = "canvas", card: bool = False) -> ToolResponse:
        """Draw a sequence diagram: who talks to whom, in order, such as an agent calling tools or a request moving through services.

        Args:
            path: Output .png or .svg path inside the workspace.
            participants_json: JSON list of names or {"id","label","kind"} objects, left to right (2 to 8).
            messages_json: JSON list in time order: {"from","to","text","style": solid|dashed (dashed = a return) |accent,"note": optional small text under the message}. from may equal to for a self-call. 1 to 30 messages.
            title: Optional headline sentence.
            format: png, svg or both.
            theme: Built-in or saved theme.
            style_json: Optional one-off token overrides.
            background: canvas or surface.
            card: Round the corners of the PNG so it sits as a card on a slide.
        """
        P, e = parse_json(participants_json, "participants_json")
        if e: return e
        Mg, e = parse_json(messages_json, "messages_json")
        if e: return e
        if not isinstance(P, list) or not 2 <= len(P) <= 8 or not isinstance(Mg, list) or not 1 <= len(Mg) <= 30: return err("bad_spec", "2 to 8 participants and 1 to 30 messages")
        P = [dict(id=p, label=p) if isinstance(p, str) else dict(p) for p in P]; ids = [p.get("id") for p in P]
        if len(set(ids)) != len(ids) or any(not i for i in ids): return err("bad_spec", "participants need unique ids")
        for m in Mg:
            if not isinstance(m, dict) or m.get("from") not in ids or m.get("to") not in ids: return err("bad_spec", f"message {m} must reference participant ids")
        if format not in ("png", "svg", "both"): return err("bad_option", "format png/svg/both")
        try: d = dz.resolve(ws, theme, style_json); ws.safe(path)
        except ValueError as ex: return err("bad_input", str(ex))
        f_lab = fonts.pil(d.font("text"), 600, LABEL_PX); f_m = fonts.pil(d.font("text"), 500, 16)
        colw = max(190, max(f_lab.getlength(str(p.get("label", p["id"]))) for p in P) + 70); M = 56; head = 84 if title else 0; top = M + head; boxh = 54
        W = M * 2 + colw * len(P); gapy = 62; H = top + boxh + 36 + gapy * len(Mg) + 40 + M; sc = Scene(W, H, d, background); cxs = {p["id"]: M + colw * (i + 0.5) for i, p in enumerate(P)}
        if title: sc.text(M, M + 30, title, 34, d.pairing["display_weight"], d.c("ink"), role="display", track=d.pairing["tracking"])
        for p in P:
            x = cxs[p["id"]]; st = _style(d, p.get("kind", "default")); w = f_lab.getlength(str(p.get("label", p["id"]))) + 48
            sc.path([(x, top + boxh), [((x, top + boxh + 10), (x, H - M - 10), (x, H - M))]], d.c("line"), 2, "3,9")
            sc.rect(x - w / 2, top, w, boxh, d.r("md", 0.9), st["fill"]); sc.text(x, top + boxh / 2 + 6, str(p.get("label", p["id"])), LABEL_PX, 600, st["ink"], "middle")
        y = top + boxh + 36 + 30
        for m in Mg:
            a, b = cxs[m["from"]], cxs[m["to"]]; st = m.get("style", "solid"); col = d.c("accent") if st == "accent" else d.c("ink2"); dash = "6,7" if st == "dashed" else None
            if a == b:
                sc.path([(a, y - 10), [((a + 56, y - 10), (a + 56, y + 14), (a + 6, y + 14))]], col, 2, dash); ang = math.atan2(0, -1); tip = (a + 3, y + 14)
                sc.poly([tip, (tip[0] + 11, tip[1] - 6), (tip[0] + 11, tip[1] + 6)], col); sc.text(a + 68, y + 4, str(m.get("text", "")), 16, 500, d.c("ink"), "start")
            else:
                s = 1 if b > a else -1; x0, x1 = a + s * 8, b - s * 4; sc.path([(x0, y), [((x0 + (x1 - x0) / 3, y), (x0 + 2 * (x1 - x0) / 3, y), (x1, y))]], col, 2, dash)
                sc.poly([(x1 + s * 3, y), (x1 - s * 8, y - 6), (x1 - s * 8, y + 6)], col); tw = f_m.getlength(str(m.get("text", "")))
                sc.rect((a + b) / 2 - tw / 2 - 8, y - 33, tw + 16, 24, 12, d.c("canvas" if background == "canvas" else background)); sc.text((a + b) / 2, y - 15, str(m.get("text", "")), 16, 500, d.c("ink"), "middle")
            if m.get("note"): sc.text((a + b) / 2 if a != b else a + 68, y + 24, str(m["note"]), 13, 400, d.c("muted"), "middle" if a != b else "start")
            y += gapy
        try: files = _save(ws, d, sc, path, format, int(d.r("lg") / 2) if card else 0)
        except ValueError as ex: return err("bad_path", str(ex))
        return ToolResponse(output=dict(ok=True, files=[ws.rel(p) for p in files], size=[round(W), round(H)], problems=[]), files=[str(p) for p in files if p.suffix == ".png"] or [str(files[0])])

    @tc
    def make_timeline(path: str, events_json: str, title: str = "", format: str = "both", theme: str = "fog", style_json: str = "", background: str = "canvas", card: bool = False) -> ToolResponse:
        """Draw a horizontal timeline or roadmap: dated milestones on a rounded track, text alternating above and below so nothing collides.

        Args:
            path: Output .png or .svg path inside the workspace.
            events_json: JSON list in time order: {"when": "Mar 2026","title","detail": optional,"kind": default|accent|good|warn|bad}. 2 to 10 events. Use accent for the one that matters.
            title: Optional headline sentence.
            format: png, svg or both.
            theme: Built-in or saved theme.
            style_json: Optional one-off token overrides.
            background: canvas or surface.
            card: Round the corners of the PNG so it sits as a card on a slide.
        """
        Ev, e = parse_json(events_json, "events_json")
        if e: return e
        if not isinstance(Ev, list) or not 2 <= len(Ev) <= 10 or any(not isinstance(x, dict) or not x.get("title") or not x.get("when") for x in Ev): return err("bad_spec", "2 to 10 events, each with when and title")
        if format not in ("png", "svg", "both"): return err("bad_option", "format png/svg/both")
        try: d = dz.resolve(ws, theme, style_json); ws.safe(path)
        except ValueError as ex: return err("bad_input", str(ex))
        f1, f2, f3 = fonts.pil(d.font("text"), 600, 19), fonts.pil(d.font("text"), 400, 15), fonts.pil(d.font("text"), 600, 14)
        step = 250; M = 56; n = len(Ev); W = M * 2 + step * n; head = 84 if title else 0; cy = M + head + 190; H = cy + 190 + M
        sc = Scene(W, H, d, background)
        if title: sc.text(M, M + 30, title, 34, d.pairing["display_weight"], d.c("ink"), role="display", track=d.pairing["tracking"])
        sc.rect(M, cy - 5, W - 2 * M, 10, 5, d.c("surface2" if background == "canvas" else "line"))
        x_end = M + step * n - step / 2; fill_to = M + step / 2 + (x_end - M - step / 2)
        for i, ev in enumerate(Ev):
            x = M + step * (i + 0.5); st = _style(d, ev.get("kind", "default")); above = i % 2 == 0; col = d.c("accent") if ev.get("kind") == "accent" else d.c(ev["kind"]) if ev.get("kind") in ("good", "warn", "bad") else d.c("ink")
            sc.rect(x - 11, cy - 11, 22, 22, 11, col); sc.rect(x - 4, cy - 4, 8, 8, 4, d.c("canvas" if background == "canvas" else background))
            lines = _wrap(ev["title"], f1, step - 36); det = _wrap(ev["detail"], f2, step - 36) if ev.get("detail") else []; hh = 30 + len(lines) * 25 + (len(det) * 20 + 4 if det else 0) + 22
            y0 = cy - 44 - hh if above else cy + 44; sc.path([(x, cy + (-11 if above else 11)), [((x, cy + (-24 if above else 24)), (x, y0 + (hh + 6 if above else -6)), (x, y0 + (hh if above else 0)))]], d.c("muted"), 2)
            sc.rect(x - (step - 16) / 2, y0, step - 16, hh, d.r("md", 0.9), st["fill"]); ty = y0 + 28; sc.text(x - (step - 16) / 2 + 20, ty, str(ev["when"]), 14, 600, d.c("accent") if st["fill"] != d.c("accent") else st["ink"], "start"); ty += 8
            for s in lines: ty += 25; sc.text(x - (step - 16) / 2 + 20, ty, s, 19, 600, st["ink"], "start")
            for s in det: ty += 20; sc.text(x - (step - 16) / 2 + 20, ty + (4 if s == det[0] else 0), s, 15, 400, st["sub"], "start")
        try: files = _save(ws, d, sc, path, format, int(d.r("lg") / 2) if card else 0)
        except ValueError as ex: return err("bad_path", str(ex))
        return ToolResponse(output=dict(ok=True, files=[ws.rel(p) for p in files], size=[round(W), round(H)], problems=[]), files=[str(p) for p in files if p.suffix == ".png"] or [str(files[0])])

    return tc
