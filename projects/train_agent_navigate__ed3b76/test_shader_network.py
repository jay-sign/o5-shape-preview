import sys
from pathlib import Path
preview_dir = Path(__file__).resolve().parents[2]
if str(preview_dir) not in sys.path:
    sys.path.insert(0, str(preview_dir))
import bpy

# Verify wave modulation with noise
mat = bpy.data.materials.new(name="test_mat")
nodes = mat.node_tree.nodes
links = mat.node_tree.links
nodes.clear()

out = nodes.new(type="ShaderNodeOutputMaterial")
bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

geom = nodes.new(type="ShaderNodeNewGeometry")
dot = nodes.new(type="ShaderNodeVectorMath")
dot.operation = "DOT_PRODUCT"
dot.inputs[1].default_value = (-0.07111, -0.19537, 0.97815)
links.new(geom.outputs["Position"], dot.inputs[0])

# Add 3D noise distortion to the strata coordinate
noise = nodes.new(type="ShaderNodeTexNoise")
noise.inputs["Scale"].default_value = 0.05
noise.inputs["Detail"].default_value = 4.0
links.new(geom.outputs["Position"], noise.inputs["Vector"])

# Mix strata scalar with noise
add = nodes.new(type="ShaderNodeMath")
add.operation = "ADD"
links.new(dot.outputs["Value"], add.inputs[0])
links.new(noise.outputs["Fac"], add.inputs[1])

wave = nodes.new(type="ShaderNodeTexWave")
wave.inputs["Scale"].default_value = 0.06
links.new(add.outputs["Value"], wave.inputs["Vector"])

ramp = nodes.new(type="ShaderNodeValToRGB")
ramp.color_ramp.elements[0].position = 0.35
ramp.color_ramp.elements[0].color = (0.55, 0.46, 0.36, 1.0)
ramp.color_ramp.elements[1].position = 0.65
ramp.color_ramp.elements[1].color = (0.32, 0.31, 0.30, 1.0)
links.new(wave.outputs["Color"], ramp.inputs["Fac"])
links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])

print("Shader network compiled successfully!")
