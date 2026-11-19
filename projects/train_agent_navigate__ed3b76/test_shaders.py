import sys
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))

import bpy
import shape_tools as st

st.reset()

def create_stratified_rock_material():
    mat = bpy.data.materials.new(name="mat_stratified_rock")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()

    output = nodes.new(type="ShaderNodeOutputMaterial")
    bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    bsdf.location = (600, 0)
    output.location = (850, 0)
    links.new(bsdf.outputs["BSDF"], output.inputs["Surface"])

    # Geometry world position & normal
    geom = nodes.new(type="ShaderNodeNewGeometry")
    geom.location = (-900, 100)

    # Bedding vector projection: P_strata = -0.07111*X - 0.19537*Y + 0.97815*Z
    # We can do this using Vector Math or Mapping node
    # A Mapping node with rotation or Vector Math Dot Product with (-0.07111, -0.19537, 0.97815)
    dot = nodes.new(type="ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    dot.location = (-650, 100)
    dot.inputs[1].default_value = (-0.07111, -0.19537, 0.97815)
    links.new(geom.outputs["Position"], dot.inputs[0])

    # Separate strata scalar
    # Macro-bands wave texture
    wave_macro = nodes.new(type="ShaderNodeTexWave")
    wave_macro.wave_type = "BANDS"
    wave_macro.bands_direction = "X"
    wave_macro.location = (-400, 200)
    wave_macro.inputs["Scale"].default_value = 0.4  # ~2.5m wavelength
    wave_macro.inputs["Distortion"].default_value = 1.2
    wave_macro.inputs["Detail"].default_value = 4.0
    links.new(dot.outputs["Value"], wave_macro.inputs["Vector"])

    # Color Ramp for macro strata (sandstone buff to manganese grey)
    ramp_macro = nodes.new(type="ShaderNodeValToRGB")
    ramp_macro.location = (-150, 200)
    ramp_macro.color_ramp.elements[0].position = 0.35
    ramp_macro.color_ramp.elements[0].color = (0.55, 0.47, 0.38, 1.0) # warm ochre/buff sandstone
    ramp_macro.color_ramp.elements[1].position = 0.75
    ramp_macro.color_ramp.elements[1].color = (0.35, 0.35, 0.34, 1.0) # dark manganese-stained dolomite
    links.new(wave_macro.outputs["Color"], ramp_macro.inputs["Fac"])

    # High frequency meso-laminae chisel lines
    noise_meso = nodes.new(type="ShaderNodeTexNoise")
    noise_meso.location = (-400, -150)
    noise_meso.inputs["Scale"].default_value = 25.0
    noise_meso.inputs["Detail"].default_value = 8.0
    noise_meso.inputs["Roughness"].default_value = 0.7
    links.new(geom.outputs["Position"], noise_meso.inputs["Vector"])

    # Bump for chisel lines & micro-facets
    bump = nodes.new(type="ShaderNodeBump")
    bump.location = (200, -200)
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.1
    links.new(noise_meso.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    # Base color mix with subtle noise variation
    mix_col = nodes.new(type="ShaderNodeMix")
    mix_col.data_type = "RGBA"
    mix_col.location = (150, 150)
    mix_col.inputs["Factor"].default_value = 0.25
    links.new(ramp_macro.outputs["Color"], mix_col.inputs["A"])
    links.new(noise_meso.outputs["Color"], mix_col.inputs["B"])
    links.new(mix_col.outputs["Result"], bsdf.inputs["Base Color"])

    bsdf.inputs["Roughness"].default_value = 0.72

    return mat

mat = create_stratified_rock_material()
print("Stratified rock material created successfully:", mat.name)
