"""CLI runner for blend_to_mujoco."""
import json
import sys
from pathlib import Path

if __name__ == "__main__":
    if len(sys.argv) > 1 and sys.argv[1].endswith(".json"):
        cfg_path = Path(sys.argv[1])
        if cfg_path.is_file():
            from .converter import BlendToMuJoCo
            cfg = json.loads(cfg_path.read_text(encoding="utf-8"))
            c = BlendToMuJoCo(
                cfg["blend_path"],
                cfg["out_dir"],
                quality=cfg.get("quality", "balanced"),
                dynamic=cfg.get("dynamic", ()),
                terrain=cfg.get("terrain", "auto"),
                validate=cfg.get("validate", True),
                cache=cfg.get("cache", True),
                verbose=cfg.get("verbose", True),
                xml_name=cfg.get("xml_name", "scene.xml"),
                metadata_dir=cfg.get("metadata_dir"),
            )
            try:
                c.convert(in_subprocess=False)
            except Exception as exc:
                import traceback
                traceback.print_exc()
                from .converter import ERROR_PREFIX
                print(ERROR_PREFIX + json.dumps({"type": type(exc).__name__, "message": str(exc)[:600],
                                                 "stage": getattr(exc, "stage", "")}), flush=True)
                sys.exit(1)
            sys.exit(0)
    sys.exit(1)
