"""
THE CRUCIBLE: SECTOR 4 & THE VELOCITY VIADUCT
Comprehensive 3D World & Environment Generation Script targeting Blender 5.0.

Procedurally builds:
- Solid enclosed volcanic caldera bedrock mesa (extruded down to Z=-10m, completely sealing the arena base).
- Mountainous bedrock plateau (Y = +120m to +175m) supporting the megacity towers down to Z=-5m (zero float).
- 26m wide FIA-spec track ribbon:
  * 1.0m inner drainage gutter with slotted ductile iron grates.
  * 2.0m active apex rumble curbs with alternating FIA red/white polyurea and white LED matrix strips.
  * 15.6m primary racing deck with dark basalt asphalt, 4.2m vulcanized semi-gloss groove, titanium gouges.
  * 4.0m outer deceleration apron with runoff markings.
  * 2.0m outer verge, Armco W-beam steel barriers, SAFER foam blocks, and concrete retaining wall.
  * Smooth 9% viaduct ramp approach crowning at Z = +7.5m over a 9.5m deep lower service canyon.
  * Turn 5 sweeping into a monumental illuminated "SECTOR 5 TRANSIT TUNNEL" portal carved into the caldera bedrock.
- The Velocity Viaduct: 40m twin-span steel box-girder bridge with cross trusses, concrete piers,
  suspended cooling pipes, high-voltage conduits, and 8 manganese-steel sacrificial strike plates.
- Sector 4 Slalom Chicane (Turns 4A & 4B) with hydraulic kinetic deflection baffles.
- Retractable kinetic obstacle hurdles with pneumatic ram pedestals and amber warning beacons.
- Multi-tiered Brutalist Grandstands (45m high) with precast concrete shear walls, open bleachers,
  ergonomic polymer bucket seats, access vomitories, and Level 4 VIP Corporate Skybox Ribbon
  with dark reflective float glass (IOR 1.52), structural mullions, and subtle 3200K tungsten interior lighting.
- Four 28m quad-chord space-frame lighting gantries with catwalks, transformers, and 12 Xenon floodlight pods.
- Turn 4B Marshal Intervention Bunker (Hero Vantage Point at X=4.80, Y=-18.20, Z=1.95) with ballistic viewing slit.
- Forensic crash scene: accordion-crushed Armco, sheared I-beam posts, ruptured foam beads,
  carbon-fiber wing endplate & shards, chemical extinguisher powder swath, dual tire skid marks.
- Dormant volcanic caldera basalt amphitheater cliffs, intake louvers, canyon lower service road, rocks.
- Dense cybernetic megacity skyline tightly integrated behind the northern caldera rim with illuminated spires.
- Authentic nocturnal grand prix lighting (deep dark indigo sky fill, 0.04 moon fill, brilliant Xenon spots, amber LEDs).
- Hero camera framed from marshal bunker looking diagonally across Turn 4B toward the viaduct crest.
"""

import sys
import os
import math
import random

# Ensure shape_tools parent directory is on sys.path
_p = r"C:\Users\91907\Desktop\o5 Shape\experiments\o5-shape-preview"
if os.path.exists(_p) and _p not in sys.path:
    sys.path.insert(0, _p)

import bpy
import bmesh
from mathutils import Vector, Matrix, Euler, Quaternion
import shape_tools as st

random.seed(42)

# ==============================================================================
# 0. INITIALIZATION & COLLECTIONS
# ==============================================================================

st.reset()

scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'

col_terrain = st.ensure_collection("ENV_TERRAIN")
col_track = st.ensure_collection("ENV_TRACK")
col_safety = st.ensure_collection("ENV_SAFETY")
col_obstacles = st.ensure_collection("ENV_OBSTACLES")
col_arch = st.ensure_collection("ENV_ARCHITECTURE")
col_gantries = st.ensure_collection("ENV_GANTRIES")
col_bunker = st.ensure_collection("ENV_BUNKER")
col_forensics = st.ensure_collection("ENV_FORENSICS")
col_backdrop = st.ensure_collection("ENV_BACKDROP")
col_lighting = st.ensure_collection("ENV_LIGHTING")
col_cameras = st.ensure_collection("ENV_CAMERAS")

def link_obj(obj, col):
    if obj.name not in col.objects:
        col.objects.link(obj)
    if obj.name in scene.collection.objects:
        scene.collection.objects.unlink(obj)

# ==============================================================================
# 1. MATERIAL LIBRARY (PBR SHADERS FOR BLENDER 5.0)
# ==============================================================================

def make_shader(name, base_color=(0.5, 0.5, 0.5, 1.0), roughness=0.5, metallic=0.0,
                emission_color=(0, 0, 0, 1), emission_strength=0.0,
                transmission=0.0, ior=1.45, bump_noise_scale=0.0, bump_strength=0.1):
    mat = bpy.data.materials.new(name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    
    bsdf.inputs["Base Color"].default_value = base_color
    bsdf.inputs["Roughness"].default_value = roughness
    bsdf.inputs["Metallic"].default_value = metallic
    bsdf.inputs["IOR"].default_value = ior
    
    if transmission > 0.0:
        bsdf.inputs["Transmission Weight"].default_value = transmission
        
    if emission_strength > 0.0:
        bsdf.inputs["Emission Color"].default_value = emission_color
        bsdf.inputs["Emission Strength"].default_value = emission_strength
        
    if bump_noise_scale > 0.0:
        noise = nodes.new("ShaderNodeTexNoise")
        noise.inputs["Scale"].default_value = bump_noise_scale
        noise.inputs["Detail"].default_value = 6.0
        bump = nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = bump_strength
        links.new(noise.outputs["Fac"], bump.inputs["Height"])
        links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
        
    return mat

# Materials
MAT_ASPHALT_BASE = make_shader("asphalt_base", base_color=(0.07, 0.07, 0.08, 1.0), roughness=0.68, metallic=0.0, bump_noise_scale=120.0, bump_strength=0.15)
MAT_ASPHALT_GROOVE = make_shader("asphalt_groove", base_color=(0.02, 0.02, 0.025, 1.0), roughness=0.22, metallic=0.05, bump_noise_scale=80.0, bump_strength=0.05)
MAT_CONCRETE = make_shader("concrete_bulkhead", base_color=(0.32, 0.33, 0.35, 1.0), roughness=0.82, metallic=0.0, bump_noise_scale=45.0, bump_strength=0.2)
MAT_CURB_RED = make_shader("curb_red", base_color=(0.82, 0.06, 0.06, 1.0), roughness=0.42, metallic=0.0, bump_noise_scale=50.0, bump_strength=0.08)
MAT_CURB_WHITE = make_shader("curb_white", base_color=(0.92, 0.92, 0.92, 1.0), roughness=0.45, metallic=0.0, bump_noise_scale=50.0, bump_strength=0.08)
MAT_STEEL_GANTRY = make_shader("steel_gantry", base_color=(0.42, 0.44, 0.47, 1.0), roughness=0.38, metallic=0.95, bump_noise_scale=60.0, bump_strength=0.1)
MAT_STEEL_ARMCO = make_shader("steel_armco", base_color=(0.62, 0.64, 0.68, 1.0), roughness=0.28, metallic=0.92, bump_noise_scale=40.0, bump_strength=0.05)
MAT_METAL_RUSTED = make_shader("metal_rusted", base_color=(0.35, 0.16, 0.10, 1.0), roughness=0.88, metallic=0.20, bump_noise_scale=70.0, bump_strength=0.35)

# VIP Skybox Glass: dark bottle blue-green tint, reflective float glass (IOR 1.52)
MAT_WINDOW_GLASS = make_shader("window_glass", base_color=(0.04, 0.08, 0.10, 1.0), roughness=0.04, metallic=0.10, transmission=0.85, ior=1.52)
# Warm 3200K tungsten interior backing (subtle, non-blown-out glow)
MAT_WINDOW_LIT = make_shader("window_lit", base_color=(1.0, 0.82, 0.55, 1.0), roughness=0.30, emission_color=(1.0, 0.70, 0.35, 1.0), emission_strength=2.2)

MAT_WATER_PUDDLE = make_shader("standing_puddle", base_color=(0.02, 0.03, 0.05, 1.0), roughness=0.02, metallic=0.0, transmission=0.6, ior=1.333)

# Calibrated LED accents (subtle crisp vectors, not blinding flares)
MAT_LED_AMBER = make_shader("led_amber", base_color=(1.0, 0.58, 0.0, 1.0), roughness=0.2, emission_color=(1.0, 0.58, 0.0, 1.0), emission_strength=1.8)
MAT_LED_WHITE = make_shader("led_white", base_color=(1.0, 1.0, 1.0, 1.0), roughness=0.1, emission_color=(1.0, 1.0, 1.0, 1.0), emission_strength=2.5)
MAT_LED_GREEN = make_shader("led_green", base_color=(0.0, 1.0, 0.2, 1.0), roughness=0.2, emission_color=(0.0, 1.0, 0.2, 1.0), emission_strength=2.0)

MAT_MANGANESE = make_shader("manganese_steel", base_color=(0.28, 0.29, 0.32, 1.0), roughness=0.18, metallic=0.92, bump_noise_scale=90.0, bump_strength=0.05)
MAT_HAZARD_YELLOW = make_shader("hazard_yellow", base_color=(1.0, 0.80, 0.05, 1.0), roughness=0.35, metallic=0.05)
MAT_HAZARD_BLACK = make_shader("hazard_black", base_color=(0.03, 0.03, 0.03, 1.0), roughness=0.5, metallic=0.0)
MAT_SAFER_FOAM = make_shader("safer_foam", base_color=(1.0, 0.85, 0.10, 1.0), roughness=0.75, metallic=0.0, bump_noise_scale=200.0, bump_strength=0.25)
MAT_CARBON_FIBER = make_shader("carbon_fiber", base_color=(0.03, 0.03, 0.035, 1.0), roughness=0.25, metallic=0.15, bump_noise_scale=300.0, bump_strength=0.12)
MAT_FIRE_POWDER = make_shader("fire_powder", base_color=(0.95, 0.94, 0.88, 1.0), roughness=0.95, metallic=0.0)
MAT_RUNOFF_CHEVRON = make_shader("runoff_chevron", base_color=(0.08, 0.08, 0.10, 1.0), roughness=0.65, metallic=0.0)
MAT_BASALT_ROCK = make_shader("basalt_rock", base_color=(0.11, 0.11, 0.13, 1.0), roughness=0.85, metallic=0.0, bump_noise_scale=25.0, bump_strength=0.45)
MAT_DRAINAGE_GRATE = make_shader("drainage_grate", base_color=(0.18, 0.16, 0.15, 1.0), roughness=0.78, metallic=0.75, bump_noise_scale=150.0, bump_strength=0.3)
MAT_TITANIUM_GOUGE = make_shader("titanium_gouge", base_color=(0.50, 0.52, 0.58, 1.0), roughness=0.25, metallic=0.85, emission_color=(0.35, 0.45, 0.75, 1.0), emission_strength=1.5)

# ==============================================================================
# 2. CONTINUOUS SOLID ENCLOSED CALDERA BASIN MESA (SEALED BASE TO Z = -10M)
# ==============================================================================

def build_caldera_and_terrain():
    # 1. Main Solid Enclosed Basin Mesa (completely sealed, Z = 0m down to Z = -10m skirt)
    mesh_terrain = bpy.data.meshes.new("Caldera_Basin_Bedrock_Mesh")
    obj_terrain = bpy.data.objects.new("Caldera_Basin_Bedrock", mesh_terrain)
    link_obj(obj_terrain, col_terrain)
    obj_terrain.data.materials.append(MAT_BASALT_ROCK)
    obj_terrain.data.materials.append(MAT_CONCRETE)
    obj_terrain.data.materials.append(MAT_ASPHALT_BASE)
    
    bm_t = bmesh.new()
    
    gx_steps = [x for x in range(-110, 115, 15)]
    gy_steps = [y for y in range(-80, 140, 15)]
    grid_map = {}
    
    for x in gx_steps:
        for y in gy_steps:
            if 50.0 <= y <= 75.0 and -45.0 <= x <= 45.0:
                gz = -2.0  # Sunken canyon under viaduct
            else:
                dist = math.hypot(x, y - 25.0)
                gz = 0.0 if dist < 70.0 else (dist - 70.0) * 0.20
            v = bm_t.verts.new(Vector((x, y, gz)))
            grid_map[(x, y)] = v
            
    # Basin top surface faces
    for i in range(len(gx_steps) - 1):
        for j in range(len(gy_steps) - 1):
            x0, x1 = gx_steps[i], gx_steps[i + 1]
            y0, y1 = gy_steps[j], gy_steps[j + 1]
            v0 = grid_map[(x0, y0)]
            v1 = grid_map[(x1, y0)]
            v2 = grid_map[(x1, y1)]
            v3 = grid_map[(x0, y1)]
            f = bm_t.faces.new((v0, v1, v2, v3))
            f.material_index = 0
            
    # Solid enclosing skirt extending down to Z = -10.0m along perimeter
    perim_top = []
    # Bottom edge (x: gx_steps[0] to gx_steps[-1], y: gy_steps[0])
    for x in gx_steps:
        perim_top.append(grid_map[(x, gy_steps[0])])
    # Right edge (x: gx_steps[-1], y: gy_steps[1:])
    for y in gy_steps[1:]:
        perim_top.append(grid_map[(gx_steps[-1], y)])
    # Top edge (x: gx_steps[-1] to gx_steps[0], y: gy_steps[-1])
    for x in reversed(gx_steps[:-1]):
        perim_top.append(grid_map[(x, gy_steps[-1])])
    # Left edge (x: gx_steps[0], y: gy_steps[-2] down to gy_steps[1])
    for y in reversed(gy_steps[1:-1]):
        perim_top.append(grid_map[(gx_steps[0], y)])
        
    perim_bot = []
    for vt in perim_top:
        vb = bm_t.verts.new(Vector((vt.co.x, vt.co.y, -10.0)))
        perim_bot.append(vb)
        
    n_perim = len(perim_top)
    for k in range(n_perim):
        k_next = (k + 1) % n_perim
        f_skirt = bm_t.faces.new((perim_top[k], perim_top[k_next], perim_bot[k_next], perim_bot[k]))
        f_skirt.material_index = 0
        
    # Solid bottom floor cap at Z = -10.0m
    v_center_bot = bm_t.verts.new(Vector((0.0, 25.0, -10.0)))
    for k in range(n_perim):
        k_next = (k + 1) % n_perim
        f_bot = bm_t.faces.new((v_center_bot, perim_bot[k_next], perim_bot[k]))
        f_bot.material_index = 0
        
    # 2. Caldera Perimeter Amphitheater Cliffs (rising to Z = +55m)
    cliff_radius = 88.0
    n_arc_segs = 30
    start_angle = math.radians(-30.0)
    end_angle = math.radians(210.0)
    
    cliff_z_steps = [0.0, 15.0, 32.0, 55.0]
    prev_cliff_arc = None
    
    for cz in cliff_z_steps:
        arc_verts = []
        for s in range(n_arc_segs + 1):
            t = s / float(n_arc_segs)
            theta = start_angle + t * (end_angle - start_angle)
            r_noise = 6.0 * math.sin(theta * 6.0) + 3.0 * math.cos(theta * 11.0)
            cx = (cliff_radius + r_noise) * math.cos(theta)
            cy = (cliff_radius + r_noise) * math.sin(theta) + 35.0
            v = bm_t.verts.new(Vector((cx, cy, cz)))
            arc_verts.append(v)
            
        if prev_cliff_arc:
            for s in range(n_arc_segs):
                f = bm_t.faces.new((prev_cliff_arc[s], prev_cliff_arc[s + 1], arc_verts[s + 1], arc_verts[s]))
                f.material_index = 0
        prev_cliff_arc = arc_verts
        
    bm_t.to_mesh(mesh_terrain)
    bm_t.free()
    
    # 3. Mountainous Bedrock Ridge beneath Megacity Towers (Y = +120m to +175m, Z = -5m to +50m)
    mesh_ridge = bpy.data.meshes.new("Megacity_Bedrock_Plateau_Mesh")
    obj_ridge = bpy.data.objects.new("Megacity_Bedrock_Plateau", mesh_ridge)
    link_obj(obj_ridge, col_backdrop)
    obj_ridge.data.materials.append(MAT_BASALT_ROCK)
    obj_ridge.data.materials.append(MAT_CONCRETE)
    
    bm_r = bmesh.new()
    rx_steps = [x for x in range(-90, 95, 20)]
    ry_steps = [y for y in range(120, 180, 15)]
    r_map = {}
    
    for x in rx_steps:
        for y in ry_steps:
            # Elevated mountain plateau rising up to Z = +48m
            rel_y = (y - 120.0) / 60.0
            rz = 25.0 + 25.0 * rel_y - (abs(x) / 90.0) * 10.0
            v = bm_r.verts.new(Vector((x, y, rz)))
            r_map[(x, y)] = v
            
    for i in range(len(rx_steps) - 1):
        for j in range(len(ry_steps) - 1):
            x0, x1 = rx_steps[i], rx_steps[i + 1]
            y0, y1 = ry_steps[j], ry_steps[j + 1]
            v0 = r_map[(x0, y0)]
            v1 = r_map[(x1, y0)]
            v2 = r_map[(x1, y1)]
            v3 = r_map[(x0, y1)]
            f = bm_r.faces.new((v0, v1, v2, v3))
            f.material_index = 0
            
    # Skirt down to Z = -5.0m
    for i in range(len(rx_steps) - 1):
        v_top0 = r_map[(rx_steps[i], 120)]
        v_top1 = r_map[(rx_steps[i + 1], 120)]
        v_b0 = bm_r.verts.new(Vector((rx_steps[i], 120, -5.0)))
        v_b1 = bm_r.verts.new(Vector((rx_steps[i + 1], 120, -5.0)))
        f = bm_r.faces.new((v_top0, v_top1, v_b1, v_b0))
        f.material_index = 0
        
    bm_r.to_mesh(mesh_ridge)
    bm_r.free()
    
    # 4. Lower Service Road in the Canyon (Z = -2.0m)
    mesh_service = bpy.data.meshes.new("Lower_Service_Road_Mesh")
    obj_service = bpy.data.objects.new("Lower_Service_Road", mesh_service)
    link_obj(obj_service, col_terrain)
    obj_service.data.materials.append(MAT_ASPHALT_BASE)
    obj_service.data.materials.append(MAT_CONCRETE)
    
    bm_srv = bmesh.new()
    srv_y = 65.0
    srv_w = 14.0
    v0 = bm_srv.verts.new(Vector((-45.0, srv_y - srv_w/2, -1.95)))
    v1 = bm_srv.verts.new(Vector((+45.0, srv_y - srv_w/2, -1.95)))
    v2 = bm_srv.verts.new(Vector((+45.0, srv_y + srv_w/2, -1.95)))
    v3 = bm_srv.verts.new(Vector((-45.0, srv_y + srv_w/2, -1.95)))
    f_srv = bm_srv.faces.new((v0, v1, v2, v3))
    f_srv.material_index = 0
    
    for cy_off in [-srv_w/2, +srv_w/2]:
        cw0 = bm_srv.verts.new(Vector((-45.0, srv_y + cy_off, -2.0)))
        cw1 = bm_srv.verts.new(Vector((+45.0, srv_y + cy_off, -2.0)))
        cw2 = bm_srv.verts.new(Vector((+45.0, srv_y + cy_off, 2.0)))
        cw3 = bm_srv.verts.new(Vector((-45.0, srv_y + cy_off, 2.0)))
        f_cw = bm_srv.faces.new((cw0, cw1, cw2, cw3))
        f_cw.material_index = 1
        
    bm_srv.to_mesh(mesh_service)
    bm_srv.free()
    
    # 5. Subterranean Louvers carved into canyon rock wall
    mesh_louvers = bpy.data.meshes.new("Caldera_Intake_Louvers_Mesh")
    obj_louvers = bpy.data.objects.new("Caldera_Intake_Louvers", mesh_louvers)
    link_obj(obj_louvers, col_terrain)
    obj_louvers.data.materials.append(MAT_DRAINAGE_GRATE)
    
    bm_l = bmesh.new()
    lx, ly, lz = -38.0, 65.0, -1.5
    lw, lh = 12.0, 4.5
    n_slats = 10
    for s in range(n_slats):
        slat_z = lz + s * (lh / n_slats)
        vl0 = bm_l.verts.new(Vector((lx, ly - lw/2, slat_z)))
        vl1 = bm_l.verts.new(Vector((lx, ly + lw/2, slat_z)))
        vl2 = bm_l.verts.new(Vector((lx + 0.35, ly + lw/2, slat_z + 0.25)))
        vl3 = bm_l.verts.new(Vector((lx + 0.35, ly - lw/2, slat_z + 0.25)))
        bm_l.faces.new((vl0, vl1, vl2, vl3))
        
    bm_l.to_mesh(mesh_louvers)
    bm_l.free()
    
    # 6. Sector 5 Transit Tunnel Portal at Turn 5 (where the circuit enters the mountain)
    mesh_tunnel = bpy.data.meshes.new("Sector5_Tunnel_Portal_Mesh")
    obj_tunnel = bpy.data.objects.new("Sector5_Tunnel_Portal", mesh_tunnel)
    link_obj(obj_tunnel, col_track)
    obj_tunnel.data.materials.append(MAT_CONCRETE)
    obj_tunnel.data.materials.append(MAT_ASPHALT_BASE)
    obj_tunnel.data.materials.append(MAT_LED_GREEN)
    obj_tunnel.data.materials.append(MAT_HAZARD_YELLOW)
    
    bm_tun = bmesh.new()
    # Portal arch at X = -32.0m, Y = +94.0m, Z = 2.5m
    p_x, p_y, p_z = -32.0, 94.0, 2.5
    p_w, p_h, p_d = 28.0, 9.0, 12.0
    
    t_v0 = bm_tun.verts.new(Vector((p_x - p_w/2, p_y, p_z)))
    t_v1 = bm_tun.verts.new(Vector((p_x + p_w/2, p_y, p_z)))
    t_v2 = bm_tun.verts.new(Vector((p_x + p_w/2, p_y, p_z + p_h)))
    t_v3 = bm_tun.verts.new(Vector((p_x - p_w/2, p_y, p_z + p_h)))
    
    t_v4 = bm_tun.verts.new(Vector((p_x - p_w/2, p_y + p_d, p_z)))
    t_v5 = bm_tun.verts.new(Vector((p_x + p_w/2, p_y + p_d, p_z)))
    t_v6 = bm_tun.verts.new(Vector((p_x + p_w/2, p_y + p_d, p_z + p_h)))
    t_v7 = bm_tun.verts.new(Vector((p_x - p_w/2, p_y + p_d, p_z + p_h)))
    
    # Portal inner chamber
    bm_tun.faces.new((t_v0, t_v4, t_v7, t_v3))  # left wall
    bm_tun.faces.new((t_v1, t_v2, t_v6, t_v5))  # right wall
    bm_tun.faces.new((t_v3, t_v7, t_v6, t_v2))  # ceiling
    f_arch = bm_tun.faces.new((t_v4, t_v5, t_v6, t_v7))  # dark tunnel depth
    f_arch.material_index = 1
    
    # Illuminated green portal sign "SECTOR 5 TRANSIT"
    sg0 = bm_tun.verts.new(Vector((p_x - 6.0, p_y - 0.2, p_z + p_h - 1.2)))
    sg1 = bm_tun.verts.new(Vector((p_x + 6.0, p_y - 0.2, p_z + p_h - 1.2)))
    sg2 = bm_tun.verts.new(Vector((p_x + 6.0, p_y - 0.2, p_z + p_h - 0.2)))
    sg3 = bm_tun.verts.new(Vector((p_x - 6.0, p_y - 0.2, p_z + p_h - 0.2)))
    f_sign = bm_tun.faces.new((sg0, sg1, sg2, sg3))
    f_sign.material_index = 2
    
    bm_tun.to_mesh(mesh_tunnel)
    bm_tun.free()
    
    # 7. Volcanic Rocks along Canyon Bed
    try:
        rock_proto = st.make("rock", name="Basalt_Boulder_Proto", seed=7, size=2.6, collection=col_terrain)
        st.apply_material(rock_proto, MAT_BASALT_ROCK)
        rock_proto.hide_render = True
        
        boulder_locs = [
            (-20.0, 58.0, -1.8, 1.2),
            (-26.0, 68.0, -1.9, 0.8),
            (18.0, 58.0, -1.8, 1.1),
            (24.0, 70.0, -1.7, 0.9),
            (-10.0, -28.0, 0.1, 0.8),
            (6.0, 10.0, 0.2, 0.7),
        ]
        for bx, by, bz, b_scale in boulder_locs:
            st.instance(
                rock_proto,
                (bx, by, bz),
                name=f"Boulder_{int(bx)}_{int(by)}",
                scale=(b_scale, b_scale, b_scale),
                rotation=(random.uniform(0, 3.14), random.uniform(0, 3.14), random.uniform(0, 3.14)),
                collection=col_terrain
            )
    except Exception as e:
        print(f"Rock note: {e}")

build_caldera_and_terrain()

# ==============================================================================
# 3. TRACK SPLINE & 26.0M FIA PROFILE (CALIBRATED 9% GRADE & 15.6M DECK)
# ==============================================================================

def catmull_rom(p0, p1, p2, p3, t):
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2 * p1) +
        (-p0 + p2) * t +
        (2 * p0 - 5 * p1 + 4 * p2 - p3) * t2 +
        (-p0 + 3 * p1 - 3 * p2 + p3) * t3
    )

TRACK_CPTS = [
    Vector((-14.0, -65.0, 1.2, 0.0)),
    Vector((-18.0, -48.0, 1.3, 12.0)),    # Turn 4A Entry
    Vector((-15.0, -34.0, 1.4, 12.0)),    # Turn 4A Apex
    Vector((-7.0,  -24.0, 1.4, 0.0)),     # Chicane roll transition
    Vector((-1.5,  -16.0, 1.4, -18.0)),   # Turn 4B Apex (near bunker at X=4.8, Y=-18.2)
    Vector((1.0,   -6.0,  1.5, 0.0)),     # Straight entry
    Vector((2.0,   +6.0,  1.8, 0.0)),     # Straight with hurdles
    Vector((1.0,   +18.0, 2.2, -20.0)),   # Bowl entry
    Vector((-1.0,  +32.0, 2.5, -35.0)),   # Compression bowl 35 deg banking
    Vector((-3.0,  +48.0, 4.8, -15.0)),   # Viaduct ramp approach (9% grade)
    Vector((-5.0,  +65.0, 7.5, -5.0)),    # Viaduct Crest Apex (Z = +7.5m)
    Vector((-9.0,  +80.0, 6.2, 5.0)),     # Viaduct Landing curving left
    Vector((-18.0, +90.0, 4.0, 15.0)),    # Turn 5 curve
    Vector((-32.0, +94.0, 2.5, 10.0)),    # Enters Sector 5 tunnel portal
]

N_SPLINE_STEPS = 120
spline_samples = []
n_segments = len(TRACK_CPTS) - 3
steps_per_segment = N_SPLINE_STEPS // n_segments

for i in range(1, len(TRACK_CPTS) - 2):
    p0 = TRACK_CPTS[i - 1]
    p1 = TRACK_CPTS[i]
    p2 = TRACK_CPTS[i + 1]
    p3 = TRACK_CPTS[i + 2]
    for s in range(steps_per_segment):
        t = s / float(steps_per_segment)
        pt = catmull_rom(p0, p1, p2, p3, t)
        spline_samples.append(pt)

spline_samples.append(TRACK_CPTS[-2])
N_SAMPLES = len(spline_samples)

class SplineFrame:
    def __init__(self, pos, tangent, right, normal, bank_deg, index):
        self.pos = pos
        self.tangent = tangent
        self.right = right
        self.normal = normal
        self.bank_deg = bank_deg
        self.index = index

spline_frames = []
for i in range(N_SAMPLES):
    pt = spline_samples[i]
    pos = pt.to_3d()
    bank_deg = pt.w
    
    if i == 0:
        tgt = (spline_samples[1].to_3d() - pos).normalized()
    elif i == N_SAMPLES - 1:
        tgt = (pos - spline_samples[i - 1].to_3d()).normalized()
    else:
        tgt = (spline_samples[i + 1].to_3d() - spline_samples[i - 1].to_3d()).normalized()
        
    world_up = Vector((0, 0, 1))
    right_h = tgt.cross(world_up).normalized()
    up_h = right_h.cross(tgt).normalized()
    
    rad = math.radians(bank_deg)
    right = (math.cos(rad) * right_h + math.sin(rad) * up_h).normalized()
    normal = (-math.sin(rad) * right_h + math.cos(rad) * up_h).normalized()
    
    spline_frames.append(SplineFrame(pos, tgt, right, normal, bank_deg, i))

# Cross-section profile across 26.0m total width:
# 1.0m gutter (-13 to -12), 2.0m rumble curb (-12 to -10),
# 15.6m primary racing deck (-10 to +5.6), 4.0m outer apron (+5.6 to +9.6),
# 2.0m outer verge & barrier footing (+9.6 to +11.6), 1.4m concrete wall (+11.6 to +13.0)
PROFILE_POINTS = [
    # (u, h, mat_name)
    (-13.0, -2.5, "concrete_bulkhead"),
    (-13.0,  0.0, "drainage_grate"),
    (-12.0, -0.18, "drainage_grate"),
    (-12.0,  0.0, "curb"),
    (-11.0, +0.07, "curb"),
    (-10.0,  0.0, "asphalt_base"),
    (-6.0,   0.0, "asphalt_base"),
    (-3.5,   0.0, "asphalt_groove"),
    (-1.2,   0.0, "titanium_gouge"),
    ( 0.0,   0.0, "asphalt_groove"),
    (+0.7,   0.0, "asphalt_groove"),
    (+3.2,   0.0, "asphalt_base"),
    (+5.6,   0.0, "asphalt_base"),
    (+7.6,   0.0, "runoff_chevron"),
    (+9.6,   0.0, "asphalt_base"),
    (+10.6, +0.05, "concrete_bulkhead"),
    (+11.6,  0.0, "concrete_bulkhead"),
    (+11.8,  0.0, "concrete_bulkhead"),
    (+11.8, +2.4, "concrete_bulkhead"),
    (+12.2, +2.4, "led_amber"),
    (+12.5, -2.5, "concrete_bulkhead"),
]

N_PROF = len(PROFILE_POINTS)

def build_track_mesh():
    mesh = bpy.data.meshes.new("Track_Deck_Ribbon_Mesh")
    obj = bpy.data.objects.new("Track_Deck_Ribbon", mesh)
    link_obj(obj, col_track)
    
    mat_list = [
        MAT_ASPHALT_BASE, MAT_ASPHALT_GROOVE, MAT_CONCRETE,
        MAT_CURB_RED, MAT_CURB_WHITE, MAT_DRAINAGE_GRATE,
        MAT_RUNOFF_CHEVRON, MAT_TITANIUM_GOUGE, MAT_LED_AMBER, MAT_LED_WHITE
    ]
    for m in mat_list:
        obj.data.materials.append(m)
    mat_map = {m.name: i for i, m in enumerate(mat_list)}
    
    bm = bmesh.new()
    grid_verts = []
    
    for i, frame in enumerate(spline_frames):
        row = []
        for u, h, mat_tag in PROFILE_POINTS:
            vert_pos = frame.pos + u * frame.right + h * frame.normal
            v = bm.verts.new(vert_pos)
            row.append(v)
        grid_verts.append(row)
        
    bm.verts.ensure_lookup_table()
    
    for i in range(N_SAMPLES - 1):
        is_curb_white = ((i // 2) % 2 == 0)
        curb_mat_idx = mat_map["curb_white"] if is_curb_white else mat_map["curb_red"]
        
        for j in range(N_PROF - 1):
            v0 = grid_verts[i][j]
            v1 = grid_verts[i][j + 1]
            v2 = grid_verts[i + 1][j + 1]
            v3 = grid_verts[i + 1][j]
            
            face = bm.faces.new((v0, v1, v2, v3))
            
            tag = PROFILE_POINTS[j][2]
            if tag == "curb":
                face.material_index = curb_mat_idx
            elif tag == "asphalt_base":
                face.material_index = mat_map["asphalt_base"]
            elif tag == "asphalt_groove":
                face.material_index = mat_map["asphalt_groove"]
            elif tag == "titanium_gouge":
                face.material_index = mat_map["titanium_gouge"]
            elif tag == "drainage_grate":
                face.material_index = mat_map["drainage_grate"]
            elif tag == "runoff_chevron":
                face.material_index = mat_map["runoff_chevron"]
            elif tag == "led_amber":
                face.material_index = mat_map["led_amber"]
            else:
                face.material_index = mat_map["concrete_bulkhead"]
                
    bm.to_mesh(mesh)
    bm.free()
    
    for poly in mesh.polygons:
        poly.use_smooth = True
        
    return obj

track_obj = build_track_mesh()

# ==============================================================================
# 4. THE VELOCITY VIADUCT ARCHITECTURE
# ==============================================================================

def build_viaduct_structure():
    viaduct_frames = [f for f in spline_frames if 50.0 <= f.pos.y <= 78.0]
    if not viaduct_frames:
        return
        
    mesh_girders = bpy.data.meshes.new("Viaduct_Box_Girders_Mesh")
    obj_girders = bpy.data.objects.new("Viaduct_Box_Girders", mesh_girders)
    link_obj(obj_girders, col_track)
    obj_girders.data.materials.append(MAT_STEEL_GANTRY)
    
    bm = bmesh.new()
    girder_offsets = [-5.5, +5.5]
    g_width = 1.6
    g_depth = 2.4
    
    for g_u in girder_offsets:
        prev_ring = None
        for frame in viaduct_frames:
            center = frame.pos + g_u * frame.right - 0.3 * frame.normal
            c0 = center - (g_width / 2.0) * frame.right
            c1 = center + (g_width / 2.0) * frame.right
            c2 = c1 - g_depth * frame.normal
            c3 = c0 - g_depth * frame.normal
            
            v0 = bm.verts.new(c0)
            v1 = bm.verts.new(c1)
            v2 = bm.verts.new(c2)
            v3 = bm.verts.new(c3)
            curr_ring = [v0, v1, v2, v3]
            
            if prev_ring:
                for k in range(4):
                    bm.faces.new((prev_ring[k], prev_ring[(k + 1) % 4], curr_ring[(k + 1) % 4], curr_ring[k]))
            prev_ring = curr_ring
            
    bm.to_mesh(mesh_girders)
    bm.free()
    
    # Concrete Bridge Support Piers down to canyon floor (Z = -2.0m)
    for pier_y in [54.0, 74.0]:
        closest_f = min(viaduct_frames, key=lambda f: abs(f.pos.y - pier_y))
        deck_z = closest_f.pos.z - 2.6
        pier_mesh = bpy.data.meshes.new(f"Viaduct_Pier_{int(pier_y)}_Mesh")
        pier_obj = bpy.data.objects.new(f"Viaduct_Pier_{int(pier_y)}", pier_mesh)
        link_obj(pier_obj, col_track)
        pier_obj.data.materials.append(MAT_CONCRETE)
        
        bm_p = bmesh.new()
        px = closest_f.pos.x
        pz_top = deck_z
        pz_bottom = -2.5
        
        w_top_x, w_top_y = 5.0, 3.0
        w_bot_x, w_bot_y = 7.5, 4.5
        
        t0 = Vector((px - w_top_x / 2.0, pier_y - w_top_y / 2.0, pz_top))
        t1 = Vector((px + w_top_x / 2.0, pier_y - w_top_y / 2.0, pz_top))
        t2 = Vector((px + w_top_x / 2.0, pier_y + w_top_y / 2.0, pz_top))
        t3 = Vector((px - w_top_x / 2.0, pier_y + w_top_y / 2.0, pz_top))
        
        b0 = Vector((px - w_bot_x / 2.0, pier_y - w_bot_y / 2.0, pz_bottom))
        b1 = Vector((px + w_bot_x / 2.0, pier_y - w_bot_y / 2.0, pz_bottom))
        b2 = Vector((px + w_bot_x / 2.0, pier_y + w_bot_y / 2.0, pz_bottom))
        b3 = Vector((px - w_bot_x / 2.0, pier_y + w_bot_y / 2.0, pz_bottom))
        
        vt = [bm_p.verts.new(v) for v in [t0, t1, t2, t3]]
        vb = [bm_p.verts.new(v) for v in [b0, b1, b2, b3]]
        
        for k in range(4):
            bm_p.faces.new((vb[k], vb[(k + 1) % 4], vt[(k + 1) % 4], vt[k]))
        bm_p.faces.new((vt[0], vt[3], vt[2], vt[1]))
        bm_p.faces.new((vb[0], vb[1], vb[2], vb[3]))
        
        bm_p.to_mesh(pier_mesh)
        bm_p.free()
        
    # Under-Bridge Cooling Pipes (dual 1.2m diameter)
    mesh_pipes = bpy.data.meshes.new("Viaduct_Cooling_Pipes_Mesh")
    obj_pipes = bpy.data.objects.new("Viaduct_Cooling_Pipes", mesh_pipes)
    link_obj(obj_pipes, col_track)
    obj_pipes.data.materials.append(MAT_STEEL_GANTRY)
    
    bm_pi = bmesh.new()
    pipe_radius = 0.55
    n_pipe_sides = 8
    
    for pipe_u in [-2.2, +2.2]:
        prev_pipe_ring = None
        for frame in viaduct_frames:
            center = frame.pos + pipe_u * frame.right - 1.8 * frame.normal
            ring = []
            for s in range(n_pipe_sides):
                angle = 2 * math.pi * s / n_pipe_sides
                rx = math.cos(angle) * pipe_radius
                ry = math.sin(angle) * pipe_radius
                p_vert = center + rx * frame.right + ry * frame.normal
                ring.append(bm_pi.verts.new(p_vert))
            if prev_pipe_ring:
                for k in range(n_pipe_sides):
                    bm_pi.faces.new((prev_pipe_ring[k], prev_pipe_ring[(k + 1) % n_pipe_sides], ring[(k + 1) % n_pipe_sides], ring[k]))
            prev_pipe_ring = ring
            
    bm_pi.to_mesh(mesh_pipes)
    bm_pi.free()
    
    # 8 Manganese-Steel Strike Plates at Crest Apex (Z = +7.5m)
    crest_frame = max(viaduct_frames, key=lambda f: f.pos.z)
    mesh_plates = bpy.data.meshes.new("Manganese_Strike_Plates_Mesh")
    obj_plates = bpy.data.objects.new("Manganese_Strike_Plates", mesh_plates)
    link_obj(obj_plates, col_track)
    obj_plates.data.materials.append(MAT_MANGANESE)
    
    bm_sp = bmesh.new()
    p_len = 3.0
    p_wid = 0.40
    
    plate_u_coords = [-3.0, -2.4, -1.8, -1.2, -0.6, 0.0, +0.6, +1.2]
    for idx, u_pos in enumerate(plate_u_coords):
        long_offset = (idx % 2) * 1.4 - 0.7
        center = crest_frame.pos + u_pos * crest_frame.right + long_offset * crest_frame.tangent + 0.015 * crest_frame.normal
        
        c0 = center - (p_wid / 2.0) * crest_frame.right - (p_len / 2.0) * crest_frame.tangent
        c1 = center + (p_wid / 2.0) * crest_frame.right - (p_len / 2.0) * crest_frame.tangent
        c2 = center + (p_wid / 2.0) * crest_frame.right + (p_len / 2.0) * crest_frame.tangent
        c3 = center - (p_wid / 2.0) * crest_frame.right + (p_len / 2.0) * crest_frame.tangent
        
        v0 = bm_sp.verts.new(c0)
        v1 = bm_sp.verts.new(c1)
        v2 = bm_sp.verts.new(c2)
        v3 = bm_sp.verts.new(c3)
        bm_sp.faces.new((v0, v1, v2, v3))
        
    bm_sp.to_mesh(mesh_plates)
    bm_sp.free()

build_viaduct_structure()

# ==============================================================================
# 5. STEEL SAFETY CRASH BARRIERS & CATCH-FENCE
# ==============================================================================

def build_safety_barriers():
    mesh_barriers = bpy.data.meshes.new("Safety_Armco_Barriers_Mesh")
    obj_barriers = bpy.data.objects.new("Safety_Armco_Barriers", mesh_barriers)
    link_obj(obj_barriers, col_safety)
    obj_barriers.data.materials.append(MAT_STEEL_ARMCO)
    
    mesh_posts = bpy.data.meshes.new("Barrier_IBeam_Posts_Mesh")
    obj_posts = bpy.data.objects.new("Barrier_IBeam_Posts", mesh_posts)
    link_obj(obj_posts, col_safety)
    obj_posts.data.materials.append(MAT_STEEL_GANTRY)
    
    mesh_foam = bpy.data.meshes.new("SAFER_Barrier_Foam_Mesh")
    obj_foam = bpy.data.objects.new("SAFER_Barrier_Foam", mesh_foam)
    link_obj(obj_foam, col_safety)
    obj_foam.data.materials.append(MAT_SAFER_FOAM)
    
    mesh_fence = bpy.data.meshes.new("Catch_Fence_Superstructure_Mesh")
    obj_fence = bpy.data.objects.new("Catch_Fence_Superstructure", mesh_fence)
    link_obj(obj_fence, col_safety)
    obj_fence.data.materials.append(MAT_STEEL_GANTRY)
    
    bm_b = bmesh.new()
    bm_p = bmesh.new()
    bm_f = bmesh.new()
    bm_c = bmesh.new()
    
    w_beam_profile = [
        (0.00, 0.25), (0.05, 0.38), (0.00, 0.52),
        (0.05, 0.68), (0.00, 0.82), (0.05, 0.96), (0.00, 1.10)
    ]
    
    prev_w_ring = None
    
    for i, frame in enumerate(spline_frames):
        base_u = 11.2
        
        is_crash_zone = (27 <= i <= 34)
        disp_u = 0.0
        if is_crash_zone:
            rel_t = (i - 27) / 7.0
            disp_u = 0.35 * math.sin(rel_t * math.pi)
            if i % 2 == 0:
                disp_u += 0.08
                
        eff_u = base_u + disp_u
        
        w_ring = []
        for du, dh in w_beam_profile:
            pt = frame.pos + (eff_u + du) * frame.right + dh * frame.normal
            w_ring.append(bm_b.verts.new(pt))
            
        if prev_w_ring:
            for k in range(len(w_beam_profile) - 1):
                bm_b.faces.new((prev_w_ring[k], prev_w_ring[k + 1], w_ring[k + 1], w_ring[k]))
        prev_w_ring = w_ring
        
        post_center = frame.pos + (eff_u + 0.10) * frame.right
        p_h = 1.25
        pw, pd = 0.15, 0.15
        
        twist_rad = math.radians(30.0) if is_crash_zone else 0.0
        r_post = frame.right * math.cos(twist_rad) + frame.tangent * math.sin(twist_rad)
        t_post = -frame.right * math.sin(twist_rad) + frame.tangent * math.cos(twist_rad)
        
        p_b0 = post_center - (pw / 2.0) * r_post - (pd / 2.0) * t_post - 0.4 * frame.normal
        p_b1 = post_center + (pw / 2.0) * r_post - (pd / 2.0) * t_post - 0.4 * frame.normal
        p_b2 = post_center + (pw / 2.0) * r_post + (pd / 2.0) * t_post - 0.4 * frame.normal
        p_b3 = post_center - (pw / 2.0) * r_post + (pd / 2.0) * t_post - 0.4 * frame.normal
        
        p_t0 = p_b0 + (p_h + 0.4) * frame.normal
        p_t1 = p_b1 + (p_h + 0.4) * frame.normal
        p_t2 = p_b2 + (p_h + 0.4) * frame.normal
        p_t3 = p_b3 + (p_h + 0.4) * frame.normal
        
        vpb = [bm_p.verts.new(v) for v in [p_b0, p_b1, p_b2, p_b3]]
        vpt = [bm_p.verts.new(v) for v in [p_t0, p_t1, p_t2, p_t3]]
        for k in range(4):
            bm_p.faces.new((vpb[k], vpb[(k + 1) % 4], vpt[(k + 1) % 4], vpt[k]))
        bm_p.faces.new((vpt[0], vpt[3], vpt[2], vpt[1]))
        
        if i % 2 == 0 and not (28 <= i <= 32):
            foam_center = frame.pos + (eff_u + 0.35) * frame.right + 0.65 * frame.normal
            fw, fl, fh = 0.35, 1.2, 0.70
            
            fb0 = foam_center - (fw / 2.0) * frame.right - (fl / 2.0) * frame.tangent - (fh / 2.0) * frame.normal
            fb1 = foam_center + (fw / 2.0) * frame.right - (fl / 2.0) * frame.tangent - (fh / 2.0) * frame.normal
            fb2 = foam_center + (fw / 2.0) * frame.right + (fl / 2.0) * frame.tangent - (fh / 2.0) * frame.normal
            fb3 = foam_center - (fw / 2.0) * frame.right + (fl / 2.0) * frame.tangent - (fh / 2.0) * frame.normal
            
            ft0 = fb0 + fh * frame.normal
            ft1 = fb1 + fh * frame.normal
            ft2 = fb2 + fh * frame.normal
            ft3 = fb3 + fh * frame.normal
            
            vfb = [bm_f.verts.new(v) for v in [fb0, fb1, fb2, fb3]]
            vft = [bm_f.verts.new(v) for v in [ft0, ft1, ft2, ft3]]
            for k in range(4):
                bm_f.faces.new((vfb[k], vfb[(k + 1) % 4], vft[(k + 1) % 4], vft[k]))
            bm_f.faces.new((vft[0], vft[3], vft[2], vft[1]))
            
        if i % 3 == 0:
            fence_base = frame.pos + 12.0 * frame.right + 2.4 * frame.normal
            cant_rad = math.radians(15.0)
            fence_dir = (math.cos(cant_rad) * frame.normal - math.sin(cant_rad) * frame.right).normalized()
            fence_top = fence_base + 6.0 * fence_dir
            
            p_rad = 0.06
            v0 = bm_c.verts.new(fence_base - p_rad * frame.tangent)
            v1 = bm_c.verts.new(fence_base + p_rad * frame.tangent)
            v2 = bm_c.verts.new(fence_top + p_rad * frame.tangent)
            v3 = bm_c.verts.new(fence_top - p_rad * frame.tangent)
            bm_c.faces.new((v0, v1, v2, v3))
            
    bm_b.to_mesh(mesh_barriers)
    bm_b.free()
    bm_p.to_mesh(mesh_posts)
    bm_p.free()
    bm_f.to_mesh(mesh_foam)
    bm_f.free()
    bm_c.to_mesh(mesh_fence)
    bm_c.free()

build_safety_barriers()

# ==============================================================================
# 6. SECTOR 4 CHICANE BAFFLES & RETRACTABLE OBSTACLE HURDLES
# ==============================================================================

def build_chicane_and_hurdles():
    mesh_baffles = bpy.data.meshes.new("Chicane_Deflection_Baffles_Mesh")
    obj_baffles = bpy.data.objects.new("Chicane_Deflection_Baffles", mesh_baffles)
    link_obj(obj_baffles, col_obstacles)
    obj_baffles.data.materials.append(MAT_HAZARD_YELLOW)
    obj_baffles.data.materials.append(MAT_HAZARD_BLACK)
    obj_baffles.data.materials.append(MAT_STEEL_GANTRY)
    
    bm_b = bmesh.new()
    
    for b_idx in [16, 30]:
        frame = spline_frames[b_idx]
        baffle_center = frame.pos - 10.8 * frame.right + 0.1 * frame.normal
        
        bl, bh, bw = 2.8, 0.85, 0.70
        p_front = baffle_center - (bl / 2.0) * frame.tangent
        p_back_L = baffle_center + (bl / 2.0) * frame.tangent - (bw / 2.0) * frame.right
        p_back_R = baffle_center + (bl / 2.0) * frame.tangent + (bw / 2.0) * frame.right
        
        vf0 = bm_b.verts.new(p_front)
        vf1 = bm_b.verts.new(p_front + bh * frame.normal)
        vbL0 = bm_b.verts.new(p_back_L)
        vbL1 = bm_b.verts.new(p_back_L + bh * frame.normal)
        vbR0 = bm_b.verts.new(p_back_R)
        vbR1 = bm_b.verts.new(p_back_R + bh * frame.normal)
        
        f1 = bm_b.faces.new((vf0, vbL0, vbL1, vf1))
        f2 = bm_b.faces.new((vf0, vf1, vbR1, vbR0))
        f3 = bm_b.faces.new((vbL0, vbR0, vbR1, vbL1))
        f4 = bm_b.faces.new((vf1, vbL1, vbR1))
        f1.material_index = 0
        f2.material_index = 1
        
        for d_offset in [-0.2, +0.2]:
            d_start = baffle_center + (bl / 2.0) * frame.tangent + d_offset * frame.right + 0.4 * frame.normal
            d_end = d_start + 1.2 * frame.tangent
            v0 = bm_b.verts.new(d_start - 0.08 * frame.right)
            v1 = bm_b.verts.new(d_start + 0.08 * frame.right)
            v2 = bm_b.verts.new(d_end + 0.08 * frame.right)
            v3 = bm_b.verts.new(d_end - 0.08 * frame.right)
            fd = bm_b.faces.new((v0, v1, v2, v3))
            fd.material_index = 2
            
    bm_b.to_mesh(mesh_baffles)
    bm_b.free()
    
    # Retractable Kinetic Obstacle Hurdles along Straightaway
    mesh_hurdles = bpy.data.meshes.new("Kinetic_Obstacle_Hurdles_Mesh")
    obj_hurdles = bpy.data.objects.new("Kinetic_Obstacle_Hurdles", mesh_hurdles)
    link_obj(obj_hurdles, col_obstacles)
    obj_hurdles.data.materials.append(MAT_HAZARD_YELLOW)
    obj_hurdles.data.materials.append(MAT_HAZARD_BLACK)
    obj_hurdles.data.materials.append(MAT_STEEL_GANTRY)
    obj_hurdles.data.materials.append(MAT_LED_AMBER)
    
    bm_h = bmesh.new()
    
    for h_idx in [42, 52]:
        frame = spline_frames[h_idx]
        
        slot_start = frame.pos - 9.8 * frame.right + 0.02 * frame.normal
        slot_end = frame.pos + 5.6 * frame.right + 0.02 * frame.normal
        sw = 0.90
        
        v_s0 = bm_h.verts.new(slot_start - (sw / 2.0) * frame.tangent)
        v_s1 = bm_h.verts.new(slot_start + (sw / 2.0) * frame.tangent)
        v_s2 = bm_h.verts.new(slot_end + (sw / 2.0) * frame.tangent)
        v_s3 = bm_h.verts.new(slot_end - (sw / 2.0) * frame.tangent)
        f_slot = bm_h.faces.new((v_s0, v_s1, v_s2, v_s3))
        f_slot.material_index = 2
        
        gate_h = 1.8
        gate_thick = 0.35
        
        g_b0 = slot_start + 0.2 * frame.normal - (gate_thick / 2.0) * frame.tangent
        g_b1 = slot_start + 0.2 * frame.normal + (gate_thick / 2.0) * frame.tangent
        g_b2 = slot_end + 0.2 * frame.normal + (gate_thick / 2.0) * frame.tangent
        g_b3 = slot_end + 0.2 * frame.normal - (gate_thick / 2.0) * frame.tangent
        
        g_t0 = g_b0 + gate_h * frame.normal
        g_t1 = g_b1 + gate_h * frame.normal
        g_t2 = g_b2 + gate_h * frame.normal
        g_t3 = g_b3 + gate_h * frame.normal
        
        v_gb = [bm_h.verts.new(v) for v in [g_b0, g_b1, g_b2, g_b3]]
        v_gt = [bm_h.verts.new(v) for v in [g_t0, g_t1, g_t2, g_t3]]
        
        fg1 = bm_h.faces.new((v_gb[0], v_gb[1], v_gt[1], v_gt[0]))
        fg2 = bm_h.faces.new((v_gb[1], v_gb[2], v_gt[2], v_gt[1]))
        fg3 = bm_h.faces.new((v_gb[2], v_gb[3], v_gt[3], v_gt[2]))
        fg4 = bm_h.faces.new((v_gb[3], v_gb[0], v_gt[0], v_gt[3]))
        fg_top = bm_h.faces.new((v_gt[0], v_gt[1], v_gt[2], v_gt[3]))
        
        fg2.material_index = 0
        fg4.material_index = 1
        fg_top.material_index = 3
        
        for ped_pos in [slot_start - 0.8 * frame.right, slot_end + 0.8 * frame.right]:
            pw, pl, ph = 0.8, 1.2, 2.4
            pb0 = ped_pos - (pw / 2.0) * frame.right - (pl / 2.0) * frame.tangent
            pb1 = ped_pos + (pw / 2.0) * frame.right - (pl / 2.0) * frame.tangent
            pb2 = ped_pos + (pw / 2.0) * frame.right + (pl / 2.0) * frame.tangent
            pb3 = ped_pos - (pw / 2.0) * frame.right + (pl / 2.0) * frame.tangent
            
            pt0 = pb0 + ph * frame.normal
            pt1 = pb1 + ph * frame.normal
            pt2 = pb2 + ph * frame.normal
            pt3 = pb3 + ph * frame.normal
            
            vpb = [bm_h.verts.new(v) for v in [pb0, pb1, pb2, pb3]]
            vpt = [bm_h.verts.new(v) for v in [pt0, pt1, pt2, pt3]]
            for k in range(4):
                f_p = bm_h.faces.new((vpb[k], vpb[(k + 1) % 4], vpt[(k + 1) % 4], vpt[k]))
                f_p.material_index = 2
            f_ptop = bm_h.faces.new((vpt[0], vpt[3], vpt[2], vpt[1]))
            f_ptop.material_index = 3
            
    bm_h.to_mesh(mesh_hurdles)
    bm_h.free()

build_chicane_and_hurdles()

# ==============================================================================
# 7. BRUTALIST GRANDSTANDS & VIP SKYBOX (DARK FLOAT GLASS & WARM INTERIOR)
# ==============================================================================

def build_grandstands():
    # Grandstand sits along outer curve (X = +13.5 to +36m, Y = -15m to +78m)
    # Bleachers rise from Z = +1.5m to Z = +18m
    # The VIP Corporate Skybox sits high at Level 4 (X = +32 to +36m, Z = +19 to +23m)
    # With dark reflective blue-green float glass and warm tungsten interior backing
    mesh_stands = bpy.data.meshes.new("Brutalist_Grandstand_Concrete_Mesh")
    obj_stands = bpy.data.objects.new("Brutalist_Grandstand_Concrete", mesh_stands)
    link_obj(obj_stands, col_arch)
    obj_stands.data.materials.append(MAT_CONCRETE)
    obj_stands.data.materials.append(MAT_LED_AMBER)
    
    mesh_seats = bpy.data.meshes.new("Grandstand_Bucket_Seats_Mesh")
    obj_seats = bpy.data.objects.new("Grandstand_Bucket_Seats", mesh_seats)
    link_obj(obj_seats, col_arch)
    obj_seats.data.materials.append(MAT_CURB_RED)
    obj_seats.data.materials.append(MAT_ASPHALT_BASE)
    
    mesh_skybox = bpy.data.meshes.new("VIP_Corporate_Skybox_Mesh")
    obj_skybox = bpy.data.objects.new("VIP_Corporate_Skybox", mesh_skybox)
    link_obj(obj_skybox, col_arch)
    # Material slot 0: Dark reflective float glass (IOR 1.52)
    obj_skybox.data.materials.append(MAT_WINDOW_GLASS)
    # Material slot 1: Warm tungsten interior
    obj_skybox.data.materials.append(MAT_WINDOW_LIT)
    # Material slot 2: Architectural concrete mullions & slabs
    obj_skybox.data.materials.append(MAT_CONCRETE)
    obj_skybox.data.materials.append(MAT_STEEL_GANTRY)
    
    bm_s = bmesh.new()
    bm_seat = bmesh.new()
    bm_sky = bmesh.new()
    
    y_steps = [y for y in range(-15, 82, 4)]
    prev_tier_verts = None
    
    n_tiers = 22
    tier_depth = 0.85
    tier_height = 0.55
    
    for y_val in y_steps:
        closest_f = min(spline_frames, key=lambda f: abs(f.pos.y - y_val))
        base_x = closest_f.pos.x + 13.5
        base_z = closest_f.pos.z
        
        tier_verts = []
        curr_x = base_x
        curr_z = base_z
        
        v_c = bm_s.verts.new(Vector((curr_x, y_val, curr_z)))
        tier_verts.append(v_c)
        curr_x += 2.0
        v_c2 = bm_s.verts.new(Vector((curr_x, y_val, curr_z)))
        tier_verts.append(v_c2)
        
        for t in range(n_tiers):
            curr_z += tier_height
            v_riser = bm_s.verts.new(Vector((curr_x, y_val, curr_z)))
            curr_x += tier_depth
            v_tread = bm_s.verts.new(Vector((curr_x, y_val, curr_z)))
            tier_verts.append(v_riser)
            tier_verts.append(v_tread)
            
            if t < 6:
                seat_x = curr_x - tier_depth * 0.5
                seat_y = y_val
                seat_z = curr_z
                
                sw, sl, sh = 0.45, 0.45, 0.38
                sb0 = Vector((seat_x - sw/2, seat_y - sl/2, seat_z))
                sb1 = Vector((seat_x + sw/2, seat_y - sl/2, seat_z))
                sb2 = Vector((seat_x + sw/2, seat_y + sl/2, seat_z))
                sb3 = Vector((seat_x - sw/2, seat_y + sl/2, seat_z))
                st_back = Vector((seat_x + sw/2, seat_y, seat_z + sh))
                
                vs0 = bm_seat.verts.new(sb0)
                vs1 = bm_seat.verts.new(sb1)
                vs2 = bm_seat.verts.new(sb2)
                vs3 = bm_seat.verts.new(sb3)
                v_back = bm_seat.verts.new(st_back)
                
                fs = bm_seat.faces.new((vs0, vs1, vs2, vs3))
                fbk = bm_seat.faces.new((vs1, vs2, v_back))
                mat_idx = 0 if (t + y_val // 2) % 2 == 0 else 1
                fs.material_index = mat_idx
                fbk.material_index = mat_idx
                
        v_back_top = bm_s.verts.new(Vector((curr_x + 2.5, y_val, curr_z + 1.5)))
        v_back_bot = bm_s.verts.new(Vector((curr_x + 2.5, y_val, -2.0)))
        tier_verts.append(v_back_top)
        tier_verts.append(v_back_bot)
        
        if prev_tier_verts:
            for k in range(len(tier_verts) - 1):
                bm_s.faces.new((prev_tier_verts[k], prev_tier_verts[k + 1], tier_verts[k + 1], tier_verts[k]))
        prev_tier_verts = tier_verts
        
    bm_s.to_mesh(mesh_stands)
    bm_s.free()
    bm_seat.to_mesh(mesh_seats)
    bm_seat.free()
    
    # Triangular Concrete Cantilever Shear Walls
    mesh_pylons = bpy.data.meshes.new("Grandstand_Shear_Walls_Mesh")
    obj_pylons = bpy.data.objects.new("Grandstand_Shear_Walls", mesh_pylons)
    link_obj(obj_pylons, col_arch)
    obj_pylons.data.materials.append(MAT_CONCRETE)
    
    bm_py = bmesh.new()
    pylon_y_coords = [-10.0, +10.0, +30.0, +50.0, +70.0]
    for py in pylon_y_coords:
        closest_f = min(spline_frames, key=lambda f: abs(f.pos.y - py))
        bx = closest_f.pos.x + 13.5
        bz = closest_f.pos.z
        
        pw = 1.2
        p0 = Vector((bx, py - pw/2, -2.0))
        p1 = Vector((bx + 24.0, py - pw/2, -2.0))
        p2 = Vector((bx + 24.0, py - pw/2, bz + 16.0))
        
        q0 = Vector((bx, py + pw/2, -2.0))
        q1 = Vector((bx + 24.0, py + pw/2, -2.0))
        q2 = Vector((bx + 24.0, py + pw/2, bz + 16.0))
        
        vp = [bm_py.verts.new(v) for v in [p0, p1, p2, q0, q1, q2]]
        bm_py.faces.new((vp[0], vp[1], vp[2]))
        bm_py.faces.new((vp[3], vp[5], vp[4]))
        bm_py.faces.new((vp[0], vp[3], vp[4], vp[1]))
        bm_py.faces.new((vp[1], vp[4], vp[5], vp[2]))
        bm_py.faces.new((vp[2], vp[5], vp[3], vp[0]))
        
    bm_py.to_mesh(mesh_pylons)
    bm_py.free()
    
    # Level 4 Corporate VIP Skybox Ribbon (Perched high at Z = +19m to +23m)
    # Front is dark reflective glass, interior rear is warm tungsten
    prev_sky_ring = None
    for y_val in range(-10, 75, 4):
        closest_f = min(spline_frames, key=lambda f: abs(f.pos.y - y_val))
        sky_x = closest_f.pos.x + 33.0
        sky_z = closest_f.pos.z + 18.5
        
        sw, sh = 4.0, 3.4
        s0 = Vector((sky_x - sw/2, y_val, sky_z))
        s1 = Vector((sky_x + sw/2, y_val, sky_z))
        s2 = Vector((sky_x + sw/2, y_val, sky_z + sh))
        s3 = Vector((sky_x - sw/2, y_val, sky_z + sh))
        
        ring = [bm_sky.verts.new(v) for v in [s0, s1, s2, s3]]
        if prev_sky_ring:
            f_floor = bm_sky.faces.new((prev_sky_ring[0], prev_sky_ring[1], ring[1], ring[0]))
            f_back = bm_sky.faces.new((prev_sky_ring[1], prev_sky_ring[2], ring[2], ring[1]))
            f_roof = bm_sky.faces.new((prev_sky_ring[2], prev_sky_ring[3], ring[3], ring[2]))
            f_glass = bm_sky.faces.new((prev_sky_ring[3], prev_sky_ring[0], ring[0], ring[3]))
            
            f_floor.material_index = 2  # concrete floor
            f_back.material_index = 1   # warm tungsten lit interior wall
            f_roof.material_index = 3   # steel roof
            f_glass.material_index = 0  # dark reflective float glass
            
        prev_sky_ring = ring
        
    bm_sky.to_mesh(mesh_skybox)
    bm_sky.free()

build_grandstands()

# ==============================================================================
# 8. FOUR 28M STADIUM LIGHTING GANTRIES & XENON FLOODLIGHT PODS
# ==============================================================================

def build_lighting_gantries():
    arch_positions = [
        (-45.0, "Gantry_Arch_1_Turn4A"),
        (-18.0, "Gantry_Arch_2_Turn4B"),
        (+25.0, "Gantry_Arch_3_Bowl"),
        (+65.0, "Gantry_Arch_4_Viaduct"),
    ]
    
    mesh_gantries = bpy.data.meshes.new("Lighting_Gantry_Spaceframes_Mesh")
    obj_gantries = bpy.data.objects.new("Lighting_Gantry_Spaceframes", mesh_gantries)
    link_obj(obj_gantries, col_gantries)
    obj_gantries.data.materials.append(MAT_STEEL_GANTRY)
    obj_gantries.data.materials.append(MAT_LED_AMBER)
    obj_gantries.data.materials.append(MAT_LED_GREEN)
    
    bm_g = bmesh.new()
    
    for g_y, g_name in arch_positions:
        closest_f = min(spline_frames, key=lambda f: abs(f.pos.y - g_y))
        
        span = 36.0
        h_clear = 28.0
        
        left_base = closest_f.pos - (span / 2.0) * closest_f.right - 1.0 * closest_f.normal
        right_base = closest_f.pos + (span / 2.0) * closest_f.right - 1.0 * closest_f.normal
        
        n_arch_pts = 12
        arch_pts_L = []
        arch_pts_R = []
        
        for k in range(n_arch_pts + 1):
            theta = math.pi * k / n_arch_pts
            u_coord = -(span / 2.0) * math.cos(theta)
            h_coord = h_clear * math.sin(theta)
            
            p_center = closest_f.pos + u_coord * closest_f.right + h_coord * closest_f.normal
            p_L = p_center - 0.8 * closest_f.tangent
            p_R = p_center + 0.8 * closest_f.tangent
            arch_pts_L.append(p_L)
            arch_pts_R.append(p_R)
            
        chord_rad = 0.20
        for k in range(n_arch_pts):
            pA = arch_pts_L[k]
            pB = arch_pts_L[k + 1]
            pC = arch_pts_R[k]
            pD = arch_pts_R[k + 1]
            
            vA = bm_g.verts.new(pA - chord_rad * closest_f.normal)
            vB = bm_g.verts.new(pB - chord_rad * closest_f.normal)
            vC = bm_g.verts.new(pB + chord_rad * closest_f.normal)
            vD = bm_g.verts.new(pA + chord_rad * closest_f.normal)
            bm_g.faces.new((vA, vB, vC, vD))
            
            vw0 = bm_g.verts.new(pA)
            vw1 = bm_g.verts.new(pD)
            vw2 = bm_g.verts.new(pD + 0.15 * closest_f.normal)
            vw3 = bm_g.verts.new(pA + 0.15 * closest_f.normal)
            bm_g.faces.new((vw0, vw1, vw2, vw3))
            
        catwalk_w = 0.8
        for k in range(2, n_arch_pts - 1):
            p_mid = 0.5 * (arch_pts_L[k] + arch_pts_R[k]) - 0.4 * closest_f.normal
            p_next = 0.5 * (arch_pts_L[k + 1] + arch_pts_R[k + 1]) - 0.4 * closest_f.normal
            
            vc0 = bm_g.verts.new(p_mid - (catwalk_w / 2) * closest_f.tangent)
            vc1 = bm_g.verts.new(p_mid + (catwalk_w / 2) * closest_f.tangent)
            vc2 = bm_g.verts.new(p_next + (catwalk_w / 2) * closest_f.tangent)
            vc3 = bm_g.verts.new(p_next - (catwalk_w / 2) * closest_f.tangent)
            bm_g.faces.new((vc0, vc1, vc2, vc3))
            
        p_center_apex = closest_f.pos + (h_clear - 2.5) * closest_f.normal
        sb_w, sb_h = 2.4, 1.2
        vb0 = bm_g.verts.new(p_center_apex - (sb_w / 2) * closest_f.right - (sb_h / 2) * closest_f.normal)
        vb1 = bm_g.verts.new(p_center_apex + (sb_w / 2) * closest_f.right - (sb_h / 2) * closest_f.normal)
        vb2 = bm_g.verts.new(p_center_apex + (sb_w / 2) * closest_f.right + (sb_h / 2) * closest_f.normal)
        vb3 = bm_g.verts.new(p_center_apex - (sb_w / 2) * closest_f.right + (sb_h / 2) * closest_f.normal)
        f_board = bm_g.faces.new((vb0, vb1, vb2, vb3))
        f_board.material_index = 1
        
        # Clustered Xenon Floodlights
        pod_targets = [
            ("Left", -7.0, closest_f.pos - 7.0 * closest_f.right),
            ("Center", 0.0, closest_f.pos + 0.0 * closest_f.right),
            ("Right", +7.0, closest_f.pos + 7.0 * closest_f.right),
        ]
        
        for p_name, u_pos, target_pos in pod_targets:
            pod_loc = closest_f.pos + u_pos * closest_f.right + (h_clear - 1.5) * closest_f.normal
            
            cowl_w, cowl_l = 1.4, 0.8
            vcw0 = bm_g.verts.new(pod_loc - (cowl_w / 2) * closest_f.right - (cowl_l / 2) * closest_f.tangent)
            vcw1 = bm_g.verts.new(pod_loc + (cowl_w / 2) * closest_f.right - (cowl_l / 2) * closest_f.tangent)
            vcw2 = bm_g.verts.new(pod_loc + (cowl_w / 2) * closest_f.right + (cowl_l / 2) * closest_f.tangent)
            vcw3 = bm_g.verts.new(pod_loc - (cowl_w / 2) * closest_f.right + (cowl_l / 2) * closest_f.tangent)
            bm_g.faces.new((vcw0, vcw1, vcw2, vcw3))
            
            light_data = bpy.data.lights.new(name=f"Xenon_Spot_{g_name}_{p_name}", type='SPOT')
            light_data.color = (0.95, 0.98, 1.0)
            light_data.energy = 65000.0
            light_data.spot_size = math.radians(40.0)
            light_data.spot_blend = 0.40
            light_data.shadow_soft_size = 0.6
            
            light_obj = bpy.data.objects.new(f"Xenon_Light_{g_name}_{p_name}", light_data)
            link_obj(light_obj, col_lighting)
            light_obj.location = pod_loc
            
            dir_vec = (target_pos - pod_loc).normalized()
            rot_quat = Vector((0, 0, -1)).rotation_difference(dir_vec)
            light_obj.rotation_euler = rot_quat.to_euler()
            
    bm_g.to_mesh(mesh_gantries)
    bm_g.free()

build_lighting_gantries()

# ==============================================================================
# 9. TURN 4B MARSHAL BUNKER (HERO VANTAGE POINT)
# ==============================================================================

def build_marshal_bunker():
    mesh_bunker = bpy.data.meshes.new("Marshal_Bunker_Turn4B_Mesh")
    obj_bunker = bpy.data.objects.new("Marshal_Bunker_Turn4B", mesh_bunker)
    link_obj(obj_bunker, col_bunker)
    obj_bunker.data.materials.append(MAT_CONCRETE)
    obj_bunker.data.materials.append(MAT_STEEL_GANTRY)
    obj_bunker.data.materials.append(MAT_HAZARD_YELLOW)
    obj_bunker.data.materials.append(MAT_LED_AMBER)
    
    bm = bmesh.new()
    
    bx, by, bz = 4.80, -18.20, 1.95
    bw, bl, bh = 3.6, 3.6, 2.8
    b_base_z = 0.2
    
    v_b0 = bm.verts.new(Vector((bx - bw/2, by - bl/2, b_base_z)))
    v_b1 = bm.verts.new(Vector((bx + bw/2, by - bl/2, b_base_z)))
    v_b2 = bm.verts.new(Vector((bx + bw/2, by + bl/2, b_base_z)))
    v_b3 = bm.verts.new(Vector((bx - bw/2, by + bl/2, b_base_z)))
    
    v_t0 = bm.verts.new(Vector((bx - bw/2, by - bl/2, b_base_z + bh)))
    v_t1 = bm.verts.new(Vector((bx + bw/2, by - bl/2, b_base_z + bh)))
    v_t2 = bm.verts.new(Vector((bx + bw/2, by + bl/2, b_base_z + bh)))
    v_t3 = bm.verts.new(Vector((bx - bw/2, by + bl/2, b_base_z + bh)))
    
    f_roof = bm.faces.new((v_t0, v_t1, v_t2, v_t3))
    f_roof.material_index = 0
    
    bm.faces.new((v_b1, v_b2, v_t2, v_t1))
    bm.faces.new((v_b2, v_b3, v_t3, v_t2))
    bm.faces.new((v_b3, v_b0, v_t0, v_t3))
    
    v_slit_bot_L = bm.verts.new(Vector((bx - 1.2, by - bl/2, 1.78)))
    v_slit_bot_R = bm.verts.new(Vector((bx + 1.2, by - bl/2, 1.78)))
    bm.faces.new((v_b0, v_slit_bot_L, v_slit_bot_R, v_b1))
    
    v_slit_top_L = bm.verts.new(Vector((bx - 1.2, by - bl/2 - 0.25, 2.18)))
    v_slit_top_R = bm.verts.new(Vector((bx + 1.2, by - bl/2 - 0.25, 2.18)))
    f_visor = bm.faces.new((v_slit_top_L, v_slit_top_R, v_t1, v_t0))
    f_visor.material_index = 1
    
    gate_w, gate_h = 1.4, 2.0
    vg0 = bm.verts.new(Vector((bx + 1.2, by - bl/2, b_base_z)))
    vg1 = bm.verts.new(Vector((bx + 1.2 + gate_w, by - bl/2, b_base_z)))
    vg2 = bm.verts.new(Vector((bx + 1.2 + gate_w, by - bl/2, b_base_z + gate_h)))
    vg3 = bm.verts.new(Vector((bx + 1.2, by - bl/2, b_base_z + gate_h)))
    f_gate = bm.faces.new((vg0, vg1, vg2, vg3))
    f_gate.material_index = 2
    
    for fe_x in [bx - 0.8, bx - 0.3]:
        for cz in [0.0, 0.85]:
            v_fe0 = bm.verts.new(Vector((fe_x - 0.15, by - 1.2, cz + 0.15)))
            v_fe1 = bm.verts.new(Vector((fe_x + 0.15, by - 1.2, cz + 0.15)))
            v_fe2 = bm.verts.new(Vector((fe_x + 0.15, by - 0.9, cz + 0.15)))
            v_fe3 = bm.verts.new(Vector((fe_x - 0.15, by - 0.9, cz + 0.15)))
            if cz > 0.0:
                f_fe = bm.faces.new((v_fe0, v_fe1, v_fe2, v_fe3))
                f_fe.material_index = 2
                
    v_bec0 = bm.verts.new(Vector((bx - 0.2, by, b_base_z + bh)))
    v_bec1 = bm.verts.new(Vector((bx + 0.2, by, b_base_z + bh)))
    v_bec2 = bm.verts.new(Vector((bx + 0.2, by, b_base_z + bh + 0.45)))
    v_bec3 = bm.verts.new(Vector((bx - 0.2, by, b_base_z + bh + 0.45)))
    f_bec = bm.faces.new((v_bec0, v_bec1, v_bec2, v_bec3))
    f_bec.material_index = 3
    
    beacon_light = bpy.data.lights.new(name="Bunker_Beacon_Light", type='POINT')
    beacon_light.color = (1.0, 0.55, 0.0)
    beacon_light.energy = 800.0
    beacon_light.shadow_soft_size = 0.2
    beacon_obj = bpy.data.objects.new("Bunker_Beacon_Light", beacon_light)
    link_obj(beacon_obj, col_lighting)
    beacon_obj.location = Vector((bx, by, b_base_z + bh + 0.5))
    
    bm.to_mesh(mesh_bunker)
    bm.free()

build_marshal_bunker()

# ==============================================================================
# 10. TURN 4B FORENSIC CRASH SCENE
# ==============================================================================

def build_crash_forensics():
    mesh_beads = bpy.data.meshes.new("Crash_Foam_Beads_Mesh")
    obj_beads = bpy.data.objects.new("Crash_Foam_Beads", mesh_beads)
    link_obj(obj_beads, col_forensics)
    obj_beads.data.materials.append(MAT_SAFER_FOAM)
    
    bm_beads = bmesh.new()
    for _ in range(120):
        bx = random.uniform(2.5, 4.8)
        by = random.uniform(-20.5, -15.5)
        bz = 1.45 + random.uniform(0.005, 0.02)
        r = random.uniform(0.015, 0.035)
        o0 = Vector((bx - r, by, bz))
        o1 = Vector((bx + r, by, bz))
        o2 = Vector((bx, by - r, bz))
        o3 = Vector((bx, by + r, bz))
        o4 = Vector((bx, by, bz + r))
        vo = [bm_beads.verts.new(v) for v in [o0, o1, o2, o3, o4]]
        bm_beads.faces.new((vo[0], vo[2], vo[4]))
        bm_beads.faces.new((vo[2], vo[1], vo[4]))
        bm_beads.faces.new((vo[1], vo[3], vo[4]))
        bm_beads.faces.new((vo[3], vo[0], vo[4]))
        
    bm_beads.to_mesh(mesh_beads)
    bm_beads.free()
    
    mesh_carbon = bpy.data.meshes.new("Crash_Carbon_Shards_Mesh")
    obj_carbon = bpy.data.objects.new("Crash_Carbon_Shards", mesh_carbon)
    link_obj(obj_carbon, col_forensics)
    obj_carbon.data.materials.append(MAT_CARBON_FIBER)
    
    bm_c = bmesh.new()
    ep_center = Vector((1.8, -17.5, 1.46))
    ep_w, ep_l = 0.32, 0.75
    ve0 = bm_c.verts.new(ep_center - Vector((ep_w/2, ep_l/2, 0)))
    ve1 = bm_c.verts.new(ep_center + Vector((ep_w/2, -ep_l/2, 0.03)))
    ve2 = bm_c.verts.new(ep_center + Vector((ep_w/2, ep_l/2, 0.05)))
    ve3 = bm_c.verts.new(ep_center - Vector((ep_w/2, ep_l/2, 0.02)))
    bm_c.faces.new((ve0, ve1, ve2, ve3))
    
    for _ in range(35):
        cx = random.uniform(0.5, 4.2)
        cy = random.uniform(-20.5, -16.0)
        cz = 1.45 + random.uniform(0.005, 0.015)
        sw = random.uniform(0.05, 0.18)
        sl = random.uniform(0.08, 0.28)
        rot = random.uniform(0, math.pi * 2)
        dx = math.cos(rot) * sw
        dy = math.sin(rot) * sl
        
        vc0 = bm_c.verts.new(Vector((cx - dx, cy - dy, cz)))
        vc1 = bm_c.verts.new(Vector((cx + dx, cy - dy, cz)))
        vc2 = bm_c.verts.new(Vector((cx, cy + dy, cz + 0.01)))
        bm_c.faces.new((vc0, vc1, vc2))
        
    bm_c.to_mesh(mesh_carbon)
    bm_c.free()
    
    mesh_powder = bpy.data.meshes.new("Crash_Extinguisher_Powder_Mesh")
    obj_powder = bpy.data.objects.new("Crash_Extinguisher_Powder", mesh_powder)
    link_obj(obj_powder, col_forensics)
    obj_powder.data.materials.append(MAT_FIRE_POWDER)
    
    bm_p = bmesh.new()
    fan_origin = Vector((4.6, -18.2, 1.46))
    n_fan_pts = 10
    fan_verts = [bm_p.verts.new(fan_origin)]
    
    for k in range(n_fan_pts):
        ang = math.radians(110.0 + k * 14.0)
        radius = random.uniform(4.5, 6.8)
        px = fan_origin.x - radius * math.sin(ang)
        py = fan_origin.y + radius * math.cos(ang)
        pz = 1.445
        fan_verts.append(bm_p.verts.new(Vector((px, py, pz))))
        
    for k in range(1, n_fan_pts):
        bm_p.faces.new((fan_verts[0], fan_verts[k], fan_verts[k + 1]))
        
    bm_p.to_mesh(mesh_powder)
    bm_p.free()
    
    mesh_skid = bpy.data.meshes.new("Crash_Lockup_Skidmarks_Mesh")
    obj_skid = bpy.data.objects.new("Crash_Lockup_Skidmarks", mesh_skid)
    link_obj(obj_skid, col_forensics)
    obj_skid.data.materials.append(MAT_ASPHALT_GROOVE)
    
    bm_skid = bmesh.new()
    skid_samples = [f for f in spline_frames if -42.0 <= f.pos.y <= -16.5]
    for tire_u in [-0.9, +0.9]:
        prev_skid = None
        for frame in skid_samples:
            t_progress = (frame.pos.y - (-42.0)) / 25.5
            curv_u = -1.2 + (11.0 - (-1.2)) * (t_progress ** 2.2) + tire_u
            
            p_skid = frame.pos + curv_u * frame.right + 0.015 * frame.normal
            sw = 0.35
            v0 = bm_skid.verts.new(p_skid - (sw / 2.0) * frame.right)
            v1 = bm_skid.verts.new(p_skid + (sw / 2.0) * frame.right)
            if prev_skid:
                bm_skid.faces.new((prev_skid[0], prev_skid[1], v1, v0))
            prev_skid = [v0, v1]
            
    bm_skid.to_mesh(mesh_skid)
    bm_skid.free()

build_crash_forensics()

# ==============================================================================
# 11. DENSE CYBERNETIC MEGACITY SKYLINE (ROOTED TO BEDROCK PLATEAU DOWN TO Z=-5M)
# ==============================================================================

def build_megacity_skyline():
    # Towers now extend down to Z = -5.0m, anchored into the mountainous plateau
    # Completely eliminating any floating void!
    mesh_city = bpy.data.meshes.new("Megacity_Skyline_Mesh")
    obj_city = bpy.data.objects.new("Megacity_Skyline", mesh_city)
    link_obj(obj_city, col_backdrop)
    obj_city.data.materials.append(MAT_ASPHALT_BASE)
    obj_city.data.materials.append(MAT_WINDOW_LIT)
    obj_city.data.materials.append(MAT_LED_AMBER)
    obj_city.data.materials.append(MAT_CONCRETE)
    
    bm_c = bmesh.new()
    
    cluster_configs = [
        # (x, y, base_w, base_d, total_h, n_setbacks)
        (-60.0, 142.0, 18.0, 16.0, 75.0, 3),
        (-46.0, 148.0, 16.0, 15.0, 92.0, 4),
        (-34.0, 138.0, 15.0, 14.0, 80.0, 3),
        (-22.0, 145.0, 20.0, 18.0, 105.0, 4),
        (-10.0, 138.0, 16.0, 15.0, 88.0, 3),
        (0.0,   146.0, 24.0, 18.0, 118.0, 5),  # Hero central spire
        (+12.0, 140.0, 18.0, 16.0, 96.0, 4),
        (+24.0, 148.0, 21.0, 17.0, 110.0, 4),
        (+36.0, 142.0, 16.0, 15.0, 85.0, 3),
        (+48.0, 146.0, 19.0, 16.0, 100.0, 4),
        (+60.0, 138.0, 15.0, 15.0, 78.0, 3),
        (-52.0, 155.0, 16.0, 15.0, 70.0, 3),
        (-28.0, 158.0, 18.0, 16.0, 95.0, 4),
        (-5.0,  160.0, 20.0, 18.0, 108.0, 4),
        (+18.0, 158.0, 19.0, 16.0, 102.0, 4),
        (+40.0, 156.0, 17.0, 15.0, 88.0, 3),
    ]
    
    for tx, ty, tw, td, th, n_tiers in cluster_configs:
        curr_z = -5.0  # Deep root into bedrock ridge (ZERO floating gap!)
        curr_w = tw
        curr_d = td
        tier_h = (th - (-5.0)) / n_tiers
        
        for tier in range(n_tiers):
            b0 = Vector((tx - curr_w/2, ty - curr_d/2, curr_z))
            b1 = Vector((tx + curr_w/2, ty - curr_d/2, curr_z))
            b2 = Vector((tx + curr_w/2, ty + curr_d/2, curr_z))
            b3 = Vector((tx - curr_w/2, ty + curr_d/2, curr_z))
            
            t0 = b0 + Vector((0, 0, tier_h))
            t1 = b1 + Vector((0, 0, tier_h))
            t2 = b2 + Vector((0, 0, tier_h))
            t3 = b3 + Vector((0, 0, tier_h))
            
            vb = [bm_c.verts.new(v) for v in [b0, b1, b2, b3]]
            vt = [bm_c.verts.new(v) for v in [t0, t1, t2, t3]]
            
            for k in range(4):
                f = bm_c.faces.new((vb[k], vb[(k + 1) % 4], vt[(k + 1) % 4], vt[k]))
                f.material_index = 0
            f_top = bm_c.faces.new((vt[0], vt[3], vt[2], vt[1]))
            f_top.material_index = 3
            
            if curr_z > 15.0:
                n_bands = max(1, int(tier_h // 4.5))
                for b in range(n_bands):
                    wz = curr_z + b * 4.5 + 0.8
                    wb0 = bm_c.verts.new(Vector((tx - curr_w/2 + 0.6, ty - curr_d/2 - 0.1, wz)))
                    wb1 = bm_c.verts.new(Vector((tx + curr_w/2 - 0.6, ty - curr_d/2 - 0.1, wz)))
                    wb2 = bm_c.verts.new(Vector((tx + curr_w/2 - 0.6, ty - curr_d/2 - 0.1, wz + 1.8)))
                    wb3 = bm_c.verts.new(Vector((tx - curr_w/2 + 0.6, ty - curr_d/2 - 0.1, wz + 1.8)))
                    fw = bm_c.faces.new((wb0, wb1, wb2, wb3))
                    fw.material_index = 1
                    
            curr_z += tier_h
            curr_w *= 0.82
            curr_d *= 0.82
            
        antenna_h = random.uniform(14.0, 24.0)
        va0 = bm_c.verts.new(Vector((tx - 0.25, ty, curr_z)))
        va1 = bm_c.verts.new(Vector((tx + 0.25, ty, curr_z)))
        va2 = bm_c.verts.new(Vector((tx + 0.25, ty, curr_z + antenna_h)))
        va3 = bm_c.verts.new(Vector((tx - 0.25, ty, curr_z + antenna_h)))
        fa = bm_c.faces.new((va0, va1, va2, va3))
        fa.material_index = 2
        
    bm_c.to_mesh(mesh_city)
    bm_c.free()

build_megacity_skyline()

# ==============================================================================
# 12. NOCTURNAL POST-RAIN GRAND PRIX LIGHTING
# ==============================================================================

def setup_lighting_and_atmosphere():
    world = scene.world
    if not world:
        world = bpy.data.worlds.new("Crucible_World")
        scene.world = world
    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()
    
    w_out = w_nodes.new("ShaderNodeOutputWorld")
    w_bg = w_nodes.new("ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.005, 0.010, 0.025, 1.0)
    w_bg.inputs["Strength"].default_value = 0.35
    w_links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])
    
    # Very subtle cool moonlight fill (0.04 strength)
    sun_data = bpy.data.lights.new(name="Caldera_Moon_Fill", type='SUN')
    sun_data.color = (0.45, 0.60, 0.90)
    sun_data.energy = 0.04
    sun_obj = bpy.data.objects.new("Caldera_Moon_Fill", sun_data)
    link_obj(sun_obj, col_lighting)
    sun_obj.rotation_euler = (math.radians(65.0), math.radians(10.0), math.radians(-40.0))
    
    # Grandstand concourse warm fill lamps
    for gs_y in [-5.0, 25.0, 55.0]:
        gs_light_data = bpy.data.lights.new(name=f"Grandstand_Concourse_Light_{int(gs_y)}", type='SPOT')
        gs_light_data.color = (1.0, 0.88, 0.70)
        gs_light_data.energy = 6000.0
        gs_light_data.spot_size = math.radians(55.0)
        gs_light_data.spot_blend = 0.5
        gs_light_obj = bpy.data.objects.new(f"Grandstand_Concourse_Light_{int(gs_y)}", gs_light_data)
        link_obj(gs_light_obj, col_lighting)
        gs_light_obj.location = Vector((32.0, gs_y, 22.0))
        gs_light_obj.rotation_euler = (math.radians(110.0), math.radians(15.0), math.radians(-70.0))
        
    # Principled Volume Fog container (confined strictly inside the arena basin above Z = -1.0m)
    vol_mesh = bpy.data.meshes.new("Atmospheric_Volume_Mesh")
    vol_obj = bpy.data.objects.new("Atmospheric_Volume", vol_mesh)
    link_obj(vol_obj, col_lighting)
    
    bm_v = bmesh.new()
    bmesh.ops.create_cube(bm_v, size=1.0)
    bm_v.to_mesh(vol_mesh)
    bm_v.free()
    
    vol_obj.location = Vector((0.0, 25.0, 16.0))
    vol_obj.scale = Vector((110.0, 130.0, 30.0))
    
    mat_vol = bpy.data.materials.new("Principled_Volume_Material")
    v_nodes = mat_vol.node_tree.nodes
    v_links = mat_vol.node_tree.links
    v_nodes.clear()
    
    v_out = v_nodes.new("ShaderNodeOutputMaterial")
    v_pvol = v_nodes.new("ShaderNodeVolumePrincipled")
    v_pvol.inputs["Density"].default_value = 0.003
    v_pvol.inputs["Anisotropy"].default_value = 0.45
    v_pvol.inputs["Color"].default_value = (0.75, 0.85, 1.0, 1.0)
    v_links.new(v_pvol.outputs["Volume"], v_out.inputs["Volume"])
    vol_obj.data.materials.append(mat_vol)

setup_lighting_and_atmosphere()

# ==============================================================================
# 13. CINEMATIC CAMERA CHOREOGRAPHY & HERO FRAMING
# ==============================================================================

def setup_cameras():
    # 1. HERO CAMERA: "The Marshal Bunker Apex" (Primary Composition)
    # Location: X = +4.80m, Y = -18.20m, Z = +1.95m (Inside Turn 4B bunker viewing opening)
    cam_hero_data = bpy.data.cameras.new("Hero_Marshal_Bunker_Cam")
    cam_hero_data.lens = 24.0
    cam_hero_data.sensor_width = 36.0
    cam_hero_data.sensor_height = 24.0
    cam_hero_data.dof.use_dof = True
    cam_hero_data.dof.focus_distance = 14.5
    cam_hero_data.dof.aperture_fstop = 2.8
    
    hero_cam = bpy.data.objects.new("Hero_Marshal_Bunker_Cam", cam_hero_data)
    link_obj(hero_cam, col_cameras)
    hero_cam.location = Vector((4.80, -18.20, 1.95))
    
    # Aim diagonally across Turn 4B toward 35 deg banking and viaduct crest
    target_focal = Vector((-4.0, 48.0, 7.5))
    forward = (target_focal - hero_cam.location).normalized()
    up = Vector((0, 0, 1))
    right = forward.cross(up).normalized()
    actual_up = right.cross(forward).normalized()
    
    R = Matrix((
        (right.x, actual_up.x, -forward.x),
        (right.y, actual_up.y, -forward.y),
        (right.z, actual_up.z, -forward.z)
    ))
    roll_mat = Matrix.Rotation(math.radians(3.5), 3, -forward)
    R = roll_mat @ R
    hero_cam.rotation_euler = R.to_euler()
    
    scene.camera = hero_cam
    
    # 2. Shot B: "The Spark Valley - Viaduct Deck Low"
    cam_b_data = bpy.data.cameras.new("Cam_Viaduct_Low")
    cam_b_data.lens = 50.0
    cam_b = bpy.data.objects.new("Cam_Viaduct_Low", cam_b_data)
    link_obj(cam_b, col_cameras)
    cam_b.location = Vector((-5.0, 68.0, 8.2))
    cam_b.rotation_euler = (math.radians(78.0), 0.0, math.radians(-175.0))
    
    # 3. Shot C: "The Chicane Chicanery"
    cam_c_data = bpy.data.cameras.new("Cam_Chicane_Tele")
    cam_c_data.lens = 85.0
    cam_c = bpy.data.objects.new("Cam_Chicane_Tele", cam_c_data)
    link_obj(cam_c, col_cameras)
    cam_c.location = Vector((18.0, -28.0, 12.0))
    cam_c.rotation_euler = (math.radians(65.0), 0.0, math.radians(-125.0))

setup_cameras()

# ==============================================================================
# 14. EXPORT DELIVERABLE (.BLEND)
# ==============================================================================

print("Scene construction complete. Exporting scene.blend...")
st.export_blend("scene.blend")
print("Successfully generated and saved scene.blend!")
