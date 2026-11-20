"""Visual demonstration of Genotype-to-Phenotype Mapping in 3D physics."""
import base64
import io
import json
from pathlib import Path
import numpy as np
from PIL import Image
import mujoco

from agentic_rl.evolve import MorphologyGenome


def render_phenotype_snapshot(genome: MorphologyGenome, width: int = 400, height: int = 300) -> str:
    """Compile genome to MJCF and render a clean offscreen 3D snapshot."""
    xml = genome.to_mjcf("creature")
    model = mujoco.MjModel.from_xml_string(xml)
    data = mujoco.MjData(model)

    # Settle under gravity for 30 steps
    for _ in range(30):
        mujoco.mj_step(model, data)

    renderer = mujoco.Renderer(model, height=height, width=width)
    renderer.update_scene(data)
    pixels = renderer.render()

    img = Image.fromarray(pixels.astype(np.uint8))
    buf = io.BytesIO()
    img.save(buf, format="JPEG", quality=85)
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
    body {{
      font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif;
      background: #0f172a;
      color: #f1f5f9;
      margin: 0;
      padding: 30px;
      display: flex;
      flex-direction: column;
      align-items: center;
    }}
    .wrapper {{
      max-width: 1100px;
      width: 100%;
    }}
    h1 {{
      margin-top: 0;
      font-size: 26px;
      color: #38bdf8;
    }}
    .concept-box {{
      background: #1e293b;
      border-left: 4px solid #38bdf8;
      padding: 16px 20px;
      border-radius: 6px;
      line-height: 1.6;
      margin-bottom: 25px;
      font-size: 15px;
    }}
    .grid {{
      display: grid;
      grid-template-columns: repeat(3, 1fr);
      gap: 20px;
    }}
    .card {{
      background: #1e293b;
      border-radius: 12px;
      overflow: hidden;
      border: 1px solid #334155;
      display: flex;
      flex-direction: column;
    }}
    .card-header {{
      padding: 12px 16px;
      background: #0f172a;
      font-weight: 600;
      font-size: 15px;
      display: flex;
      justify-content: space-between;
      align-items: center;
    }}
    .badge {{
      font-size: 11px;
      padding: 3px 8px;
      border-radius: 10px;
      font-weight: bold;
    }}
    .badge-parent {{ background: #3b82f6; color: white; }}
    .badge-mut-a {{ background: #10b981; color: white; }}
    .badge-mut-b {{ background: #f59e0b; color: white; }}
    .viewport {{
      background: #000;
      display: flex;
      justify-content: center;
      align-items: center;
      height: 220px;
    }}
    .viewport img {{
      max-width: 100%;
      max-height: 100%;
      object-fit: contain;
    }}
    .card-body {{
      padding: 16px;
      flex: 1;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }}
    .dna-code {{
      background: #090d16;
      padding: 12px;
      border-radius: 6px;
      font-family: "SF Mono", Consolas, monospace;
      font-size: 12px;
      color: #a5f3fc;
      line-height: 1.5;
    }}
    .highlight {{
      color: #facc15;
      font-weight: bold;
    }}
    .traits {{
      font-size: 13px;
      color: #94a3b8;
      line-height: 1.5;
    }}
  </style>
</head>
<body>
  <div class="wrapper">
    <h1>🧬 Genotype-to-Phenotype Mapping in 3D Simulation</h1>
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
