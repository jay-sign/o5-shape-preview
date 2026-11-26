"""Visual demonstration of Genotype-to-Phenotype Mapping in 3D physics."""
import base64
import io
import json
from pathlib import Path
import numpy as np
from PIL import Image
import mujoco

from agentforge.evolve import MorphologyGenome


_STAGE = ('<asset><texture type="skybox" builtin="gradient" rgb1="0.93 0.91 0.86" rgb2="0.80 0.77 0.70" width="128" height="128"/></asset>'
          '<visual><headlight ambient="0.55 0.55 0.55" diffuse="0.55 0.55 0.55" specular="0.05 0.05 0.05"/><global azimuth="125" elevation="-18"/></visual>')


def render_phenotype_snapshot(genome: MorphologyGenome, width: int = 400, height: int = 300) -> str:
    """Compile genome to MJCF and render a clean offscreen 3D snapshot: warm studio sky, light floor, the body framed close."""
    xml = genome.to_mjcf("creature").replace("</mujoco>", _STAGE + "</mujoco>")
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)

    # Colour the body in the lab's palette: steel-blue trunk, terracotta limbs, pale warm floor
    for gid in range(model.ngeom):
        body = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_BODY, int(model.geom_bodyid[gid]))
        if model.geom_type[gid] == mujoco.mjtGeom.mjGEOM_PLANE:
            model.geom_rgba[gid] = (0.95, 0.92, 0.85, 1.0)
        elif body == "torso":
            model.geom_rgba[gid] = (0.44, 0.54, 0.66, 1.0)
        else:
            model.geom_rgba[gid] = (0.80, 0.40, 0.28, 1.0)

    # Settle under gravity for 30 steps
    for _ in range(150):
        mujoco.mj_step(model, data)

    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    torso = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, "torso")
    cam.lookat[:] = data.xpos[torso] - np.array([0.0, 0.0, 0.18])
    cam.distance, cam.azimuth, cam.elevation = 1.9, 125, -18

    renderer = mujoco.Renderer(model, height=height, width=width)
    renderer.update_scene(data, camera=cam)
    pixels = renderer.render()

    img = Image.fromarray(pixels.astype(np.uint8))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=88)
    return "data:image/jpeg;base64," + base64.b64encode(buf.getvalue()).decode("ascii")


def main():
    output = Path(__file__).resolve().parents[1] / "outputs"
    output.mkdir(parents=True, exist_ok=True)

    # 1. Parent Genotype (Biped Hopper)
    parent_genome = MorphologyGenome(
        trunk_length=0.45,
        trunk_radius=0.10,
        num_limbs=2,
        limb_length_1=0.25,
        limb_length_2=0.25,
        limb_radius=0.035,
        joint_range=1.0,
        gear=20.0,
    )

    # 2. Mutation A: Gene Nudge (Legs lengthen from 0.25m -> 0.45m)
    mutant_a_genome = MorphologyGenome(
        trunk_length=0.45,
        trunk_radius=0.10,
        num_limbs=2,
        limb_length_1=0.45,  # Mutated!
        limb_length_2=0.40,  # Mutated!
        limb_radius=0.04,
        joint_range=1.2,
        gear=25.0,
    )

    # 3. Mutation B: Topological Duplication (Limb count mutates from 2 -> 4 legs)
    mutant_b_genome = MorphologyGenome(
        trunk_length=0.75,   # Torso elongated to accommodate 4 legs
        trunk_radius=0.11,
        num_limbs=4,        # Mutated topology!
        limb_length_1=0.32,
        limb_length_2=0.30,
        limb_radius=0.035,
        joint_range=1.0,
        gear=30.0,
    )

    print("Compiling Genotypes to Physical 3D Phenotypes and rendering via MuJoCo...")
    img_parent = render_phenotype_snapshot(parent_genome)
    img_mutant_a = render_phenotype_snapshot(mutant_a_genome)
    img_mutant_b = render_phenotype_snapshot(mutant_b_genome)

    # Build an interactive educational HTML page
    html = f"""<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="utf-8"/>
  <title>Genotype-to-Phenotype Mapping Demo</title>
  <style>
    :root {{ color-scheme: light dark; --serif: "Source Serif 4","Iowan Old Style",Georgia,serif; --sans: "IBM Plex Sans",system-ui,-apple-system,"Segoe UI",sans-serif; --mono: "IBM Plex Mono",ui-monospace,"SF Mono",Menlo,monospace;
      --bg:#f4f1e8; --panel:#fbf9f3; --line:#ddd7c7; --ink:#1c1b18; --on-ink:#fbf9f3; --muted:#5c584d; --faint:#8e897a; --acc:#b4452a; --acc-soft:rgba(180,69,42,.1); --blue:#4a6a8a; --stage:#e9e4d6; --code:#f1ede1; }}
    @media (prefers-color-scheme: dark) {{ :root {{ --bg:#111316; --panel:#181b1f; --line:#2a2e34; --ink:#ebe8df; --on-ink:#14161a; --muted:#a9a597; --faint:#787569; --acc:#e47a52; --acc-soft:rgba(228,122,82,.14); --blue:#7fa5ca; --stage:#0e1013; --code:#14171b; }} }}
    * {{ box-sizing: border-box; }}
    body {{ font: 15px/1.55 var(--sans); background: var(--bg); color: var(--ink); margin: 0; padding: 48px 28px; display: flex; flex-direction: column; align-items: center; }}
    .wrapper {{ max-width: 1100px; width: 100%; }}
    h1 {{ margin: 0 0 18px; font: 600 clamp(26px,4vw,38px)/1.12 var(--serif); letter-spacing: -.01em; }}
    .concept-box {{ background: var(--panel); border: 1px solid var(--line); border-left: 3px solid var(--acc); padding: 16px 20px; border-radius: 8px; line-height: 1.6; margin-bottom: 26px; font-size: 15px; color: var(--muted); }}
    .concept-box b {{ color: var(--ink); }}
    .grid {{ display: grid; grid-template-columns: repeat(auto-fit, minmax(300px, 1fr)); gap: 18px; }}
    .card {{ background: var(--panel); border-radius: 10px; overflow: hidden; border: 1px solid var(--line); display: flex; flex-direction: column; }}
    .card-header {{ padding: 13px 18px; border-bottom: 1px solid var(--line); font: 600 17px var(--serif); display: flex; justify-content: space-between; align-items: center; gap: 10px; }}
    .badge {{ font: 10.5px var(--mono); letter-spacing: .06em; text-transform: uppercase; padding: 4px 8px; border-radius: 4px; border: 1px solid var(--line); color: var(--muted); white-space: nowrap; }}
    .badge-parent {{ border-color: var(--blue); color: var(--blue); }}
    .badge-mut-a {{ border-color: var(--acc); color: var(--acc); }}
    .badge-mut-b {{ background: var(--ink); border-color: var(--ink); color: var(--on-ink); }}
    .viewport {{ background: var(--stage); display: flex; justify-content: center; align-items: center; height: 220px; }}
    .viewport img {{ max-width: 100%; max-height: 100%; object-fit: contain; }}
    .card-body {{ padding: 16px 18px 18px; flex: 1; display: flex; flex-direction: column; gap: 14px; }}
    .dna-code {{ background: var(--code); border: 1px solid var(--line); padding: 12px 14px; border-radius: 6px; font: 12px/1.7 var(--mono); color: var(--muted); }}
    .dna-code b {{ color: var(--ink); font-weight: 600; }}
    .highlight {{ color: var(--acc); font-weight: 600; }}
    .traits {{ font-size: 13.5px; color: var(--muted); line-height: 1.55; }}
    .traits b {{ color: var(--ink); }}
  </style>
</head>
<body>
  <div class="wrapper">
    <h1>Genotype to phenotype: how a vector of numbers becomes a body</h1>
    <div class="concept-box">
      <b>How it works:</b> The algorithm never touches 3D meshes or raw vertices. Instead, evolution mutates a <b>vector of numbers (the Genotype)</b>. A deterministic compiler translates this vector into a physical 3D creature with masses, joints, and actuators (the <b>Phenotype</b>), which is then simulated in MuJoCo physics.
    </div>

    <div class="grid">
      <!-- Card 1: Parent -->
      <div class="card">
        <div class="card-header">
          <span>Parent (Ancestor)</span>
          <span class="badge badge-parent">Genotype 0</span>
        </div>
        <div class="viewport">
          <img src="{img_parent}" alt="Parent Phenotype"/>
        </div>
        <div class="card-body">
          <div class="dna-code">
            // Genotype Vector (DNA)<br/>
            trunk_length: <b>0.45m</b><br/>
            num_limbs: <b>2 (Biped)</b><br/>
            limb_length_1: <b>0.25m</b><br/>
            limb_length_2: <b>0.25m</b><br/>
            gear_torque: <b>20.0 Nm</b>
          </div>
          <div class="traits">
            <b>Physical Outcome:</b> Compact 2-legged biped. Fast strides but prone to tipping over forward.
          </div>
        </div>
      </div>

      <!-- Card 2: Mutation A -->
      <div class="card">
        <div class="card-header">
          <span>Mutation A: Gene Nudge</span>
          <span class="badge badge-mut-a">Mutated Legs</span>
        </div>
        <div class="viewport">
          <img src="{img_mutant_a}" alt="Mutation A Phenotype"/>
        </div>
        <div class="card-body">
          <div class="dna-code">
            // Genotype Vector (DNA)<br/>
            trunk_length: 0.45m<br/>
            num_limbs: 2 (Biped)<br/>
            limb_length_1: <span class="highlight">0.45m (+80%)</span><br/>
            limb_length_2: <span class="highlight">0.40m (+60%)</span><br/>
            gear_torque: <span class="highlight">25.0 Nm</span>
          </div>
          <div class="traits">
            <b>Physical Outcome:</b> Long-legged stilt walker. Single gene change proportionally elongated both legs with bilateral symmetry.
          </div>
        </div>
      </div>

      <!-- Card 3: Mutation B -->
      <div class="card">
        <div class="card-header">
          <span>Mutation B: Topology Shift</span>
          <span class="badge badge-mut-b">Quadruped Sprout</span>
        </div>
        <div class="viewport">
          <img src="{img_mutant_b}" alt="Mutation B Phenotype"/>
        </div>
        <div class="card-body">
          <div class="dna-code">
            // Genotype Vector (DNA)<br/>
            trunk_length: <span class="highlight">0.75m (+66%)</span><br/>
            num_limbs: <span class="highlight">4 (Quadruped)</span><br/>
            limb_length_1: 0.32m<br/>
            limb_length_2: 0.30m<br/>
            gear_torque: <span class="highlight">30.0 Nm</span>
          </div>
          <div class="traits">
            <b>Physical Outcome:</b> Discrete limb duplication! Sprouted 2 additional legs along an elongated torso, creating a stable 4-legged quadruped.
          </div>
        </div>
      </div>
    </div>
  </div>
</body>
</html>"""

    demo_file = output / "genotype_to_phenotype_demo.html"
    demo_file.write_text(html, encoding="utf-8")
    print(f"Genotype-to-Phenotype demo generated at:\n  {demo_file}")


if __name__ == "__main__":
    main()
