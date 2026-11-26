"""Which inputs matter most, and how risky is the answer: Sobol sensitivity, a tornado chart and an uncertainty band for a formula or a data table."""

from __future__ import annotations

import ast
import csv
import io
import json
import math
from pathlib import Path
from typing import Any, Callable

import numpy as np

from ._args import forgiving
from ._lab import Session
from .base import BaseWorkflow, WorkflowContext

MAX_INPUTS = 12
MAX_EVALUATIONS = 400_000
MAX_ROWS = 20_000
DISTRIBUTIONS = ("uniform", "loguniform", "normal", "triangular")
INK, MUTED, PRIMARY, SOFT, WARM = "#10131A", "#5E6881", "#4B3FE0", "#B9B4F5", "#E0613F"

_FUNCS: dict[str, Callable] = {
    "sqrt": np.sqrt, "exp": np.exp, "log": np.log, "log10": np.log10, "log2": np.log2, "sin": np.sin, "cos": np.cos, "tan": np.tan,
    "arctan": np.arctan, "arcsin": np.arcsin, "arccos": np.arccos, "tanh": np.tanh, "abs": np.abs, "minimum": np.minimum,
    "maximum": np.maximum, "where": np.where, "clip": np.clip, "floor": np.floor, "ceil": np.ceil, "hypot": np.hypot, "power": np.power,
}
_CONSTS = {"pi": math.pi, "e": math.e}
_BIN = {ast.Add: np.add, ast.Sub: np.subtract, ast.Mult: np.multiply, ast.Div: np.true_divide, ast.Pow: np.power, ast.Mod: np.mod,
        ast.FloorDiv: np.floor_divide, ast.BitAnd: np.logical_and, ast.BitOr: np.logical_or}
_CMP = {ast.Lt: np.less, ast.LtE: np.less_equal, ast.Gt: np.greater, ast.GtE: np.greater_equal, ast.Eq: np.equal, ast.NotEq: np.not_equal}


def _compile(source: str, names: set[str]) -> Callable[[dict[str, np.ndarray]], np.ndarray]:
    """A formula over the named inputs, as a vectorised function. Only arithmetic, comparisons and the listed functions are allowed;
    earlier lines may define helper names (`area = w * h`) and the last line is the result."""
    if not source or len(source) > 2000:
        raise ValueError("Give the formula as text of at most 2000 characters, for example 'k * area * dT / thickness'.")
    try:
        tree = ast.parse(source.strip().replace("^", "**"), mode="exec")
    except SyntaxError as exc:
        raise ValueError(f"The formula is not valid: {exc.msg} (line {exc.lineno}).") from exc
    if not tree.body or not isinstance(tree.body[-1], ast.Expr):
        raise ValueError("The last line of the formula must be the result expression, not an assignment.")
    known = set(names) | set(_CONSTS)
    for stmt in tree.body[:-1]:
        if not (isinstance(stmt, ast.Assign) and len(stmt.targets) == 1 and isinstance(stmt.targets[0], ast.Name)):
            raise ValueError("Lines before the last may only define a name, like 'area = w * h'.")
        known.add(stmt.targets[0].id)

    def check(node: ast.AST, scope: set[str]) -> None:
        if isinstance(node, ast.Constant):
            if isinstance(node.value, bool) or not isinstance(node.value, (int, float)):
                raise ValueError("Only numbers are allowed as constants in the formula.")
        elif isinstance(node, ast.Name):
            if node.id not in scope:
                raise ValueError(f"'{node.id}' is not an input or a constant. Inputs: {', '.join(sorted(names))}. Functions: {', '.join(sorted(_FUNCS))}.")
        elif isinstance(node, ast.BinOp) and type(node.op) in _BIN:
            check(node.left, scope), check(node.right, scope)
        elif isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.USub, ast.UAdd, ast.Not, ast.Invert)):
            check(node.operand, scope)
        elif isinstance(node, ast.Compare) and all(type(o) in _CMP for o in node.ops):
            check(node.left, scope)
            for c in node.comparators:
                check(c, scope)
        elif isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id in _FUNCS and not node.keywords:
            for a in node.args:
                check(a, scope)
        else:
            raise ValueError(f"The formula uses something that is not allowed ({type(node).__name__}). Use numbers, input names, + - * / ** %, comparisons and: {', '.join(sorted(_FUNCS))}.")

    scope = set(names) | set(_CONSTS)
    for stmt in tree.body[:-1]:
        check(stmt.value, scope)
        scope.add(stmt.targets[0].id)
    check(tree.body[-1].value, scope)

    def ev(node: ast.AST, env: dict[str, Any]):
        if isinstance(node, ast.Constant):
            return float(node.value)
        if isinstance(node, ast.Name):
            return env[node.id]
        if isinstance(node, ast.BinOp):
            return _BIN[type(node.op)](ev(node.left, env), ev(node.right, env))
        if isinstance(node, ast.UnaryOp):
            v = ev(node.operand, env)
            return -v if isinstance(node.op, ast.USub) else v if isinstance(node.op, ast.UAdd) else np.logical_not(v)
        if isinstance(node, ast.Compare):
            left, out = ev(node.left, env), None
            for op, comp in zip(node.ops, node.comparators):
                right = ev(comp, env)
                part = _CMP[type(op)](left, right)
                out = part if out is None else np.logical_and(out, part)
                left = right
            return out
        return _FUNCS[node.func.id](*[ev(a, env) for a in node.args])

    def run(values: dict[str, np.ndarray]) -> np.ndarray:
        env: dict[str, Any] = {**_CONSTS, **values}
        with np.errstate(all="ignore"):
            for stmt in tree.body[:-1]:
                env[stmt.targets[0].id] = ev(stmt.value, env)
            out = ev(tree.body[-1].value, env)
        n = len(next(iter(values.values())))
        return np.broadcast_to(np.asarray(out, dtype=float), (n,)).copy()
    return run


class _Input:
    def __init__(self, name: str, dist: str, low: float, high: float, mode: float | None = None, mean: float | None = None, sd: float | None = None):
        self.name, self.dist, self.low, self.high = name, dist, float(low), float(high)
        self.mode, self.mean, self.sd = mode, mean, sd

    def ppf(self, u: np.ndarray) -> np.ndarray:
        from scipy import stats
        u = np.clip(u, 1e-9, 1 - 1e-9)
        if self.dist == "uniform":
            return self.low + u * (self.high - self.low)
        if self.dist == "loguniform":
            return np.exp(math.log(self.low) + u * (math.log(self.high) - math.log(self.low)))
        if self.dist == "normal":
            return stats.norm.ppf(u, loc=self.mean, scale=self.sd)
        c = (self.mode - self.low) / (self.high - self.low)
        return stats.triang.ppf(u, c, loc=self.low, scale=self.high - self.low)

    def describe(self) -> str:
        if self.dist == "normal":
            return f"normal, mean {_sig(self.mean)}, sd {_sig(self.sd)}"
        if self.dist == "triangular":
            return f"triangular {_sig(self.low)} to {_sig(self.high)}, most likely {_sig(self.mode)}"
        return f"{self.dist} {_sig(self.low)} to {_sig(self.high)}"


def _parse_inputs(raw: str) -> list[_Input]:
    """[{"name": "k", "low": 0.1, "high": 0.4, "dist": "uniform"}, ...] or {"k": [0.1, 0.4], "rate": {"dist": "normal", "mean": 2, "sd": 0.3}}."""
    try:
        obj = json.loads(raw) if isinstance(raw, str) else raw
    except json.JSONDecodeError as exc:
        raise ValueError(f"`inputs` must be JSON like {{\"speed\": [10, 30], \"mass\": [1, 5]}}: {exc.msg}.") from exc
    items: list[dict] = []
    if isinstance(obj, dict):
        for name, spec in obj.items():
            if isinstance(spec, (list, tuple)):
                items.append({"name": name, "low": spec[0], "high": spec[-1], **({"mode": spec[1]} if len(spec) == 3 else {})})
            elif isinstance(spec, dict):
                items.append({"name": name, **spec})
            else:
                raise ValueError(f"Input '{name}' needs a range [low, high] or an object with dist, low and high.")
    elif isinstance(obj, list):
        items = [dict(i) for i in obj if isinstance(i, dict)]
    if not items:
        raise ValueError("Give at least one input with its range, for example inputs={\"speed\": [10, 30], \"mass\": [1, 5]}.")
    if len(items) > MAX_INPUTS:
        raise ValueError(f"At most {MAX_INPUTS} inputs at once; got {len(items)}. Fix the ones you know and vary the rest.")
    out, seen = [], set()
    for it in items:
        name = str(it.get("name", "")).strip()
        if not name.isidentifier() or name in _FUNCS or name in _CONSTS:
            raise ValueError(f"Input name '{name}' must be a plain word like speed or k_1, and not a function name.")
        if name in seen:
            raise ValueError(f"Input '{name}' is listed twice.")
        seen.add(name)
        dist = str(it.get("dist", "normal" if "sd" in it else "uniform")).lower()
        if dist not in DISTRIBUTIONS:
            raise ValueError(f"Input '{name}': dist must be one of {', '.join(DISTRIBUTIONS)}.")
        try:
            if dist == "normal":
                if "mean" in it and "sd" in it:
                    mean, sd = float(it["mean"]), float(it["sd"])
                else:
                    lo, hi = float(it["low"]), float(it["high"])
                    mean, sd = (lo + hi) / 2, (hi - lo) / 3.92                    # low and high read as a 95% range
                if not sd > 0:
                    raise ValueError("sd must be above zero")
                out.append(_Input(name, dist, mean - 3 * sd, mean + 3 * sd, mean=mean, sd=sd))
                continue
            lo, hi = float(it["low"]), float(it["high"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError(f"Input '{name}' needs numeric low and high ({exc}).") from exc
        if not (math.isfinite(lo) and math.isfinite(hi)) or not hi > lo:
            raise ValueError(f"Input '{name}': high must be above low (got {lo} and {hi}).")
        if dist == "loguniform" and lo <= 0:
            raise ValueError(f"Input '{name}': a loguniform range must be above zero.")
        mode = float(it.get("mode", (lo + hi) / 2))
        if dist == "triangular" and not lo <= mode <= hi:
            raise ValueError(f"Input '{name}': mode must lie between low and high.")
        out.append(_Input(name, dist, lo, hi, mode=mode))
    return out


def _sig(v: float) -> str:
    if v is None or not np.isfinite(v):
        return "n/a"
    return f"{v:.3g}" if abs(v) < 1000 else f"{v:,.0f}"


def _pct(p: float) -> str:
    return "under 1%" if p < 0.005 else "over 99%" if p > 0.995 else f"{p:.0%}"


def _sobol(f: Callable[[np.ndarray], np.ndarray], inputs: list[_Input], n_base: int, seed: int, check=lambda: None):
    """Saltelli/Jansen estimators on a scrambled Sobol sequence. `f` takes an (n, d) matrix and returns n outputs.
    Returns S1, ST (with 95% bootstrap intervals), samples A and their outputs fA."""
    from scipy.stats import qmc
    d = len(inputs)
    u = qmc.Sobol(d=2 * d, scramble=True, seed=seed).random(n_base)
    A = np.column_stack([inp.ppf(u[:, i]) for i, inp in enumerate(inputs)])
    B = np.column_stack([inp.ppf(u[:, d + i]) for i, inp in enumerate(inputs)])
    fA, fB = f(A), f(B)
    fAB = np.empty((d, n_base))
    for i in range(d):
        check()
        M = A.copy()
        M[:, i] = B[:, i]
        fAB[i] = f(M)
    if not (np.all(np.isfinite(fA)) and np.all(np.isfinite(fB)) and np.all(np.isfinite(fAB))):
        bad = 1.0 - float(np.mean(np.concatenate([np.isfinite(fA), np.isfinite(fB), np.isfinite(fAB).ravel()])))
        raise ValueError(f"The result is not a number for {bad:.1%} of the sampled inputs (division by zero, log of a negative, ...). Narrow the ranges or fix the formula.")

    def indices(idx: np.ndarray):
        a, b, ab = fA[idx], fB[idx], fAB[:, idx]
        var = float(np.var(np.concatenate([a, b])))
        if var <= 1e-300:
            return np.zeros(d), np.zeros(d), 0.0
        s1 = np.mean(b * (ab - a), axis=1) / var
        st = 0.5 * np.mean((a - ab) ** 2, axis=1) / var
        return s1, st, var
    all_idx = np.arange(n_base)
    s1, st, var = indices(all_idx)
    rng = np.random.default_rng(seed)
    boots = [indices(rng.integers(0, n_base, n_base)) for _ in range(150)]
    s1_ci = np.percentile([b[0] for b in boots], [2.5, 97.5], axis=0)
    st_ci = np.percentile([b[1] for b in boots], [2.5, 97.5], axis=0)
    return s1, st, s1_ci, st_ci, var, A, fA, fB


def _read_table(data: str, csv_path: str, ctx) -> tuple[list[str], np.ndarray]:
    text = ""
    if csv_path:
        from tools.fs_policy import FsPolicy
        exp = ctx.experiment
        base = Path(ctx.project.dir).resolve()
        pol = FsPolicy.for_experiment(exp, ctx.project) if exp else FsPolicy(experiment_dir=base, temp_dir=base, project_dir=base)
        target = pol.resolve_read(csv_path)
        if not target.is_file():
            raise ValueError(f"I could not find {csv_path}. Put the data file in the project (for example in references/) and give its path.")
        text = target.read_text(encoding="utf-8-sig", errors="replace")
    else:
        text = (data or "").strip()
    if not text:
        raise ValueError("Give the table: `data` as JSON {column: [values]} or CSV text, or `csv_path` to a file in the project.")
    if text[0] == "{":
        obj = json.loads(text)
        names = list(obj)
        cols = [obj[n] for n in names]
        if len({len(c) for c in cols}) != 1:
            raise ValueError("All columns must have the same number of values.")
        rows = list(zip(*cols))
    else:
        parsed = [r for r in csv.reader(io.StringIO(text.replace(";", ",").replace("\t", ","))) if r and any(c.strip() for c in r)]
        names, rows = [h.strip() for h in parsed[0]], parsed[1:]
    clean = []
    for r in rows:
        try:
            clean.append([float(v) for v in r])
        except (TypeError, ValueError):
            continue                                                   # a row with text or blanks is skipped
    if not clean:
        raise ValueError("No numeric rows found. Every column used must be numbers; the first row is the header.")
    return names, np.array(clean, dtype=float)


class SensitivityWorkflow(BaseWorkflow):
    routing = "Find which inputs matter most and how uncertain the answer is: give a formula and the range of each input (or a data table), and get a ranking of drivers, a tornado chart, an output risk band and the chance of crossing a limit"

    @property
    def id(self) -> str:
        return "sensitivity"

    @property
    def tool_name(self) -> str:
        return "run_sensitivity"

    @property
    def title(self) -> str:
        return "Sensitivity & Risk"

    @property
    def description(self) -> str:
        return (
            "Sensitivity and uncertainty analysis. Give a formula over named inputs, each with a range or distribution (uniform, loguniform, normal, "
            "triangular), or a data table with an output column. Runs a Sobol analysis (first-order and total effect with 95% intervals), a "
            "one-at-a-time tornado, and a Monte Carlo spread of the result (5th to 95th percentile, and the probability of going above or below a "
            "limit). Says which inputs drive the answer, which are safe to ignore, and whether inputs interact."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, expression: str = "", inputs: str = "", output_name: str = "result", unit: str = "", threshold: float | None = None,
            direction: str = "above", samples: int = 1024, seed: int = 7, data: str = "", csv_path: str = "", output_column: str = "",
            input_columns: str = "", **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        direction = (direction or "above").strip().lower()
        if direction not in ("above", "below"):
            return s.finish("direction must be above or below (which side of the threshold counts as the risk).", success=False)
        table_mode = bool(data or csv_path)
        if table_mode and expression:
            return s.finish("Give either a formula (expression and inputs) or a data table (data or csv_path and output_column), not both.", success=False)
        if not table_mode and not expression:
            return s.finish("Give a formula with `expression` and `inputs`, or a data table with `data` or `csv_path` and `output_column`.", success=False)
        n_base = 1 << max(8, min(14, int(math.log2(max(256, int(samples or 1024))))))
        seed = abs(int(seed or 0)) % (2 ** 32)
        notes: list[str] = []
        quality = ""
        try:
            if table_mode:
                inputs_list, f, output_name, unit, quality = self._table_model(ctx, s, data, csv_path, output_column, input_columns, output_name, unit, seed, notes)
            else:
                inputs_list = _parse_inputs(inputs)
                fn = _compile(expression, {i.name for i in inputs_list})
                names = [i.name for i in inputs_list]

                def f(X: np.ndarray) -> np.ndarray:
                    return fn({n: X[:, k] for k, n in enumerate(names)})
        except (ValueError, OSError, json.JSONDecodeError) as exc:
            return s.finish(str(exc), success=False)
        d = len(inputs_list)
        while n_base * (d + 2) > MAX_EVALUATIONS and n_base > 256:
            n_base //= 2
        names = [i.name for i in inputs_list]

        s.phase("Sampling", f"{d} inputs, {n_base * (d + 2):,} evaluations")
        try:
            s1, st, s1_ci, st_ci, var, A, fA, fB = _sobol(f, inputs_list, n_base, seed, check=s.check_cancel)
        except ValueError as exc:
            return s.finish(str(exc), success=False)
        out_all = np.concatenate([fA, fB])
        if float(np.std(out_all)) <= 1e-12 * max(1.0, abs(float(np.mean(out_all)))):
            return s.finish(f"The result does not change across these ranges (always about {_sig(float(np.mean(out_all)))}), so there is nothing to rank. "
                            "Check the formula uses the inputs, or widen the ranges.", success=False)

        s.phase("Tornado", "one input at a time")
        base_x = np.array([[i.ppf(np.array([0.5]))[0] for i in inputs_list]])
        base_out = float(f(base_x)[0])
        lo_x = np.repeat(base_x, d, axis=0)
        hi_x = np.repeat(base_x, d, axis=0)
        for k, inp in enumerate(inputs_list):
            lo_x[k, k] = float(inp.ppf(np.array([0.05]))[0])
            hi_x[k, k] = float(inp.ppf(np.array([0.95]))[0])
        lo_out, hi_out = f(lo_x), f(hi_x)

        order = np.argsort(-st)
        s1c, stc = np.clip(s1, 0, None), np.clip(st, 0, None)
        total_st = float(np.sum(stc)) or 1.0
        interaction = float(max(0.0, np.sum(st) - np.sum(s1)))
        p = np.percentile(out_all, [5, 25, 50, 75, 95])
        mean, sd = float(np.mean(out_all)), float(np.std(out_all))
        prob = None
        if threshold is not None:
            prob = float(np.mean(out_all > threshold)) if direction == "above" else float(np.mean(out_all < threshold))

        label = f"{output_name} ({unit})" if unit else output_name
        rows = []
        for k in order:
            share = stc[k] / total_st
            rows.append([names[k], inputs_list[k].describe(), f"{s1[k]:.2f}", f"{st[k]:.2f} ({st_ci[0, k]:.2f} to {st_ci[1, k]:.2f})", f"{share:.0%}",
                         f"{_sig(float(lo_out[k] - base_out))} / {_sig(float(hi_out[k] - base_out))}"])
        s.save_table("sensitivity_indices.md", ["input", "range", "first-order", "total effect (95% interval)", "share of influence", "tornado swing (low / high)"], rows,
                     title=f"What drives {output_name}")
        s.save_table("output_summary.md", ["statistic", output_name], [
            ["mean", _sig(mean)], ["standard deviation", _sig(sd)], ["5th percentile", _sig(p[0])], ["25th percentile", _sig(p[1])],
            ["median", _sig(p[2])], ["75th percentile", _sig(p[3])], ["95th percentile", _sig(p[4])],
            *([[f"chance {direction} {_sig(threshold)}", f"{prob:.1%}"]] if prob is not None else [])], title="Spread of the result")

        # --- charts ---
        top = order[:min(d, 10)]
        y = np.arange(len(top))[::-1]

        def draw_rank(ax):
            h = 0.36
            ax.barh(y + h / 2, stc[top], height=h, color=PRIMARY, label="total effect (with interactions)",
                    xerr=[np.clip(stc[top] - st_ci[0, top], 0, None), np.clip(st_ci[1, top] - stc[top], 0, None)], error_kw={"ecolor": MUTED, "lw": 1, "capsize": 2})
            ax.barh(y - h / 2, s1c[top], height=h, color=SOFT, label="first-order (alone)")
            ax.set_yticks(y)
            ax.set_yticklabels([names[k] for k in top])
            ax.set_xlim(0, max(1.0, float(np.max(stc[top])) * 1.08))
            ax.set_xlabel("share of the result's variance")
        lead = names[order[0]]
        s.figure("sensitivity_ranking.png", draw_rank, size=(9, max(3.6, 0.55 * len(top) + 2.2)),
                 title=(f"{lead} drives {output_name}" if d == 1 or stc[order[0]] > 1.5 * stc[order[1]] else f"{lead} and {names[order[1]]} drive {output_name}" if stc[order[0]] + stc[order[1]] > 0.6 * total_st else f"Several inputs shape {output_name}"),
                 subtitle=f"Sobol sensitivity, {n_base * (d + 2):,} evaluations")

        t_order = np.argsort(-np.abs(hi_out - lo_out))[:min(d, 10)]
        ty = np.arange(len(t_order))[::-1]

        def draw_tornado(ax):
            for yy, k in zip(ty, t_order):
                for val, col in ((lo_out[k], SOFT), (hi_out[k], PRIMARY)):
                    ax.barh(yy, val - base_out, left=base_out, color=col, height=0.6)
            ax.axvline(base_out, color=INK, lw=1.2)
            ax.set_yticks(ty)
            ax.set_yticklabels([names[k] for k in t_order])
            ax.set_xlabel(label)
            ax.text(0.99, 0.02, "dark = input at its 95th percentile, light = 5th", transform=ax.transAxes, ha="right", fontsize=9.5, color=MUTED)
        s.figure("tornado.png", draw_tornado, size=(9, max(3.6, 0.55 * len(t_order) + 2.2)), title=f"One input at a time: {names[t_order[0]]} swings it most",
                 subtitle=f"Everything else held at its middle value ({_sig(base_out)})")

        def draw_dist(ax):
            ax.hist(out_all, bins=48, color=PRIMARY, alpha=0.85, edgecolor="white", linewidth=0.4)
            if threshold is not None:
                lim = ax.get_xlim()
                ax.axvspan(threshold, lim[1], color=WARM, alpha=0.13, lw=0) if direction == "above" else ax.axvspan(lim[0], threshold, color=WARM, alpha=0.13, lw=0)
                ax.axvline(threshold, color=WARM, lw=2)
                ax.set_xlim(lim)
            for v, t in ((p[0], "5%"), (p[2], "median"), (p[4], "95%")):
                ax.axvline(v, color=INK, lw=1, ls="--")
                ax.text(v, ax.get_ylim()[1] * 0.97, t, ha="center", va="top", fontsize=9.5, color=INK, bbox=dict(fc="white", ec="none", pad=1.5))
            ax.set_xlabel(label)
            ax.set_ylabel("samples")
        s.figure("output_distribution.png", draw_dist, size=(9.5, 5),
                 title=(f"{_pct(prob)} chance {output_name} goes {direction} {_sig(threshold)}" if prob is not None else f"{output_name}: 90% of outcomes fall in {_sig(p[0])} to {_sig(p[4])}"),
                 subtitle=f"Median {_sig(p[2])}, 5th to 95th percentile {_sig(p[0])} to {_sig(p[4])}")

        top3 = order[:min(3, d)]

        def draw_scatter(fig, axs):
            sub = np.random.default_rng(seed).choice(len(fA), min(700, len(fA)), replace=False)
            for ax, k in zip(axs[0], top3):
                xs, ys = A[sub, k], fA[sub]
                ax.scatter(xs, ys, s=9, color=PRIMARY, alpha=0.35, lw=0)
                bins = np.quantile(A[:, k], np.linspace(0, 1, 13))
                mid, avg = [], []
                for a, b in zip(bins[:-1], bins[1:]):
                    m = (A[:, k] >= a) & (A[:, k] <= b)
                    if m.any():
                        mid.append(float(np.mean(A[m, k])))
                        avg.append(float(np.mean(fA[m])))
                ax.plot(mid, avg, color=INK, lw=2)
                ax.set_title(names[k])
                ax.set_xlabel(names[k])
            axs[0, 0].set_ylabel(label)
            for ax in axs[0, len(top3):]:
                ax.axis("off")
        s.figure_grid("driver_scatter.png", draw_scatter, 1, max(len(top3), 1), size=(4.2 * max(len(top3), 1), 4.2), title="How the result responds to the top drivers",
                      subtitle="Line = average result at that input value")

        # --- reading ---
        lead_share = stc[order[0]] / total_st
        negligible = [names[k] for k in order if stc[k] / total_st < 0.03]
        parts = [f"{lead} is the main driver of {output_name} ({lead_share:.0%} of the influence)." if d == 1 or stc[order[0]] > 1.5 * stc[order[1]]
                 else f"{lead} and {names[order[1]]} are the main drivers of {output_name} ({lead_share:.0%} and {stc[order[1]] / total_st:.0%} of the influence)."]
        if d > 2:
            parts.append(f"Next: {', '.join(names[k] for k in order[2:4] if stc[k] / total_st >= 0.03)}.") if stc[order[2]] / total_st >= 0.03 else None
        if negligible and len(negligible) < d:
            parts.append(f"{', '.join(negligible)} barely matter and can be fixed at a typical value.")
        if interaction > 0.1 * max(float(np.sum(st)), 1e-9) and d > 1:
            parts.append("Inputs interact (the effect of one depends on the others), so changing them one at a time understates their combined effect.")
        parts.append(f"With these ranges {output_name} is {_sig(p[2])} in the middle, and 90% of outcomes fall between {_sig(p[0])} and {_sig(p[4])}.")
        if prob is not None:
            parts.append(f"The chance it goes {direction} {_sig(threshold)} is {_pct(prob)}.")
        if quality:
            parts.append(quality)
        for n in notes:
            s._warn(n)
        nums = [(f"{lead_share:.0%}", f"of influence: {lead}"), (f"{_sig(p[0])} to {_sig(p[4])}", f"{output_name}, 90% range")]
        if prob is not None:
            nums.append((_pct(prob).replace("under 1%", "<1%").replace("over 99%", ">99%"), f"chance {direction} {_sig(threshold)}"))
        s.headline(numbers=nums, next_steps=f"Pin down {lead} first (a better estimate of it narrows the result most); fix the inputs that barely matter; run a what-if on the top driver")
        return s.finish(" ".join(parts), ranking=[{"input": names[k], "total_effect": float(st[k]), "first_order": float(s1[k]), "share": float(stc[k] / total_st)} for k in order],
                        output={"mean": mean, "sd": sd, "p5": float(p[0]), "p50": float(p[2]), "p95": float(p[4])},
                        probability=prob, interaction=interaction, evaluations=n_base * (d + 2))

    def _table_model(self, ctx, s, data, csv_path, output_column, input_columns, output_name, unit, seed, notes):
        """Learn the output from the table with a tree ensemble, then analyse the learned model over the observed ranges."""
        names, arr = _read_table(data, csv_path, ctx)
        if len(arr) > MAX_ROWS:
            raise ValueError(f"At most {MAX_ROWS} rows; got {len(arr)}. Sample the table first.")
        lower = [n.lower() for n in names]
        if not output_column:
            raise ValueError(f"Say which column is the result with output_column. The columns are: {', '.join(names)}.")
        if output_column.lower() not in lower:
            raise ValueError(f"No column called '{output_column}'. The columns are: {', '.join(names)}.")
        oi = lower.index(output_column.lower())
        if input_columns.strip():
            wanted = [c.strip() for c in input_columns.split(",") if c.strip()]
            missing = [c for c in wanted if c.lower() not in lower]
            if missing:
                raise ValueError(f"No column called {', '.join(missing)}. The columns are: {', '.join(names)}.")
            ii = [lower.index(c.lower()) for c in wanted]
        else:
            ii = [k for k in range(len(names)) if k != oi]
        ii = [k for k in ii if k != oi and float(np.ptp(arr[:, k])) > 0]
        if not ii:
            raise ValueError("No input column varies. Sensitivity needs inputs that take different values.")
        if len(ii) > MAX_INPUTS:
            raise ValueError(f"{len(ii)} input columns; at most {MAX_INPUTS}. Name the ones to use with input_columns.")
        if len(arr) < 30:
            raise ValueError(f"Need at least 30 rows to learn how the result depends on the inputs; got {len(arr)}.")
        X, y = arr[:, ii], arr[:, oi]
        s.phase("Learning the table", f"{len(arr)} rows, {len(ii)} inputs")
        from sklearn.ensemble import ExtraTreesRegressor
        from sklearn.model_selection import cross_val_score
        model = ExtraTreesRegressor(n_estimators=250, min_samples_leaf=2, random_state=seed, n_jobs=1)
        cv = float(np.mean(cross_val_score(model, X, y, cv=min(5, len(arr) // 6), scoring="r2")))
        model.fit(X, y)
        quality = (f"The table model predicts held-out rows with R² {cv:.2f}." if cv >= 0.5 else
                   f"The table model only predicts held-out rows with R² {cv:.2f}, so treat this ranking as a rough guide.")
        if cv < 0.3:
            notes.append("The inputs explain little of the result in this table; the ranking is unreliable. More rows or other input columns would help.")
        notes.append("Inputs are varied independently over their observed ranges; if the columns are strongly related in your data, some combinations are not realistic.")
        inputs_list = [_Input(names[k], "uniform", float(np.min(arr[:, k])), float(np.max(arr[:, k]))) for k in ii]

        def f(M: np.ndarray) -> np.ndarray:
            return model.predict(M)
        return inputs_list, f, (output_name if output_name != "result" else names[oi]), unit, quality

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        @forgiving
        def run_sensitivity(expression: str = "", inputs: str = "", output_name: str = "result", unit: str = "", threshold: float | None = None,
                            direction: str = "above", samples: int = 1024, seed: int = 7, data: str = "", csv_path: str = "", output_column: str = "",
                            input_columns: str = "") -> str:
            """Find which inputs drive a result and how uncertain it is (Sobol sensitivity, tornado, risk band).

            Args:
                expression: The formula, using the input names, for example "0.5 * rho * v**2 * cd * area". Several lines may define helpers; the last line is the result. Functions: sqrt, exp, log, sin, cos, tan, abs, minimum, maximum, where, clip.
                inputs: JSON of every input with its range, for example {"v": [10, 40], "cd": [0.25, 0.4], "rho": {"dist": "normal", "mean": 1.2, "sd": 0.05}}. dist is uniform (default), loguniform, normal or triangular (add "mode").
                output_name: What the result is called, for chart titles.
                unit: Unit of the result.
                threshold: Optional limit; reports the probability the result goes above (or below) it.
                direction: above or below: which side of the threshold is the risk.
                samples: Base sample size (256 to 16384, a power of two is used). More is smoother but slower.
                seed: Random seed.
                data: Instead of a formula, a table as JSON {column: [values]} or CSV text.
                csv_path: Or a CSV in the project (for example references/runs.csv); numbers only, first row is the header.
                output_column: For a table: the result column. All other varying columns are inputs unless input_columns lists them (comma separated).
                input_columns: For a table: comma-separated input columns to use.
            """
            return json.dumps(wf.run(ctx, expression=expression, inputs=inputs, output_name=output_name, unit=unit, threshold=threshold, direction=direction,
                                     samples=samples, seed=seed, data=data, csv_path=csv_path, output_column=output_column, input_columns=input_columns), indent=2, default=str)
        return run_sensitivity
