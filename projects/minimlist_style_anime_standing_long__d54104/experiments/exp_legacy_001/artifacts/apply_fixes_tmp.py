import bpy
import math

bpy.ops.wm.open_mainfile(filepath="scene.blend")

# 1. Fix Grass Geometry Nodes: Add Realize Instances
for obj_name in ["Verge_Grass_Left", "Prairie_Grass_Right", "Verge_Grass_Foreground_Left", "Verge_Grass_Foreground_Right"]:
    obj = bpy.data.objects.get(obj_name)
    if obj:
        for mod in obj.modifiers:
            if mod.type == 'NODES' and mod.node_group:
                ng = mod.node_group
                # Check if Realize Instances exists
                if not any(n.type == 'REALIZE_INSTANCES' for n in ng.nodes):
                    n_realize = ng.nodes.new('GeometryNodeRealizeInstances')
                    n_inst = next((n for n in ng.nodes if n.type == 'INSTANCE_ON_POINTS'), None)
                    n_join = next((n for n in ng.nodes if n.type == 'JOIN_GEOMETRY'), None)
                    if n_inst and n_join:
                        # Reroute: InstanceOnPoints -> RealizeInstances -> JoinGeometry
                        for link in list(ng.links):
                            if link.from_node == n_inst and link.to_node == n_join:
                                ng.links.remove(link)
                        ng.links.new(n_inst.outputs['Instances'], n_realize.inputs['Geometry'])
                        ng.links.new(n_realize.outputs['Geometry'], n_join.inputs['Geometry'])
                        print(f"Added RealizeInstances to {obj_name}")

# 2. Fix Grass Material: Ensure strong color variation and SSS
mat_grass = bpy.data.materials.get("M_Grass_Fescue_Silky")
if mat_grass and mat_grass.node_tree:
    nodes = mat_grass.node_tree.nodes
    links = mat_grass.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    ramp = next(n for n in nodes if n.type == 'VALTORGB')
    map_node = next(n for n in nodes if n.type == 'MAP_RANGE')
    map_node.inputs['From Min'].default_value = 0.02
    map_node.inputs['From Max'].default_value = 0.45

    # Rich Ghibli/Shinkai grass palette:
    ramp.color_ramp.elements[0].position = 0.0
    ramp.color_ramp.elements[0].color = (0.04, 0.16, 0.02, 1.0) # Deep turf root #0B2905
    
    # Mid-blade: Lush summer green #2E8814
    ramp.color_ramp.elements[1].position = 0.38
    ramp.color_ramp.elements[1].color = (0.18, 0.54, 0.08, 1.0)
    
    # Upper-blade: Vivid sunny lime #62C81E
    if len(ramp.color_ramp.elements) > 2:
        ramp.color_ramp.elements[2].position = 0.75
        ramp.color_ramp.elements[2].color = (0.38, 0.78, 0.12, 1.0)
    else:
        el = ramp.color_ramp.elements.new(0.75)
        el.color = (0.38, 0.78, 0.12, 1.0)
        
    # Blade tip: Glowing translucent golden-chartreuse #8EE624
    ramp.color_ramp.elements[-1].position = 1.0
    ramp.color_ramp.elements[-1].color = (0.56, 0.90, 0.14, 1.0)

    bsdf.inputs['Roughness'].default_value = 0.20
    bsdf.inputs['Subsurface Weight'].default_value = 0.85
    bsdf.inputs['Subsurface Radius'].default_value = (0.90, 1.0, 0.20)
    bsdf.inputs['Subsurface Scale'].default_value = 0.08
    bsdf.inputs['Sheen Weight'].default_value = 0.95
    bsdf.inputs['Sheen Tint'].default_value = (0.95, 1.0, 0.55, 1.0)

# 3. Fix Cloud Shading: Sculptural anime shading with rich periwinkle shadows & golden rims
mat_cloud = bpy.data.materials.get("M_Anime_Nyudogumo_Cloud")
if mat_cloud and mat_cloud.node_tree:
    nodes = mat_cloud.node_tree.nodes
    links = mat_cloud.node_tree.links
    bsdf = next(n for n in nodes if n.type == 'BSDF_PRINCIPLED')
    ramp = next(n for n in nodes if n.type == 'VALTORGB')
    map_node = next(n for n in nodes if n.type == 'MAP_RANGE')
    vec_math = next(n for n in nodes if n.type == 'VECT_MATH')

    # Sun vector pointing from top-right-front
    vec_math.inputs[1].default_value = (0.45, -0.55, 0.70)
    map_node.inputs['From Min'].default_value = -0.3
    map_node.inputs['From Max'].default_value = 0.65

    # 0.00 to 0.25: Deep anime periwinkle-lavender shadow #7482B6
    ramp.color_ramp.elements[0].position = 0.12
    ramp.color_ramp.elements[0].color = (0.46, 0.52, 0.74, 1.0)
    
    # 0.40: Luminous sky-fill lavender tone #9CAAD4
    ramp.color_ramp.elements[1].position = 0.38
    ramp.color_ramp.elements[1].color = (0.62, 0.68, 0.84, 1.0)

    # 0.65: Pure crisp brilliant white #FFFFFF
    if len(ramp.color_ramp.elements) > 2:
        ramp.color_ramp.elements[2].position = 0.65
        ramp.color_ramp.elements[2].color = (1.0, 1.0, 1.0, 1.0)
    else:
        el = ramp.color_ramp.elements.new(0.65)
        el.color = (1.0, 1.0, 1.0, 1.0)

    # 1.00: Warm golden-peach sunlit rim #FFF5E0
    ramp.color_ramp.elements[-1].position = 0.88
    ramp.color_ramp.elements[-1].color = (1.0, 0.96, 0.88, 1.0)

# 4. Fix Asphalt Material: Realistic fine aggregate texture & grit
mat_asphalt = bpy.data.materials.get("M_Highway_Asphalt")
if mat_asphalt and mat_asphalt.node_tree:
    nodes = mat_asphalt.node_tree.nodes
    for n in nodes:
        if n.type == 'TEX_NOISE':
            if n.inputs['Scale'].default_value < 50.0:
                n.inputs['Scale'].default_value = 65.0
            else:
                n.inputs['Scale'].default_value = 280.0
        elif n.type == 'MIX':
            n.inputs[6].default_value = (0.16, 0.17, 0.19, 1.0) # Dark basalt aggregate
            n.inputs[7].default_value = (0.32, 0.33, 0.35, 1.0) # Light limestone aggregate

bpy.ops.wm.save_mainfile(filepath="scene.blend")
print("Saved all shader & geometry node fixes to scene.blend!")
