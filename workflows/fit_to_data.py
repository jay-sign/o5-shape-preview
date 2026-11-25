"""Fit a model to real data: which parameters explain this curve (an outbreak's infection rate, a growth curve, a trend), with honest uncertainty."""

from __future__ import annotations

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

EPIDEMIC = ("sir", "seir")
CURVES = ("linear", "exponential", "power", "logistic", "gompertz")
MODELS = EPIDEMIC + CURVES
MAX_POINTS = 5000


def _sir(t, beta, gamma, i0, n, sigma=None, quantity="new_cases"):
    """Daily SIR (or SEIR when sigma is given) integrated on a one-day grid; returns what the data measures."""
    from scipy.integrate import solve_ivp
    horizon = float(np.max(t)) + 1.0

    def rhs(_, y):
        s, e, i, r = y
        inf = beta * s * i / n
        if sigma is None:
            return [-inf, 0.0, inf - gamma * i, gamma * i]
        return [-inf, inf - sigma * e, sigma * e - gamma * i, gamma * i]

    y0 = [n - i0, 0.0, i0, 0.0]
    grid = np.arange(0.0, math.ceil(horizon) + 1.0)
    sol = solve_ivp(rhs, (0.0, grid[-1]), y0, t_eval=grid, rtol=1e-7, atol=1e-6)
    s, i = sol.y[0], sol.y[2]
    if quantity == "active":
        series = i
    else:
        series = np.concatenate([[0.0], -np.diff(s)])           # new infections per day
    return np.interp(t, grid[:len(series)], series)


def _builders(model, x, y, population, incubation, quantity):
    """(function f(t, *p), starting guesses, parameter names, lower bounds, upper bounds) with positive parameters fitted in log space where sensible."""
    ymax, xr = float(np.max(np.abs(y))) or 1.0, float(np.ptp(x)) or 1.0
    if model == "linear":
        return (lambda t, a, b: a * t + b), [[ymax / xr, float(y[0])]], ["slope", "intercept"], [-np.inf, -np.inf], [np.inf, np.inf]
    if model == "exponential":
        return (lambda t, a, r: a * np.exp(r * t)), [[max(abs(y[0]), 1e-6), r] for r in (0.5 / xr, 3 / xr, -1 / xr)], ["start", "growth rate"], [-np.inf, -np.inf], [np.inf, np.inf]
    if model == "power":
        return (lambda t, a, b: a * np.power(np.maximum(t, 1e-9), b)), [[ymax / xr, 1.0], [ymax / xr, 2.0], [ymax / xr, 0.5]], ["scale", "exponent"], [-np.inf, -5], [np.inf, 8]
    if model == "logistic":
        return (lambda t, k, r, t0: k / (1 + np.exp(-r * (t - t0)))), [[ymax * m, 4 / xr, float(np.median(x))] for m in (1.1, 1.6, 3)], ["ceiling", "rate", "midpoint"], [0, 0, -np.inf], [np.inf, np.inf, np.inf]
    if model == "gompertz":
        return (lambda t, k, b, c: k * np.exp(-b * np.exp(-c * t))), [[ymax * m, 3.0, 3 / xr] for m in (1.2, 2)], ["ceiling", "displacement", "rate"], [0, 0, 0], [np.inf, np.inf, np.inf]
    sig = 1.0 / incubation if model == "seir" else None
    n_fixed = population
    peak_t = float(x[int(np.argmax(y))]) or xr / 3
    starts, names, lo, hi = [], None, None, None
    if n_fixed:
        f = lambda t, beta, gamma, i0: _sir(t, beta, gamma, i0, n_fixed, sig, quantity)
        names, lo, hi = ["beta (infections per case per day)", "gamma (recovery rate per day)", "initial cases"], [0.01, 0.01, 1e-3], [5.0, 3.0, n_fixed * 0.1]
        for b, g in ((0.4, 0.2), (0.8, 0.3), (0.25, 0.1), (1.5, 0.5)):
            starts.append([b, g, max(1.0, float(y[0]))])
    else:                                                          # population unknown: fitted, with a wide range, and flagged
        f = lambda t, beta, gamma, i0, n: _sir(t, beta, gamma, i0, n, sig, quantity)
        names, lo, hi = ["beta (infections per case per day)", "gamma (recovery rate per day)", "initial cases", "population"], [0.01, 0.01, 1e-3, ymax * 2], [5.0, 3.0, ymax * 100, ymax * 1e5]
        for b, g in ((0.4, 0.2), (0.8, 0.3), (0.25, 0.1)):
            for mult in (10, 100):
                starts.append([b, g, max(1.0, float(y[0])), ymax * mult])
    return f, starts, names, lo, hi


def _fit(model, x, y, population, incubation, quantity):
    from scipy.optimize import least_squares
    f, starts, names, lo, hi = _builders(model, x, y, population, incubation, quantity)
    best = None
    for p0 in starts:
        p0 = np.clip(p0, np.where(np.isfinite(lo), lo, -1e30) + 1e-12, np.where(np.isfinite(hi), hi, 1e30) - 1e-12)
        try:
            r = least_squares(lambda p: f(x, *p) - y, p0, bounds=(lo, hi), x_scale="jac", max_nfev=400)
        except Exception:
            continue
        if np.all(np.isfinite(r.fun)) and (best is None or r.cost < best.cost):
            best = r
    if best is None:
        return None
    p = best.x
    n, k = len(x), len(p)
    sse = float(2 * best.cost)
    sst = float(np.sum((y - y.mean()) ** 2)) or 1.0
    se = np.full(k, np.nan)
    cov = None
    try:
        dof = max(n - k, 1)
        cov = np.linalg.pinv(best.jac.T @ best.jac) * (sse / dof)
        se = np.sqrt(np.clip(np.diag(cov), 0, None))
    except Exception:
        pass
    aicc = n * math.log(max(sse / n, 1e-300)) + 2 * k + (2 * k * (k + 1)) / max(n - k - 1, 1)
    return {"model": model, "f": f, "params": p, "names": names, "se": se, "cov": cov, "sse": sse, "r2": 1 - sse / sst,
            "rmse": math.sqrt(sse / n), "aicc": aicc, "lo": lo, "hi": hi}


def _band(fit, tgrid, draws=300, seed=0):
    """A 95% band for the curve: parameters drawn from the fit's covariance."""
    rng = np.random.default_rng(seed)
    p, cov = fit["params"], fit["cov"]
    if cov is None or not np.all(np.isfinite(cov)):
        return None
    try:
        samples = rng.multivariate_normal(p, cov, size=draws)
    except Exception:
        return None
    curves = []
    for s in samples:
        s = np.clip(s, np.where(np.isfinite(fit["lo"]), fit["lo"], -np.inf), np.where(np.isfinite(fit["hi"]), fit["hi"], np.inf))
        try:
            c = fit["f"](tgrid, *s)
        except Exception:
            continue
        if np.all(np.isfinite(c)):
            curves.append(c)
    if len(curves) < 20:
        return None
    arr = np.array(curves)
    return np.percentile(arr, 2.5, axis=0), np.percentile(arr, 97.5, axis=0)


def _read_series(data: str, csv_path: str, x_column: str, y_column: str, ctx) -> tuple[np.ndarray, np.ndarray, str, str]:
    """(x, y, x label, y label) from inline JSON/text numbers or a CSV file inside the project."""
    text = ""
    if csv_path:
        from tools.fs_policy import FsPolicy
        exp = ctx.experiment
        pol = FsPolicy.for_experiment(exp, ctx.project) if exp else FsPolicy(experiment_dir=Path(ctx.project.dir).resolve(), temp_dir=Path(ctx.project.dir).resolve(), project_dir=Path(ctx.project.dir).resolve())
        target = pol.resolve_read(csv_path)
        if not target.is_file():
            raise ValueError(f"I could not find {csv_path}. Put the data file in the project (for example in references/) and give its path.")
        text = target.read_text(encoding="utf-8-sig", errors="replace")
    else:
        text = data.strip()
    if not text:
        raise ValueError("Give the data: `data` as numbers or [[x, y], ...], or `csv_path` to a file in the project.")
    if text[0] in "[{":
        obj = json.loads(text)
        if isinstance(obj, dict):
            keys = list(obj)
            xk = x_column if x_column in obj else keys[0]
            yk = y_column if y_column in obj else (keys[1] if len(keys) > 1 else keys[0])
            xs, ys = [float(v) for v in obj[xk]], [float(v) for v in obj[yk]]
            return np.array(xs), np.array(ys), xk, yk
        if obj and isinstance(obj[0], (list, tuple)):
            return np.array([float(r[0]) for r in obj]), np.array([float(r[1]) for r in obj]), "x", "y"
        return np.arange(len(obj), dtype=float), np.array([float(v) for v in obj]), "day", "value"
    rows = [r for r in csv.reader(io.StringIO(text.replace(";", ",").replace("\t", ","))) if r and any(c.strip() for c in r)]
    header = rows[0]
    numeric_header = all(_isnum(c) for c in header)
    body = rows if numeric_header else rows[1:]
    names = [f"column {i + 1}" for i in range(len(header))] if numeric_header else [h.strip() for h in header]
    def col(name, default_idx):
        if name:
            lower = [n.lower() for n in names]
            if name.lower() in lower:
                return lower.index(name.lower())
            raise ValueError(f"No column called '{name}'. The columns are: {', '.join(names)}.")
        return default_idx
    if len(names) == 1:
        xi, yi = None, 0
    else:
        yi = col(y_column, 1)
        xi = col(x_column, 0)
    ys = [float(r[yi]) for r in body if len(r) > yi and _isnum(r[yi])]
    if xi is None:
        return np.arange(len(ys), dtype=float), np.array(ys), "day", names[yi]
    pairs = [(r[xi], r[yi]) for r in body if len(r) > max(xi, yi) and _isnum(r[yi])]
    if all(_isnum(a) for a, _ in pairs):
        return np.array([float(a) for a, _ in pairs]), np.array([float(b) for _, b in pairs]), names[xi], names[yi]
    return np.arange(len(pairs), dtype=float), np.array([float(b) for _, b in pairs]), "day", names[yi]


def _isnum(v) -> bool:
    try:
        float(str(v).strip())
        return True
    except ValueError:
        return False


def _sig(v: float) -> str:
    if not np.isfinite(v):
        return "n/a"
    return f"{v:.3g}" if abs(v) < 1e5 else f"{v:,.0f}"


class FitToDataWorkflow(BaseWorkflow):
    routing = "Fit a model to real data the user supplies (an outbreak's case curve, growth, a trend) to find the parameters that explain it, such as an infection rate and R0, with uncertainty, residuals and a forecast"

    @property
    def id(self) -> str:
        return "fit_to_data"

    @property
    def tool_name(self) -> str:
        return "run_fit_to_data"

    @property
    def title(self) -> str:
        return "Fit to Data"

    @property
    def description(self) -> str:
        return (
            "Fits a model to a data series the user supplies (numbers, or a CSV in the project): SIR or SEIR for an outbreak curve (finds the "
            "infection rate, recovery rate and R0), or a linear, exponential, power, logistic or Gompertz curve. 'auto' tries the curves and "
            "ranks them (AICc). Returns the best parameters with 95% intervals, goodness of fit, a forecast with an uncertainty band, residuals, "
            "and a plain-language reading of what the numbers mean."
        )

    @property
    def kind(self) -> str:
        return "simulation"

    def run(self, ctx: WorkflowContext, data: str = "", csv_path: str = "", model: str = "auto", x_column: str = "", y_column: str = "",
            population: float = 0.0, quantity: str = "new_cases", incubation_days: float = 3.0, forecast: int = 0, **kw) -> dict[str, Any]:
        s = Session(ctx, self.id)
        model = (model or "auto").strip().lower()
        if model != "auto" and model not in MODELS:
            return s.finish(f"model must be auto or one of {', '.join(MODELS)}.", success=False)
        if quantity not in ("new_cases", "active"):
            return s.finish("quantity must be new_cases (daily new cases) or active (people infected at once).", success=False)
        try:
            x, y, xl, yl = _read_series(data, csv_path, x_column, y_column, ctx)
        except (ValueError, OSError, json.JSONDecodeError) as e:
            return s.finish(str(e), success=False)
        keep = np.isfinite(x) & np.isfinite(y)
        x, y = x[keep], y[keep]
        if len(x) < 6:
            return s.finish(f"Need at least 6 data points to fit a model; got {len(x)}.", success=False)
        if len(x) > MAX_POINTS:
            return s.finish(f"At most {MAX_POINTS} points; got {len(x)}. Aggregate the data first.", success=False)
        order = np.argsort(x)
        x, y = x[order], y[order]
        t0 = float(x[0])
        t = x - t0                                              # fits run from day zero so starting values mean the same for every series
        if forecast < 0 or forecast > 3650:
            return s.finish("forecast is a number of days from 0 to 3650.", success=False)
        step = float(np.median(np.diff(t))) or 1.0
        if model in EPIDEMIC and (np.any(y < 0) or float(y.max()) <= 0):
            return s.finish("An outbreak model needs non-negative case counts with at least one case.", success=False)

        s.phase("Fitting", f"{len(x)} points, model {model}")
        candidates = list(CURVES) if model == "auto" else [model]
        if model == "auto" and np.all(y >= 0) and population:
            candidates += ["sir"]
        fits = []
        for m in candidates:
            s.check_cancel()
            if m == "power" and np.any(t <= 0):
                t_use = t + step                                # power laws need a positive start
            else:
                t_use = t
            f = _fit(m, t_use, y, population or 0.0, incubation_days, quantity)
            if f:
                f["t_off"] = (t_use - t)[0] if len(t) else 0.0
                fits.append(f)
        if not fits:
            return s.refuse(f"No {model} model could be fitted to this series. Plot the data and check its shape.", kit="")
        fits.sort(key=lambda f: f["aicc"])
        best = fits[0]
        if model == "auto" and np.all(y >= 0) and not population and float(y.max()) > 0 and best["r2"] < 0.9:
            note_auto = " If this is an outbreak, give the population to also try an SIR model."
        else:
            note_auto = ""

        off = best.get("t_off", 0.0)
        tgrid = np.linspace(float(t.min()), float(t.max()) + forecast, 400)
        pred_grid = best["f"](tgrid + off, *best["params"])
        resid = y - best["f"](t + off, *best["params"])
        band = _band({**best, "f": lambda tt, *p: best["f"](tt + off, *p)}, tgrid)

        pretty = best["model"].upper() if best["model"] in EPIDEMIC else best["model"]
        ci = [(p - 1.96 * e, p + 1.96 * e) for p, e in zip(best["params"], best["se"])]
        rows = [[n, _sig(p), f"{_sig(lo)} to {_sig(hi)}" if np.isfinite(lo) else "n/a"] for n, p, (lo, hi) in zip(best["names"], best["params"], ci)]
        extra_rows = []
        facts = {}
        if best["model"] in EPIDEMIC:
            beta, gamma = best["params"][0], best["params"][1]
            r0 = beta / gamma
            r0_se = r0 * math.sqrt((best["se"][0] / beta) ** 2 + (best["se"][1] / gamma) ** 2) if np.all(np.isfinite(best["se"][:2])) else float("nan")
            extra_rows.append(["R0 (beta / gamma)", _sig(r0), f"{_sig(r0 - 1.96 * r0_se)} to {_sig(r0 + 1.96 * r0_se)}" if np.isfinite(r0_se) else "n/a"])
            facts["r0"] = r0
            facts["infectious_period_days"] = 1.0 / gamma
        s.save_table("fit_parameters.md", ["parameter", "best fit", "95% interval"], rows + extra_rows, title=f"{pretty} fit")
        if len(fits) > 1:
            s.save_table("model_ranking.md", ["model", "R²", "RMSE", "AICc (lower is better)"],
                         [[f["model"], round(f["r2"], 4), _sig(f["rmse"]), round(f["aicc"], 1)] for f in fits], title="Models compared")

        def draw_fit(ax):
            tt = tgrid + t0
            if band is not None:
                ax.fill_between(tt, band[0], band[1], color="#4B3FE0", alpha=0.14, lw=0, label="95% band")
            if forecast:
                ax.axvspan(float(x.max()), float(tt.max()), color="#E8EBF2", alpha=0.7, lw=0, zorder=0)
                ax.text(float(x.max()) + (float(tt.max()) - float(x.max())) * 0.03, ax.get_ylim()[1] * 0.97, "forecast", va="top", fontsize=10, color="#5E6881")
            ax.plot(tt, pred_grid, color="#4B3FE0", lw=2.4, label=f"{pretty} fit")
            ax.scatter(x, y, s=22, color="#10131A", alpha=0.85, zorder=3, label="data")
        title = f"{pretty} fit explains the data (R² {best['r2']:.2f})" if best["r2"] >= 0.8 else f"{pretty} fit is only a rough match (R² {best['r2']:.2f})"
        s.figure("fit_curve.png", draw_fit, size=(9.5, 5.2), title=title, subtitle=f"{len(x)} points, best of {len(fits)} model(s) by AICc" if len(fits) > 1 else f"{len(x)} points",
                 xlabel=xl, ylabel=yl)

        def draw_resid(fig, axs):
            a, b = axs[0, 0], axs[0, 1]
            a.axhline(0, color="#5E6881", lw=1)
            a.scatter(x, resid, s=20, color="#4B3FE0", alpha=0.85)
            a.set_title("Residuals over time"); a.set_xlabel(xl); a.set_ylabel("data minus fit")
            b.hist(resid, bins=min(14, max(5, len(resid) // 4)), color="#4B3FE0", alpha=0.85, edgecolor="white")
            b.set_title("Residual spread"); b.set_xlabel("data minus fit"); b.set_ylabel("count")
        s.figure_grid("fit_residuals.png", draw_resid, 1, 2, size=(10, 4.2), title="How far off the fit is")

        nums = [("%.2f" % best["r2"], "R² of the best fit"), (_sig(best["rmse"]), "typical miss (RMSE)")]
        reading = ""
        if best["model"] in EPIDEMIC:
            nums.insert(0, (f"{facts['r0']:.2f}", "R0: people each case infects"))
            reading = (f" Each case infects about {facts['r0']:.1f} others early on and stays infectious for about {facts['infectious_period_days']:.1f} days"
                       f" ({'an epidemic that grows' if facts['r0'] > 1 else 'an outbreak that dies out'}).")
        elif best["model"] == "logistic":
            reading = f" It levels off at about {_sig(best['params'][0])} around {xl} {_sig(best['params'][2] + t0)}."
        elif best["model"] == "exponential":
            r = best["params"][1]
            reading = f" It {'doubles' if r > 0 else 'halves'} about every {math.log(2) / abs(r):.1f} {xl} units." if r else ""
        if forecast:
            nums.append((_sig(float(best["f"](np.array([float(t.max()) + forecast + off]), *best["params"])[0])), f"forecast in {forecast} days"))
        s.headline(numbers=nums[:4], next_steps="Compare another model; add more data points near the peak; test a response (masks, closures) in the city outbreak workflow" if best["model"] in EPIDEMIC else "Check the fit against new data as it arrives; try another model; ask what happens if a parameter changes")
        summary = (f"Best fit: {pretty} (R² {best['r2']:.2f}, typical miss {_sig(best['rmse'])}) on {len(x)} points." + reading
                   + (" The fit is rough; the data may not follow this model." if best["r2"] < 0.8 else "")
                   + (f" Also compared: {', '.join(f['model'] for f in fits[1:])}." if len(fits) > 1 else "") + note_auto)
        if best["model"] in EPIDEMIC and not population:
            s._warn("Population was not given, so it was fitted from the curve; R0 is less certain. Give the population for a firmer answer.")
        return s.finish(summary, parameters={n: float(p) for n, p in zip(best["names"], best["params"])}, model=best["model"], r2=float(best["r2"]), **facts)

    def as_tool(self, ctx: WorkflowContext) -> Callable:
        wf = self

        @forgiving
        def run_fit_to_data(data: str = "", csv_path: str = "", model: str = "auto", x_column: str = "", y_column: str = "",
                            population: float = 0.0, quantity: str = "new_cases", incubation_days: float = 3.0, forecast: int = 0) -> str:
            """Fit a model to a data series and report the parameters that explain it, with uncertainty.

            Args:
                data: The series: numbers (days are 0, 1, 2...), [[x, y], ...] or {"day": [...], "cases": [...]}. Or use csv_path.
                csv_path: A CSV in the project (for example references/cases.csv); first column is x, second is y unless x_column / y_column name them.
                model: auto (tries linear, exponential, power, logistic, Gompertz), sir, seir (outbreaks; give population), or one curve by name.
                x_column: CSV column for x (default the first).
                y_column: CSV column for y (default the second, or the only one).
                population: People at risk, for sir and seir (0 fits it from the curve, less certain).
                quantity: For sir and seir: new_cases (daily new cases) or active (people infected at once).
                incubation_days: For seir: mean days from exposure to infectious.
                forecast: Days to project beyond the data (0-3650).
            """
            return json.dumps(wf.run(ctx, data=data, csv_path=csv_path, model=model, x_column=x_column, y_column=y_column, population=population,
                                     quantity=quantity, incubation_days=incubation_days, forecast=forecast), indent=2, default=str)
        return run_fit_to_data
