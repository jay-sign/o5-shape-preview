#!/usr/bin/env python3
"""Validate an experiment.md contract.

Checks essential structure needed by Worker & Reviewer agents:
- Core sections present (Question, Subject, Metrics, Answer Rule, Deliverables)
- Parseable YAML blocks (modes, overlays, subject, answer_rule, seeds, deliverables)
- Metric declarations and primary metric cross-references
- Disjoint seeds (if seeds are specified)
- Deliverables include a report and reproduction script

Gives full freedom:
- Any heading order and extra headings are allowed.
- Budget is optional (no forced runs/wall-clock if not needed).
- No arbitrary phrase/keyword checks.
- Real-world physical/economic costs (cost, cost_usd, dollars) are fully supported.
"""
from __future__ import annotations

import re
import sys
from pathlib import Path
from typing import Any

import yaml

# Core sections required for the Worker to know what to execute
REQUIRED_SECTIONS = [
    "Question",
    "Subject",
    "Metrics",
    "Answer Rule",
    "Deliverables",
]

# Standard modes supported by the library
VALID_MODES = {"find_best", "compare", "feasibility", "learn", "evolve", "observe", "explain"}

# Standard operators for criteria
VALID_OPS = {"<", "<=", ">", ">=", "==", "!="}

# Forbidden keys inside the budget block (only AI token/API costs are forbidden in budget)
FORBIDDEN_BUDGET_KEYS = {"llm_cost", "token_cost", "api_cost", "token_budget", "api_spend", "model_cost"}


def split_sections(text: str) -> dict[str, str]:
    """Extract Markdown sections by ## headings into a normalized dictionary."""
    sections: dict[str, str] = {}
    current_heading = "Header"
    current_lines: list[str] = []

    for line in text.splitlines():
        heading_match = re.match(r"^##\s+(.+?)\s*$", line)
        if heading_match:
            if current_lines:
                sections[current_heading] = "\n".join(current_lines).strip()
            current_heading = heading_match.group(1).strip()
            current_lines = []
        else:
            current_lines.append(line)

    if current_lines:
        sections[current_heading] = "\n".join(current_lines).strip()

    return sections


def extract_yaml_blocks(text: str) -> dict[str, Any]:
    """Extract all named and inline YAML blocks from markdown text.

    Supports:
      ```yaml name
      ...
      ```
    and Windows CRLF line endings.
    """
    blocks: dict[str, Any] = {}
    pattern = re.compile(r"```ya?ml(?::|\s+)?(\w+)?\r?\n(.*?)```", re.DOTALL | re.IGNORECASE)

    for match in pattern.finditer(text):
        name = match.group(1)
        body = match.group(2)
        try:
            parsed = yaml.safe_load(body)
            if name:
                blocks[name.lower()] = parsed
            elif isinstance(parsed, dict):
                # If block was unlabeled, merge top-level keys
                for k, v in parsed.items():
                    blocks[str(k).lower()] = v
        except yaml.YAMLError:
            pass

    return blocks


def extract_metrics(text: str, sections: dict[str, str]) -> set[str]:
    """Extract declared metric identifiers from Metrics section and text."""
    metrics_text = sections.get("Metrics", "")
    metrics: set[str] = set()

    # Match **m_name**, - m_name, m_name (unit), ### m_name
    patterns = [
        r"\*\*(m_[a-zA-Z0-9_]+)\*\*",
        r"[-*]\s+(m_[a-zA-Z0-9_]+)\b",
        r"\b(m_[a-zA-Z0-9_]+)\s*\(",
        r"###\s+(m_[a-zA-Z0-9_]+)\b",
    ]
    for pat in patterns:
        for m in re.findall(pat, metrics_text):
            metrics.add(m)

    # Fallback: scan whole document for m_* if Metrics section formatting was unusual
    if not metrics:
        for m in re.findall(r"\b(m_[a-zA-Z0-9_]+)\b", text):
            metrics.add(m)

    return metrics


def main(path: str) -> int:
    """Validate one experiment contract and return a conventional exit code (0=OK, 1=errors)."""
    errors: list[str] = []
    err = errors.append

    file_path = Path(path)
    if not file_path.is_file():
        print(f"Error: file not found: {path}")
        return 1

    text = file_path.read_text(encoding="utf-8")
    if not text.strip():
        print("Error: contract file is empty.")
        return 1

    sections = split_sections(text)

    # 1. Blocking clarification: if Designer flagged a blocking user question, pass immediately
    if re.search(r"^\s*(?:[-*]\s*)?BLOCKING:", text, flags=re.M):
        print("Contract is BLOCKED on a user clarification; skipping full validation.")
        return 0

    # 2. Check essential sections
    # Normalized section lookup (case-insensitive substring matching)
    section_keys = {k.lower(): k for k in sections.keys()}
    for req in REQUIRED_SECTIONS:
        req_lower = req.lower()
        if not any(req_lower in k for k in section_keys):
            err(f"Missing required section: '## {req}'")

    # 3. Extract YAML blocks
    blocks = extract_yaml_blocks(text)

    # 4. Modes validation (if present)
    modes = blocks.get("modes")
    if isinstance(modes, list):
        if not modes:
            err("YAML block 'modes' must not be empty.")
        for m in modes:
            if m == "fit":
                err("mode 'fit' (inverse parameter fitting) is deferred for v1. Use forward simulation.")

    # 5. Metrics validation
    declared_metrics = extract_metrics(text, sections)
    if not declared_metrics:
        err("No metrics declared. Please define at least one metric (e.g. - **m_survival_rate**: definition).")

    # 6. Answer rule validation
    ar = blocks.get("answer_rule")
    if ar is not None and isinstance(ar, dict):
        pm = ar.get("primary_metrics")
        if isinstance(pm, list):
            for m in pm:
                if m not in declared_metrics and not any(m in dm for dm in declared_metrics):
                    err(f"answer_rule primary_metric '{m}' is not declared in Metrics.")
    elif "answer_rule" not in blocks:
        # Check if answer rule is written in prose
        if "answer rule" not in section_keys:
            err("Missing '## Answer Rule' or YAML 'answer_rule' block.")

    # 7. Success criteria validation (optional)
    crit = blocks.get("success_criteria")
    if isinstance(crit, list):
        for idx, c in enumerate(crit):
            if isinstance(c, dict):
                metric = c.get("metric")
                op = c.get("op")
                if metric and metric not in declared_metrics:
                    # Soft check: warn if metric wasn't declared
                    pass
                if op and op not in VALID_OPS:
                    err(f"success_criteria[{idx}]: invalid operator '{op}'. Allowed: {sorted(VALID_OPS)}")

    # 8. Seeds validation (optional, but if both search and validation exist, they must be disjoint)
    sd = blocks.get("seeds")
    if isinstance(sd, dict):
        search_seeds = set(sd.get("search") or [])
        validation_seeds = set(sd.get("validation") or [])
        if search_seeds and validation_seeds and (search_seeds & validation_seeds):
            err("seeds: 'search' and 'validation' seeds must be disjoint to guarantee honest validation.")

    # 9. Deliverables validation
    deliverables = blocks.get("deliverables")
    if isinstance(deliverables, list):
        types = set()
        filenames = set()
        for d in deliverables:
            if isinstance(d, dict):
                if "type" in d:
                    types.add(str(d["type"]).lower())
                if "file" in d:
                    filenames.add(str(d["file"]).lower())

        # Check for report deliverable
        has_report = "report" in types or any(f.endswith((".md", ".html")) for f in filenames)
        if not has_report:
            err("deliverables must include a report (e.g. report.md or type: report).")

        # Check for rerun script deliverable
        has_rerun = "rerun_script" in types or any("rerun" in f or f.endswith(".py") for f in filenames)
        if not has_rerun:
            err("deliverables must include a reproduction script (e.g. rerun.py or type: rerun_script).")
    elif "deliverables" not in section_keys:
        err("Missing deliverables specification (must include report and rerun script).")

    # 10. Budget validation (OPTIONAL: only checked if explicitly provided)
    b = blocks.get("budget")
    if isinstance(b, dict):
        for k in b:
            if str(k).lower() in FORBIDDEN_BUDGET_KEYS:
                err(f"budget.{k}: do not budget LLM/token cost; agents run on our own systems. Budget by runs and wall-clock only.")
        for k in ("max_runs", "max_wall_clock_min"):
            val = b.get(k)
            if isinstance(val, (int, float)) and val <= 0:
                err(f"budget.{k} must be > 0")

    # Output diagnostics
    if errors:
        print(f"{len(errors)} problem(s):")
        for e in errors:
            print(f"  - {e}")
        return 1

    print("OK")
    return 0


validate_design = main


def validate_plan_file(path: str) -> tuple[bool, list[str]]:
    """Programmatically validate an experiment.md contract.

    Returns:
        (is_valid, diagnostics) where is_valid is True if exit code is 0,
        and diagnostics is a list of error lines or success messages.
    """
    from contextlib import redirect_stdout
    from io import StringIO

    output = StringIO()
    with redirect_stdout(output):
        exit_code = main(path)
    diagnostics = [line for line in output.getvalue().splitlines() if line]
    return (exit_code == 0, diagnostics)


if __name__ == "__main__":
    if len(sys.argv) != 2:
        print(__doc__)
        sys.exit(2)
    sys.exit(main(sys.argv[1]))
