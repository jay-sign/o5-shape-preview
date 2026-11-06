import os
import sys
import shutil
import json
import hashlib
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

# Setup paths
APP_DIR = Path(r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview")
TARGET_PROJECTS_DIR = APP_DIR / "projects"
TARGET_PROJECTS_DIR.mkdir(parents=True, exist_ok=True)

SOURCES = [
    (Path(r"C:\Users\91907\AppData\Roaming\o5-shape-speedrun\o5-shape-data\projects"), "speedrun"),
    (Path(r"C:\Users\91907\AppData\Roaming\o5-shape\o5-shape-data\projects"), "old")
]

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while chunk := f.read(65536):
            h.update(chunk)
    return h.hexdigest()

def find_primary_blend(project_dir: Path):
    # Check root
    for f in sorted(project_dir.glob("*.blend")):
        if not f.name.endswith(".blend1"):
            return f
    # Check chats/001 first, then other chats
    chats_dir = project_dir / "chats"
    if chats_dir.is_dir():
        c001 = chats_dir / "001"
        if c001.is_dir():
            for f in sorted(c001.glob("*.blend")):
                if not f.name.endswith(".blend1"):
                    return f
        for c in sorted(chats_dir.iterdir(), key=lambda d: d.name):
            if c.is_dir():
                for f in sorted(c.glob("*.blend")):
                    if not f.name.endswith(".blend1"):
                        return f
    return None

def extract_project_name(project_dir: Path, slug: str, prompt: str) -> str:
    pj = project_dir / "project.json"
    if pj.is_file():
        try:
            data = json.loads(pj.read_text(encoding="utf-8", errors="replace"))
            name = data.get("name")
            if name and name != slug and name != prompt and len(name.split()) <= 6:
                return name
        except Exception:
            pass
    # Try design.md
    for cand in [project_dir / "design.md", project_dir / "design" / "design.md", *(project_dir / "chats").glob("*/design.md")]:
        if cand.is_file():
            try:
                for line in cand.read_text(encoding="utf-8", errors="replace").splitlines():
                    line = line.strip()
                    if line.startswith("#"):
                        title = line.lstrip("#").strip()
                        if ":" in title:
                            title = title.split(":", 1)[1].strip()
                        if title and len(title) > 3 and len(title.split()) <= 6:
                            return title
            except Exception:
                pass
    # Fallback to prettified slug or prompt
    base = prompt if prompt else slug.split("__")[0].replace("_", " ")
    return " ".join(base.split()[:5]).title()

def migrate():
    migrated_count = 0
    errors = []
    results = []

    seen_slugs = set()

    for base_dir, source_label in SOURCES:
        if not base_dir.is_dir():
            continue
        for p_dir in sorted(base_dir.iterdir(), key=lambda p: p.name):
            if not p_dir.is_dir() or p_dir.name.startswith("."):
                continue
            slug = p_dir.name
            if slug in seen_slugs:
                continue

            src_blend = find_primary_blend(p_dir)
            if not src_blend:
                continue

            seen_slugs.add(slug)
            dest_dir = TARGET_PROJECTS_DIR / slug
            dest_dir.mkdir(parents=True, exist_ok=True)

            print(f"\n[{source_label}] Migrating: {slug}")
            src_hash = sha256_file(src_blend)
            src_size = src_blend.stat().st_size
            print(f"  Source blend: {src_blend.name} ({src_size:,} bytes, sha256: {src_hash[:12]}...)")

            # 1. Copy .blend to source/world.blend AND scene.blend verbatim
            source_folder = dest_dir / "source"
            source_folder.mkdir(parents=True, exist_ok=True)
            dst_world_blend = source_folder / "world.blend"
            dst_scene_blend = dest_dir / "scene.blend"

            shutil.copy2(src_blend, dst_world_blend)
            shutil.copy2(src_blend, dst_scene_blend)

            # Assert identical hashes
            h1 = sha256_file(dst_world_blend)
            h2 = sha256_file(dst_scene_blend)
            if h1 != src_hash or h2 != src_hash:
                raise RuntimeError(f"Hash mismatch on copying .blend for {slug}!")
            print("  Verified: .blend copied byte-for-byte with 100% exact SHA256 integrity.")

            # 2. Extract metadata & prompt
            chat001 = p_dir / "chats" / "001"
            chat_data = {}
            prompt = ""
            created_ts = p_dir.stat().st_ctime
            if chat001.is_dir() and (chat001 / "chat.json").is_file():
                try:
                    chat_data = json.loads((chat001 / "chat.json").read_text(encoding="utf-8", errors="replace"))
                    prompt = chat_data.get("prompt") or ""
                    if chat_data.get("created"):
                        created_ts = float(chat_data["created"])
                except Exception:
                    pass

            world_name = extract_project_name(p_dir, slug, prompt)

            # 3. Write modern project.json (o5-shape-preview-project manifest)
            iso_created = datetime.fromtimestamp(created_ts, timezone.utc).isoformat()
            project_manifest = {
                "kind": "o5-shape-preview-project",
                "format_version": 1,
                "id": f"project_{uuid4().hex}",
                "name": world_name,
                "created_at": iso_created,
                "created": created_ts,
                "slug": slug,
                "prompt": prompt or world_name
            }
            (dest_dir / "project.json").write_text(json.dumps(project_manifest, indent=2), encoding="utf-8")

            # 4. Copy design contract if present
            dst_design_dir = dest_dir / "design"
            dst_design_dir.mkdir(parents=True, exist_ok=True)
            src_design = p_dir / "design" / "design.md"
            if not src_design.is_file():
                src_design = chat001 / "design.md" if chat001.is_dir() else None
            if src_design and src_design.is_file():
                shutil.copy2(src_design, dst_design_dir / "design.md")
                shutil.copy2(src_design, dest_dir / "design.md")

            # 5. Build native experiments/exp_001
            exp_dir = dest_dir / "experiments" / "exp_001"
            exp_dir.mkdir(parents=True, exist_ok=True)
            artifacts_dir = exp_dir / "artifacts"
            overlays_dir = exp_dir / "overlays"
            artifacts_dir.mkdir(parents=True, exist_ok=True)
            overlays_dir.mkdir(parents=True, exist_ok=True)

            # Overlays: scene.blend
            shutil.copy2(src_blend, overlays_dir / "scene.blend")

            # Experiment contract
            contract_dst = exp_dir / "experiment.md"
            if src_design and src_design.is_file():
                shutil.copy2(src_design, contract_dst)
            else:
                contract_dst.write_text(f"# Experiment: {world_name}\n\n{prompt}\n", encoding="utf-8")

            # Copy all media deliverables (renders, images, scripts) into artifacts
            if chat001.is_dir():
                for item in chat001.iterdir():
                    if item.is_file() and item.suffix.lower() in (".png", ".jpg", ".jpeg", ".webp", ".mp4", ".py", ".csv", ".jsonl"):
                        shutil.copy2(item, artifacts_dir / item.name)

            # Copy simulation script if present
            for cand_script in [chat001 / "scene.py", chat001 / "render_check.py"]:
                if cand_script and cand_script.is_file():
                    shutil.copy2(cand_script, exp_dir / "simulation.py")
                    break

            # Answer JSON & Review
            (exp_dir / "review.md").write_text(
                f"# Review Audit\n**Verdict:** PASS\n**Round:** 1\n\n## Summary\nMigrated from original complete 3D generation.\n",
                encoding="utf-8"
            )
            (exp_dir / "answer.json").write_text(
                json.dumps({
                    "status": "complete",
                    "migrated": True,
                    "chat_id": "001",
                    "created": created_ts,
                    "prompt": prompt or world_name
                }, indent=2),
                encoding="utf-8"
            )

            # 6. For backward-compatibility with UI/ProjectStore, maintain clean chats/001 with ONLY complete run
            chats_clean_dir = dest_dir / "chats" / "001"
            chats_clean_dir.mkdir(parents=True, exist_ok=True)
            shutil.copy2(src_blend, chats_clean_dir / "scene.blend")
            clean_chat_json = {
                "chat_id": "001",
                "prompt": prompt or world_name,
                "status": "complete",
                "created": created_ts,
                "has_blend": True,
                "blend_path": str(dest_dir / "scene.blend"),
                "has_scene": True,
                "log": chat_data.get("log") or []
            }
            (chats_clean_dir / "chat.json").write_text(json.dumps(clean_chat_json, indent=2), encoding="utf-8")
            if (chat001 / "render_hero.png").is_file():
                shutil.copy2(chat001 / "render_hero.png", chats_clean_dir / "render_hero.png")

            # NO 002 or 003 GHOST CHATS CREATED!
            migrated_count += 1
            results.append({
                "slug": slug,
                "name": world_name,
                "blend_size": src_size,
                "sha256": src_hash
            })

    print(f"\n==========================================")
    print(f"MIGRATION COMPLETE: {migrated_count} projects safely migrated to {TARGET_PROJECTS_DIR}")
    print(f"==========================================")
    return results

if __name__ == "__main__":
    res = migrate()
