"""Publish structured headline metrics and Markdown summary tables from custom experiment scripts."""
from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def _format_num_cell(value: Any) -> str:
    if isinstance(value, bool):
        return "yes" if value else "no"
    if isinstance(value, (int, float)):
        if isinstance(value, float):
            return f"{value:,.3g}" if abs(value) < 1000 else f"{value:,.0f}"
        return f"{value:,}"
    return str(value)


def _normalize_numbers(numbers: list | None) -> list[dict[str, str]]:
    out: list[dict[str, str]] = []
    for item in numbers or []:
        if isinstance(item, dict) and "value" in item and "label" in item:
            out.append({"value": str(item["value"]), "label": str(item["label"])})
        elif isinstance(item, (list, tuple)) and len(item) >= 2:
            out.append({"value": str(item[0]), "label": str(item[1])})
        if len(out) >= 4:
            break
    return out


def _extract_header_and_rows(tbl: Any) -> tuple[list[str], list[list[Any]]]:
    if not isinstance(tbl, dict):
        return [], []
    raw_hdr = tbl.get("header")
    if not raw_hdr:
        raw_hdr = tbl.get("headers") or tbl.get("columns") or tbl.get("cols") or []
    raw_rows = tbl.get("rows")
    if raw_rows is None:
        raw_rows = tbl.get("data") or []
    header = [str(h) for h in raw_hdr] if isinstance(raw_hdr, (list, tuple)) else []
    rows = [list(r) for r in raw_rows if isinstance(r, (list, tuple))] if isinstance(raw_rows, (list, tuple)) else []
    return header, rows


def publish_results(
    finding: str,
    numbers: list | None = None,
    *,
    tables: list[dict[str, Any]] | None = None,
    summary: str = "",
    highlights: list[str] | None = None,
    next_steps: str | list[str] = "",
    title: str = "",
    metrics: dict[str, Any] | None = None,
    experiment_dir: str | Path | None = None,
    workflow: str = "custom_script",
    table_filename: str = "results_summary.md",
) -> dict[str, Any]:
    """Write ``headline.json`` and ``artifacts/results_summary.md`` so ``build_results_report`` renders rich reports & decks.

    Resolves the active experiment directory automatically via ``O5_EXPERIMENT_DIR`` or ``cwd``.
    Accepts either ``header`` or ``headers`` keys inside each entry of ``tables``.
    """
    base = Path(experiment_dir or os.environ.get("O5_EXPERIMENT_DIR") or Path.cwd()).resolve()
    exp_dir = base.parent if base.name == "artifacts" else base
    art_dir = exp_dir / "artifacts"
    art_dir.mkdir(parents=True, exist_ok=True)

    nums = _normalize_numbers(numbers)
    steps_str = "; ".join(str(s).strip() for s in next_steps if str(s).strip()) if isinstance(next_steps, (list, tuple)) else str(next_steps or "")
    hl_list = [str(h).strip() for h in (highlights or []) if str(h).strip()][:8]

    hl_path = exp_dir / "headline.json"
    hl_payload: dict[str, Any] = {
        "title": str(title or "Custom Experiment Study"),
        "finding": str(finding or "").strip(),
        "numbers": nums,
        "next_steps": steps_str,
        "workflow": str(workflow or "custom_script"),
    }
    if str(summary or "").strip():
        hl_payload["summary"] = str(summary).strip()
    if hl_list:
        hl_payload["highlights"] = hl_list
    hl_path.write_text(json.dumps(hl_payload, indent=2), encoding="utf-8")

    built_tables = list(tables or [])
    if not built_tables and metrics and isinstance(metrics, dict):
        rows = [[str(k), _format_num_cell(v)] for k, v in metrics.items() if isinstance(v, (int, float, str, bool))][:16]
        if rows:
            built_tables.append({"title": "Summary Metrics", "header": ["Metric", "Value"], "rows": rows})

    md_path = None
    written_tables = 0
    skipped_tables = 0
    if built_tables:
        sections: list[str] = []
        for tbl in built_tables:
            t_title = str(tbl.get("title") or "").strip() if isinstance(tbl, dict) else ""
            header, rows = _extract_header_and_rows(tbl)
            if not header or not rows:
                skipped_tables += 1
                continue
            lines = ([f"### {t_title}", ""] if t_title else [])
            lines.append("| " + " | ".join(header) + " |")
            lines.append("|" + "|".join(" --- " for _ in header) + "|")
            for row in rows:
                lines.append("| " + " | ".join(_format_num_cell(c) for c in row) + " |")
            sections.append("\n".join(lines))
        if sections:
            written_tables = len(sections)
            md_path = art_dir / table_filename
            md_path.write_text("\n\n".join(sections) + "\n", encoding="utf-8")

    metrics_path = None
    if metrics is not None:
        metrics_path = art_dir / "results_metrics.json"
        metrics_path.write_text(json.dumps(metrics, indent=2, default=str), encoding="utf-8")

    res: dict[str, Any] = {
        "ok": True,
        "headline": str(hl_path),
        "summary_md": str(md_path) if md_path else None,
        "metrics_json": str(metrics_path) if metrics_path else None,
        "tables": written_tables,
        "numbers": len(nums),
    }
    if skipped_tables:
        res["skipped_tables"] = skipped_tables
    return res


__all__ = ["publish_results"]
