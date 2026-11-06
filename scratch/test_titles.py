import json
import re
from pathlib import Path

p = Path(r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview\projects")

prefixes = [
    "comprehensive 3d world & environment design document:",
    "comprehensive design plan:",
    "environment design specification:",
    "environment design plan:",
    "3d environment design document:",
    "production environment design document:",
    "master environment design document:",
    "production design document:",
    "3d environment concept design document:",
    "3d environment concept design:",
    "3d environment design:",
    "complete environment design:",
    "environment concept design:",
    "environment design document:",
    "environmental design specification:",
    "design plan:",
    "design specification:",
    "concept design:",
]

def clean_title(raw: str) -> str:
    t = raw.strip().lstrip("#").strip()
    t_lower = t.lower()
    for pref in prefixes:
        if t_lower.startswith(pref):
            t = t[len(pref):].strip()
            break
    t = t.strip("\"'*")
    if ":" in t:
        parts = t.split(":", 1)
        if len(parts[1].strip()) >= 3:
            t = parts[1].strip()
    return t.strip()

for d in sorted(p.iterdir()):
    if not d.is_dir():
        continue
    design_file = d / "design" / "design.md"
    if not design_file.is_file():
        design_file = d / "design.md"
    title = None
    if design_file.is_file():
        lines = design_file.read_text(encoding="utf-8", errors="replace").splitlines()
        for l in lines:
            if l.startswith("# "):
                title = clean_title(l)
                break
    pj = d / "project.json"
    curr_name = ""
    if pj.is_file():
        curr_name = json.loads(pj.read_text(encoding="utf-8")).get("name", "")
    print(f"{d.name[:32]:32} | extracted: {str(title)[:35]:35} | current: {curr_name[:35]}")
