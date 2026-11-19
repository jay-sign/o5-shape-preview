import bpy

bpy.ops.wm.open_mainfile(filepath="scene.blend")
mat = bpy.data.materials.get("M_Anime_Sky_Dome")
nodes = mat.node_tree.nodes
links = mat.node_tree.links
nodes.clear()

out = nodes.new('ShaderNodeOutputMaterial')
emit = nodes.new('ShaderNodeEmission')
emit.inputs['Strength'].default_value = 1.0

texcoord = nodes.new('ShaderNodeTexCoord')
sep_xyz = nodes.new('ShaderNodeSeparateXYZ')
map_range = nodes.new('ShaderNodeMapRange')
map_range.inputs['From Min'].default_value = 0.0
map_range.inputs['From Max'].default_value = 420.0
map_range.inputs['To Min'].default_value = 0.0
map_range.inputs['To Max'].default_value = 1.0

ramp = nodes.new('ShaderNodeValToRGB')
ramp.color_ramp.interpolation = 'EASE'

# 0.00: Horizon luminous mist / cyan-white
ramp.color_ramp.elements[0].position = 0.0
ramp.color_ramp.elements[0].color = (0.42, 0.74, 0.98, 1.0)

# 0.14: Saturated sky cyan #2894F8
elem1 = ramp.color_ramp.elements.new(0.14)
elem1.color = (0.12, 0.52, 0.96, 1.0)

# 0.35: Rich anime azure blue #0A50E0
elem2 = ramp.color_ramp.elements.new(0.35)
elem2.color = (0.025, 0.28, 0.88, 1.0)

# 0.65: Deep cerulean / sapphire blue #041E9C
elem3 = ramp.color_ramp.elements.new(0.65)
elem3.color = (0.008, 0.10, 0.58, 1.0)

# 1.00: Deep royal ultramarine / cobalt vault #01062C
ramp.color_ramp.elements[-1].position = 1.0
ramp.color_ramp.elements[-1].color = (0.002, 0.015, 0.18, 1.0)

links.new(texcoord.outputs['Object'], sep_xyz.inputs['Vector'])
links.new(sep_xyz.outputs['Z'], map_range.inputs['Value'])
links.new(map_range.outputs['Result'], ramp.inputs['Fac'])
links.new(ramp.outputs['Color'], emit.inputs['Color'])
links.new(emit.outputs['Emission'], out.inputs['Surface'])

bpy.ops.wm.save_mainfile(filepath="scene.blend")
print("Updated M_Anime_Sky_Dome successfully!")
