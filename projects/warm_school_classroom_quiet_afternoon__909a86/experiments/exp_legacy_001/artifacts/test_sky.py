import bpy

sky = bpy.data.materials.new("tmp").node_tree.nodes.new("ShaderNodeTexSky")
print("Sky type:", sky.sky_type)
print("Sky attributes:", [a for a in dir(sky) if not a.startswith("_")])
