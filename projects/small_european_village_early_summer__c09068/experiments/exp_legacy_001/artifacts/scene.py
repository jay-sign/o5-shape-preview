"""
L'Estival - Early Summer European Hillside Village
Cozy Hand-Painted Anime / Studio Ghibli Painterly Realism
Blender 5.0 Production Scene Script
"""

import bpy
import bmesh
import math
from mathutils import Vector, Euler, Matrix
import random
import shape_tools as st

def run():
    print("==========================================================")
    print(" Starting L'Estival - Early Summer Village Scene Build... ")
    print("==========================================================")
    
    st.reset()
    random.seed(42)

    # ---------------------------------------------------------
    # 1. COLLECTIONS
    # ---------------------------------------------------------
    col_terrain = st.ensure_collection("ENV_TERRAIN")
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_veg = st.ensure_collection("ENV_VEGETATION")
    col_env = st.ensure_collection("ENV_ENVIRONMENT")
    col_lights = st.ensure_collection("ENV_LIGHTING")

    # ---------------------------------------------------------
    # 2. TOPOGRAPHY & S-CURVE ROAD MODEL
    # ---------------------------------------------------------
    def road_center_x(y):
        if y < 3.0:
            return 0.10 * math.sin(y * 0.45)
        elif y < 14.0:
            t = (y - 3.0) / 11.0
            return 0.10 * math.sin(1.35) * (1.0 - t) + (-0.20 * math.sin(t * math.pi)) * t + 0.20 * t
        else:
            t = (y - 14.0) / 12.0
            return 0.20 * (1.0 - t) + 2.30 * t

    def get_terrain_z(x, y):
        rc_x = road_center_x(y)
        dx = x - rc_x
        abs_dx = abs(dx)
        
        # Road base elevation profile
        if y < 0.0:
            z_road = 0.14 * (y + 4.5)
        elif y < 14.0:
            z_road = 0.63 + 0.22 * y
        else:
            t = (y - 14.0) / 12.0
            z_road = 3.71 + t * 2.50
            
        w_road = 1.95 # road half-width ~ 1.95m (total road width 3.9m)
        
        if abs_dx <= w_road:
            camber = 0.04 * (1.0 - (abs_dx / w_road) ** 2)
            return z_road + camber
        else:
            side_dist = abs_dx - w_road
            
            # Left Building Terrace
            if -8.0 <= x <= -1.8 and -2.0 <= y <= 15.0:
                plateau_z = z_road + 0.20
                blend = min(1.0, side_dist / 0.5)
                return (1.0 - blend) * z_road + blend * plateau_z
                
            # Right Building Terrace
            if 1.8 <= x <= 8.0 and -2.0 <= y <= 16.5:
                plateau_z = z_road + 0.22
                blend = min(1.0, side_dist / 0.5)
                return (1.0 - blend) * z_road + blend * plateau_z
                
            # Hilltop Chapel Terrace
            if -0.5 <= x <= 6.5 and 18.5 <= y <= 30.0:
                chapel_z = 6.40 + 0.05 * (y - 19.0)
                blend = min(1.0, side_dist / 0.8)
                return (1.0 - blend) * z_road + blend * chapel_z
                
            # Rolling hillside banks
            hill_noise = 0.25 * math.sin(x * 0.35 + y * 0.25) + 0.15 * math.cos(y * 0.38 - x * 0.20)
            slope = 0.38 * side_dist
            return z_road + slope + hill_noise

    # ---------------------------------------------------------
    # 3. SHADER & MATERIAL ARCHITECTURE
    # ---------------------------------------------------------
    def make_pbr_mat(name, base_color, roughness=0.7, metallic=0.0, sss=0.0, emission_color=(0,0,0,1), emission_strength=0.0, transmission=0.0, ior=1.45):
        mat = bpy.data.materials.new(name)
        nodes = mat.node_tree.nodes
        bsdf = nodes.get("Principled BSDF")
        if bsdf:
            bsdf.inputs["Base Color"].default_value = base_color
            bsdf.inputs["Roughness"].default_value = roughness
            bsdf.inputs["Metallic"].default_value = metallic
            if "Subsurface Weight" in bsdf.inputs:
                bsdf.inputs["Subsurface Weight"].default_value = sss
            if "Emission Color" in bsdf.inputs:
                bsdf.inputs["Emission Color"].default_value = emission_color
                bsdf.inputs["Emission Strength"].default_value = emission_strength
            if "Transmission Weight" in bsdf.inputs:
                bsdf.inputs["Transmission Weight"].default_value = transmission
            if "IOR" in bsdf.inputs:
                bsdf.inputs["IOR"].default_value = ior
        return mat

    def make_anime_mat(name, col_base, col_shadow=None, roughness=0.75, noise_scale=4.0):
        mat = bpy.data.materials.new(name)
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        
        out = nodes.new("ShaderNodeOutputMaterial")
        bsdf = nodes.new("ShaderNodeBsdfPrincipled")
        
        if col_shadow is not None:
            ramp = nodes.new("ShaderNodeValToRGB")
            noise = nodes.new("ShaderNodeTexNoise")
            tex_coord = nodes.new("ShaderNodeTexCoord")
            
            noise.inputs["Scale"].default_value = noise_scale
            noise.inputs["Detail"].default_value = 3.0
            
            ramp.color_ramp.elements[0].position = 0.35
            ramp.color_ramp.elements[0].color = col_shadow
            ramp.color_ramp.elements[1].position = 0.70
            ramp.color_ramp.elements[1].color = col_base
            
            links.new(tex_coord.outputs["Object"], noise.inputs["Vector"])
            links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
            links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
        else:
            bsdf.inputs["Base Color"].default_value = col_base
            
        links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
        bsdf.inputs["Roughness"].default_value = roughness
        return mat

    # Materials with rich, warm, painterly anime colors
    mat_sandstone = make_anime_mat("Mat_Sandstone", (0.84, 0.68, 0.46, 1.0), (0.64, 0.50, 0.34, 1.0), roughness=0.78, noise_scale=3.5)
    mat_sandstone_dark = make_anime_mat("Mat_Sandstone_Dark", (0.56, 0.44, 0.30, 1.0), (0.38, 0.28, 0.18, 1.0), roughness=0.82, noise_scale=4.0)
    mat_stucco = make_anime_mat("Mat_Stucco", (0.95, 0.92, 0.84, 1.0), (0.84, 0.78, 0.70, 1.0), roughness=0.86, noise_scale=2.5)
    mat_timber_oak = make_anime_mat("Mat_Timber_Oak", (0.20, 0.12, 0.07, 1.0), (0.10, 0.06, 0.03, 1.0), roughness=0.72, noise_scale=6.0)
    mat_wood_plank = make_anime_mat("Mat_Wood_Plank", (0.48, 0.32, 0.18, 1.0), (0.32, 0.20, 0.11, 1.0), roughness=0.70, noise_scale=5.0)
    mat_terracotta = make_anime_mat("Mat_Terracotta", (0.85, 0.35, 0.18, 1.0), (0.58, 0.20, 0.10, 1.0), roughness=0.74, noise_scale=4.5)
    mat_slate = make_anime_mat("Mat_Slate", (0.32, 0.36, 0.40, 1.0), (0.18, 0.20, 0.24, 1.0), roughness=0.68, noise_scale=4.0)
    mat_celadon = make_anime_mat("Mat_Celadon_Sage", (0.34, 0.52, 0.46, 1.0), (0.20, 0.36, 0.32, 1.0), roughness=0.56, noise_scale=4.0)
    
    mat_cobblestone = make_anime_mat("Mat_Cobblestone", (0.64, 0.58, 0.48, 1.0), (0.38, 0.32, 0.26, 1.0), roughness=0.62, noise_scale=8.0)
    mat_curb_stone = make_anime_mat("Mat_Curb_Stone", (0.72, 0.64, 0.52, 1.0), (0.48, 0.40, 0.30, 1.0), roughness=0.72, noise_scale=4.0)
    
    mat_gold_leaf = make_pbr_mat("Mat_Gold_Leaf", (0.96, 0.78, 0.22, 1.0), roughness=0.30, metallic=0.80)
    mat_iron = make_pbr_mat("Mat_Wrought_Iron", (0.12, 0.12, 0.14, 1.0), roughness=0.55, metallic=0.85)
    mat_bronze = make_pbr_mat("Mat_Bronze", (0.65, 0.50, 0.22, 1.0), roughness=0.40, metallic=0.82)
    
    # Bakery Warm Glow & Window Glass
    mat_bakery_glow = make_pbr_mat("Mat_Bakery_Glow", (1.0, 0.88, 0.65, 1.0), roughness=0.15, transmission=0.35, emission_color=(1.0, 0.68, 0.18, 1.0), emission_strength=7.5)
    mat_lantern_glow = make_pbr_mat("Mat_Lantern_Glow", (1.0, 0.92, 0.70, 1.0), roughness=0.10, emission_color=(1.0, 0.76, 0.26, 1.0), emission_strength=8.5)
    mat_glass = make_pbr_mat("Mat_Window_Glass", (0.88, 0.94, 0.98, 1.0), roughness=0.10, transmission=0.88, ior=1.52)
    
    # Foliage & Botanicals
    mat_grass = make_anime_mat("Mat_Meadow_Grass", (0.48, 0.80, 0.18, 1.0), (0.24, 0.52, 0.10, 1.0), roughness=0.45, noise_scale=3.0)
    mat_leaf_canopy = make_anime_mat("Mat_Tree_Canopy", (0.50, 0.84, 0.20, 1.0), (0.22, 0.48, 0.10, 1.0), roughness=0.42, noise_scale=4.0)
    mat_tree_bark = make_anime_mat("Mat_Tree_Bark", (0.38, 0.26, 0.16, 1.0), (0.20, 0.12, 0.08, 1.0), roughness=0.80, noise_scale=5.0)
    
    # Flowers
    mat_flower_stem = make_pbr_mat("Mat_Flower_Stem", (0.28, 0.58, 0.12, 1.0), roughness=0.50)
    mat_poppy = make_pbr_mat("Mat_Poppy_Red", (0.95, 0.10, 0.08, 1.0), roughness=0.32, sss=0.45)
    mat_poppy_center = make_pbr_mat("Mat_Poppy_Center", (0.06, 0.05, 0.04, 1.0), roughness=0.60)
    mat_daisy_petal = make_pbr_mat("Mat_Daisy_White", (0.98, 0.98, 0.98, 1.0), roughness=0.28, sss=0.30)
    mat_daisy_center = make_pbr_mat("Mat_Daisy_Gold", (1.0, 0.78, 0.04, 1.0), roughness=0.42)
    mat_buttercup = make_pbr_mat("Mat_Buttercup_Yellow", (1.0, 0.86, 0.05, 1.0), roughness=0.25, sss=0.25)
    mat_clover = make_pbr_mat("Mat_Clover_Purple", (0.80, 0.22, 0.65, 1.0), roughness=0.38, sss=0.35)
    mat_lavender = make_pbr_mat("Mat_Lavender_Purple", (0.46, 0.35, 0.88, 1.0), roughness=0.38, sss=0.35)
    mat_geranium = make_pbr_mat("Mat_Geranium_Red", (0.90, 0.10, 0.18, 1.0), roughness=0.32, sss=0.35)
    
    # Props
    mat_bread_crust = make_anime_mat("Mat_Bread_Crust", (0.86, 0.58, 0.28, 1.0), (0.55, 0.30, 0.12, 1.0), roughness=0.68, noise_scale=6.0)
    mat_wicker = make_anime_mat("Mat_Wicker", (0.72, 0.54, 0.32, 1.0), (0.45, 0.30, 0.15, 1.0), roughness=0.78, noise_scale=10.0)
    mat_terracotta_pot = make_pbr_mat("Mat_Pot_Terracotta", (0.80, 0.38, 0.20, 1.0), roughness=0.78)
    mat_bike_teal = make_pbr_mat("Mat_Bike_Teal", (0.12, 0.52, 0.58, 1.0), roughness=0.28, metallic=0.25)
    mat_bike_metal = make_pbr_mat("Mat_Bike_Metal", (0.85, 0.86, 0.88, 1.0), roughness=0.20, metallic=0.92)
    mat_bike_leather = make_pbr_mat("Mat_Bike_Leather", (0.36, 0.18, 0.10, 1.0), roughness=0.58)
    mat_chalkboard = make_pbr_mat("Mat_Chalkboard", (0.16, 0.18, 0.18, 1.0), roughness=0.78)
    mat_chalk_text = make_pbr_mat("Mat_Chalk_Text", (0.94, 0.96, 0.98, 1.0), roughness=0.90)
    mat_cat = make_anime_mat("Mat_Calico_Cat", (0.92, 0.54, 0.18, 1.0), (0.98, 0.96, 0.92, 1.0), roughness=0.80, noise_scale=5.0)

    mat_mountain = make_anime_mat("Mat_Mountain_Haze", (0.42, 0.62, 0.58, 1.0), (0.26, 0.44, 0.48, 1.0), roughness=0.90, noise_scale=2.5)
    mat_cloud = make_pbr_mat("Mat_Cloud_Puff", (0.98, 0.97, 0.95, 1.0), roughness=0.95, sss=0.45)

    print("Shaders initialized successfully.")

    # ---------------------------------------------------------
    # 4. TERRAIN & COBBLESTONE ROAD MESHES
    # ---------------------------------------------------------
    print("Generating solid amphitheater terrain and S-curve road...")
    
    mesh_ground = bpy.data.meshes.new("Mesh_Terrain")
    obj_ground = bpy.data.objects.new("Terrain_Hillside", mesh_ground)
    col_terrain.objects.link(obj_ground)
    
    bm_g = bmesh.new()
    nx, ny = 65, 80
    x_min, x_max = -18.0, 18.0
    y_min, y_max = -6.0, 36.0
    
    grid_v = []
    for j in range(ny):
        y = y_min + (y_max - y_min) * (j / (ny - 1))
        row = []
        for i in range(nx):
            x = x_min + (x_max - x_min) * (i / (nx - 1))
            z = get_terrain_z(x, y)
            v = bm_g.verts.new((x, y, z))
            row.append(v)
        grid_v.append(row)
        
    for j in range(ny - 1):
        for i in range(nx - 1):
            bm_g.faces.new((grid_v[j][i], grid_v[j][i+1], grid_v[j+1][i+1], grid_v[j+1][i]))
            
    bm_g.to_mesh(mesh_ground)
    bm_g.free()
    st.apply_material(obj_ground, mat_grass)

    # Roadway Ribbon Mesh
    mesh_road = bpy.data.meshes.new("Mesh_Roadway_Cobble")
    obj_road = bpy.data.objects.new("Roadway_Cobble", mesh_road)
    col_terrain.objects.link(obj_road)
    
    bm_r = bmesh.new()
    n_road_y = 100
    n_road_x = 14
    r_verts = []
    
    for j in range(n_road_y):
        t = j / (n_road_y - 1)
        y = -5.0 + t * 33.0
        rc_x = road_center_x(y)
        w = 1.95 + 0.08 * math.sin(y * 0.4)
        row = []
        for i in range(n_road_x):
            u = i / (n_road_x - 1)
            offset_x = (u - 0.5) * 2.0 * w
            x = rc_x + offset_x
            z = get_terrain_z(x, y) + 0.015
            stone_undul = 0.012 * math.sin(x * 8.0 + y * 10.0) + 0.008 * math.cos(x * 15.0 - y * 6.0)
            v = bm_r.verts.new((x, y, z + stone_undul))
            row.append(v)
        r_verts.append(row)
        
    for j in range(n_road_y - 1):
        for i in range(n_road_x - 1):
            bm_r.faces.new((r_verts[j][i], r_verts[j][i+1], r_verts[j+1][i+1], r_verts[j+1][i]))
            
    bm_r.to_mesh(mesh_road)
    bm_r.free()
    st.apply_material(obj_road, mat_cobblestone)

    # Stone Curbs
    def create_stone_curb(side="left"):
        mesh_curb = bpy.data.meshes.new(f"Mesh_Curb_{side}")
        obj_curb = bpy.data.objects.new(f"Curb_{side}", mesh_curb)
        col_terrain.objects.link(obj_curb)
        bm_curb = bmesh.new()
        
        n_pts = 55
        sign = -1.0 if side == "left" else 1.0
        for k in range(n_pts - 1):
            y1 = -4.5 + (k / (n_pts - 1)) * 32.0
            y2 = -4.5 + ((k + 1) / (n_pts - 1)) * 32.0
            
            rc1 = road_center_x(y1)
            rc2 = road_center_x(y2)
            
            w1 = 2.00 * sign
            w2 = 2.00 * sign
            curb_w = 0.25 * sign
            
            p1_in = Vector((rc1 + w1, y1, get_terrain_z(rc1 + w1, y1) + 0.02))
            p2_in = Vector((rc2 + w2, y2, get_terrain_z(rc2 + w2, y2) + 0.02))
            p1_top = p1_in + Vector((0, 0, 0.12))
            p2_top = p2_in + Vector((0, 0, 0.12))
            p1_out = Vector((rc1 + w1 + curb_w, y1, get_terrain_z(rc1 + w1 + curb_w, y1) + 0.10))
            p2_out = Vector((rc2 + w2 + curb_w, y2, get_terrain_z(rc2 + w2 + curb_w, y2) + 0.10))
            p1_bot = Vector((rc1 + w1 + curb_w, y1, get_terrain_z(rc1 + w1 + curb_w, y1) - 0.22))
            p2_bot = Vector((rc2 + w2 + curb_w, y2, get_terrain_z(rc2 + w2 + curb_w, y2) - 0.22))
            
            v_a = bm_curb.verts.new(p1_in)
            v_b = bm_curb.verts.new(p2_in)
            v_c = bm_curb.verts.new(p2_top)
            v_d = bm_curb.verts.new(p1_top)
            bm_curb.faces.new((v_a, v_b, v_c, v_d))
            
            v_e = bm_curb.verts.new(p1_out)
            v_f = bm_curb.verts.new(p2_out)
            bm_curb.faces.new((v_d, v_c, v_f, v_e))
            
            v_g = bm_curb.verts.new(p1_bot)
            v_h = bm_curb.verts.new(p2_bot)
            bm_curb.faces.new((v_e, v_f, v_h, v_g))
            
        bm_curb.to_mesh(mesh_curb)
        bm_curb.free()
        st.apply_material(obj_curb, mat_curb_stone)
        
    create_stone_curb("left")
    create_stone_curb("right")

    # ---------------------------------------------------------
    # 5. GEOMETRY PRIMITIVE BUILDERS
    # ---------------------------------------------------------
    def build_box(name, size, loc, mat, rot=(0,0,0), col=col_arch):
        mesh = bpy.data.meshes.new(f"Mesh_{name}")
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=1.0)
        bm.to_mesh(mesh)
        bm.free()
        obj.scale = size
        obj.location = loc
        obj.rotation_euler = Euler(rot, 'XYZ')
        st.apply_material(obj, mat)
        return obj

    def build_cylinder(name, radius, depth, loc, mat, rot=(0,0,0), segments=16, col=col_props):
        mesh = bpy.data.meshes.new(f"Mesh_{name}")
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=segments, radius1=radius, radius2=radius, depth=depth)
        bm.to_mesh(mesh)
        bm.free()
        obj.location = loc
        obj.rotation_euler = Euler(rot, 'XYZ')
        st.apply_material(obj, mat)
        return obj

    def build_terracotta_roof(name, loc, width, depth, height, pitch_deg=45.0, sag=0.06, rot=(0,0,0), col=col_arch):
        mesh = bpy.data.meshes.new(f"Mesh_{name}")
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        bm = bmesh.new()
        
        ridge_z = (width / 2.0) * math.tan(math.radians(pitch_deg))
        rows = 14
        cols = 10
        
        for r in range(rows):
            v_t = r / (rows - 1)
            y_pos = -depth/2.0 + v_t * depth
            sag_offset = -math.sin(v_t * math.pi) * sag
            
            for side in [-1, 1]:
                for c in range(cols):
                    u_t = c / cols
                    x_pos = side * u_t * (width / 2.0)
                    z_pos = (1.0 - u_t) * ridge_z + sag_offset
                    
                    tile_rot_z = random.uniform(-0.03, 0.03)
                    mat_trans = Matrix.Translation((x_pos, y_pos, z_pos)) @ Matrix.Rotation(tile_rot_z, 4, 'Z')
                    bmesh.ops.create_cube(bm, size=1.0, matrix=mat_trans @ Matrix.Scale(width/cols * 0.94, 4, (1,0,0)) @ Matrix.Scale(depth/rows * 1.25, 4, (0,1,0)) @ Matrix.Scale(0.045, 4, (0,0,1)))
        
        # Ridge capping tiles
        for r in range(rows + 2):
            v_t = r / (rows + 1)
            y_pos = -depth/2.05 + v_t * (depth * 1.05)
            sag_offset = -math.sin(v_t * math.pi) * sag
            mat_trans = Matrix.Translation((0, y_pos, ridge_z + sag_offset + 0.04))
            bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.16, radius2=0.16, depth=depth/rows*1.25, matrix=mat_trans @ Matrix.Rotation(math.pi/2, 4, 'X'))
            
        bm.to_mesh(mesh)
        bm.free()
        obj.location = loc
        obj.rotation_euler = Euler(rot, 'XYZ')
        st.apply_material(obj, mat_terracotta)
        return obj

    def build_chimney(name, loc, size=(0.75, 0.75, 2.2), rot=(0,0,0), col=col_arch):
        chim = build_box(name, size, loc, mat_sandstone_dark, rot=rot, col=col)
        build_cylinder(f"{name}_Pot1", 0.12, 0.45, loc + Vector((-0.16, 0, size[2]/2 + 0.22)), mat_terracotta, rot=rot, col=col)
        build_cylinder(f"{name}_Pot2", 0.12, 0.45, loc + Vector((0.16, 0, size[2]/2 + 0.22)), mat_terracotta, rot=rot, col=col)
        return chim

    def build_flower_box(name, loc, size=(1.15, 0.26, 0.22), rot=(0,0,0), col=col_arch):
        box = build_box(name, size, loc, mat_wood_plank, rot=rot, col=col)
        mesh_f = bpy.data.meshes.new(f"Mesh_{name}_Flowers")
        obj_f = bpy.data.objects.new(f"{name}_Flowers", mesh_f)
        col.objects.link(obj_f)
        bm_f = bmesh.new()
        
        bmesh.ops.create_cube(bm_f, size=1.0, matrix=Matrix.Scale(size[0]*0.95, 4, (1,0,0)) @ Matrix.Scale(size[1]*1.3, 4, (0,1,0)) @ Matrix.Scale(size[2]*0.9, 4, (0,0,1)) @ Matrix.Translation((0, 0, size[2]*0.5)))
        
        for ix in [-size[0]*0.35, -size[0]*0.12, size[0]*0.15, size[0]*0.36]:
            drip_h = random.uniform(0.22, 0.45)
            bmesh.ops.create_cone(bm_f, cap_ends=True, segments=4, radius1=0.08, radius2=0.015, depth=drip_h, matrix=Matrix.Translation((ix, size[1]*0.55, -drip_h*0.3)))
            
        for _ in range(14):
            bx = random.uniform(-size[0]*0.45, size[0]*0.45)
            by = random.uniform(-size[1]*0.45, size[1]*0.55)
            bz = size[2]*0.6 + random.uniform(0.04, 0.16)
            bmesh.ops.create_icosphere(bm_f, subdivisions=1, radius=0.065, matrix=Matrix.Translation((bx, by, bz)))
            
        bm_f.to_mesh(mesh_f)
        bm_f.free()
        obj_f.location = loc
        obj_f.rotation_euler = Euler(rot, 'XYZ')
        st.apply_material(obj_f, mat_geranium)
        return box

    def build_potted_plant(name, loc, pot_mat=mat_terracotta_pot, plant_type="lavender", scale=0.6, col=col_props):
        mesh = bpy.data.meshes.new(f"Mesh_{name}")
        obj = bpy.data.objects.new(name, mesh)
        col.objects.link(obj)
        bm = bmesh.new()
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.18 * scale, radius2=0.25 * scale, depth=0.38 * scale)
        bmesh.ops.create_cone(bm, cap_ends=True, segments=12, radius1=0.27 * scale, radius2=0.27 * scale, depth=0.06 * scale, matrix=Matrix.Translation((0, 0, 0.19 * scale)))
        bm.to_mesh(mesh)
        bm.free()
        obj.location = loc
        st.apply_material(obj, pot_mat)
        
        p_mesh = bpy.data.meshes.new(f"Mesh_{name}_Plant")
        p_obj = bpy.data.objects.new(f"{name}_Plant", p_mesh)
        col.objects.link(p_obj)
        bm_p = bmesh.new()
        
        if plant_type == "lavender":
            for _ in range(10):
                ang = random.uniform(0, math.pi * 2)
                rad = random.uniform(0.02, 0.14) * scale
                px = math.cos(ang) * rad
                py = math.sin(ang) * rad
                pz = 0.20 * scale
                h = random.uniform(0.30, 0.48) * scale
                bmesh.ops.create_cone(bm_p, cap_ends=True, segments=5, radius1=0.030 * scale, radius2=0.008 * scale, depth=h, matrix=Matrix.Translation((px, py, pz + h/2)))
            bm_p.to_mesh(p_mesh)
            bm_p.free()
            st.apply_material(p_obj, mat_lavender)
        elif plant_type == "geranium":
            bmesh.ops.create_icosphere(bm_p, subdivisions=2, radius=0.22 * scale, matrix=Matrix.Translation((0, 0, 0.26 * scale)))
            for _ in range(7):
                ang = random.uniform(0, math.pi * 2)
                rad = random.uniform(0.06, 0.16) * scale
                fx = math.cos(ang) * rad
                fy = math.sin(ang) * rad
                fz = 0.36 * scale + random.uniform(0, 0.06) * scale
                bmesh.ops.create_icosphere(bm_p, subdivisions=1, radius=0.055 * scale, matrix=Matrix.Translation((fx, fy, fz)))
            bm_p.to_mesh(p_mesh)
            bm_p.free()
            st.apply_material(p_obj, mat_geranium)
        else:
            bmesh.ops.create_icosphere(bm_p, subdivisions=2, radius=0.20 * scale, matrix=Matrix.Translation((0, 0, 0.24 * scale)))
            for _ in range(8):
                ang = random.uniform(0, math.pi * 2)
                rad = random.uniform(0.05, 0.15) * scale
                fx = math.cos(ang) * rad
                fy = math.sin(ang) * rad
                fz = 0.32 * scale + random.uniform(0, 0.05) * scale
                bmesh.ops.create_icosphere(bm_p, subdivisions=1, radius=0.045 * scale, matrix=Matrix.Translation((fx, fy, fz)))
            bm_p.to_mesh(p_mesh)
            bm_p.free()
            st.apply_material(p_obj, mat_daisy_petal)
            
        p_obj.location = loc
        return obj

    # ---------------------------------------------------------
    # 6. ARCHITECTURE: BOULANGERIE (Foreground Left)
    # ---------------------------------------------------------
    print("Constructing The Boulangerie...")
    boul_rot_z = math.radians(12.0)
    mat_rot_boul = Matrix.Rotation(boul_rot_z, 4, 'Z')
    
    boul_center = Vector((-4.6, 2.0, 0.0))
    boul_gz = get_terrain_z(boul_center.x + 2.0, boul_center.y) # ~0.9m
    boul_center.z = boul_gz
    
    boul_w = 4.0 # local X (depth into lot)
    boul_d = 5.4 # local Y (width along street)
    gf_h = 3.2
    
    def boul_local_to_world(lx, ly, lz):
        return boul_center + mat_rot_boul @ Vector((lx, ly, lz))
    
    # Solid Foundation Skirt
    build_box("Boulangerie_Foundation", (boul_w, boul_d, 2.4), boul_local_to_world(0, 0, -0.4), mat_sandstone_dark, rot=(0, 0, boul_rot_z))
    
    # Ground Floor Wall
    gf_z = 0.5 + gf_h / 2.0
    build_box("Boulangerie_GF_Wall", (boul_w, boul_d, gf_h), boul_local_to_world(0, 0, gf_z), mat_sandstone, rot=(0, 0, boul_rot_z))
    
    facade_lx = boul_w / 2.0 # +2.0
    
    # Entrance Porch & Steps (Grounded directly on terrain!)
    porch_loc = boul_local_to_world(facade_lx + 0.30, -1.4, 0.0)
    porch_gz = get_terrain_z(porch_loc.x, porch_loc.y)
    build_box("Boulangerie_Porch_Plat", (0.7, 1.3, 0.6), Vector((porch_loc.x, porch_loc.y, porch_gz + 0.2)), mat_sandstone, rot=(0, 0, boul_rot_z))
    
    for s_i in range(3):
        step_loc = boul_local_to_world(facade_lx + 0.55 + s_i * 0.20, -1.4, 0.0)
        step_gz = get_terrain_z(step_loc.x, step_loc.y)
        sh = 0.16 + (2 - s_i) * 0.10
        build_box(f"Boulangerie_Step_{s_i}", (0.24, 1.20, sh + 0.2), Vector((step_loc.x, step_loc.y, step_gz + sh/2.0 - 0.05)), mat_sandstone, rot=(0, 0, boul_rot_z))
        
    # Wooden Porch Balustrade
    bal_pos = boul_local_to_world(facade_lx + 0.3, -0.7, 0.65)
    build_box("Boulangerie_Rail_Top", (0.7, 0.08, 0.08), bal_pos + Vector((0, 0, 0.38)), mat_timber_oak, rot=(0, 0, boul_rot_z))
    build_box("Boulangerie_Rail_Bot", (0.7, 0.06, 0.06), bal_pos + Vector((0, 0, -0.28)), mat_timber_oak, rot=(0, 0, boul_rot_z))
    for p_i in range(3):
        p_pos = boul_local_to_world(facade_lx + 0.10 + p_i * 0.22, -0.7, 0.65)
        build_box(f"Boulangerie_Baluster_{p_i}", (0.08, 0.08, 0.70), p_pos, mat_timber_oak, rot=(0, 0, boul_rot_z))

    # Recessed Timber Entrance Door
    door_pos = boul_local_to_world(facade_lx + 0.02, -1.4, 0.5 + 1.2)
    build_box("Boulangerie_Door_Frame", (0.20, 1.10, 2.30), door_pos, mat_timber_oak, rot=(0, 0, boul_rot_z))
    build_box("Boulangerie_Door_Plank", (0.12, 0.90, 2.10), door_pos - mat_rot_boul @ Vector((0.04, 0, 0)), mat_wood_plank, rot=(0, 0, boul_rot_z))
    build_box("Boulangerie_Door_Handle", (0.10, 0.06, 0.15), door_pos + mat_rot_boul @ Vector((0.06, -0.30, 0)), mat_iron, rot=(0, 0, boul_rot_z))

    # Multi-pane Bakery Bay Display Window (Street facade, local ly = +0.6)
    bay_pos = boul_local_to_world(facade_lx + 0.20, 0.6, 0.5 + 1.35)
    build_box("Boulangerie_Bay_Frame", (0.45, 2.20, 1.70), bay_pos, mat_timber_oak, rot=(0, 0, boul_rot_z))
    build_box("Boulangerie_Bay_Glass", (0.04, 2.00, 1.50), bay_pos + mat_rot_boul @ Vector((0.18, 0, 0)), mat_bakery_glow, rot=(0, 0, boul_rot_z))
    
    # Interior Bread Displays & Shelves
    shelf_pos = bay_pos - mat_rot_boul @ Vector((0.10, 0, 0.32))
    build_box("Boulangerie_Bread_Shelf", (0.40, 1.90, 0.08), shelf_pos, mat_wood_plank, rot=(0, 0, boul_rot_z))
    for b_idx in range(5):
        by = -0.65 + b_idx * 0.32
        b_pos = shelf_pos + mat_rot_boul @ Vector((0.10, by, 0.08))
        build_box(f"Boulangerie_Batard_{b_idx}", (0.14, 0.25, 0.10), b_pos, mat_bread_crust, rot=(0, 0, boul_rot_z + random.uniform(-0.15, 0.15)), col=col_props)
    # Baguettes in Wicker Basket
    basket_pos = shelf_pos + mat_rot_boul @ Vector((0.05, 0.72, 0.19))
    build_cylinder("Boulangerie_Wicker_Basket", 0.16, 0.38, basket_pos, mat_wicker, rot=(0, 0, boul_rot_z), col=col_props)
    for bag_idx in range(3):
        bag_pos = basket_pos + mat_rot_boul @ Vector((0, (bag_idx-1)*0.06, 0.23))
        build_cylinder(f"Boulangerie_Baguette_{bag_idx}", 0.032, 0.65, bag_pos, mat_bread_crust, rot=((bag_idx-1)*0.20, 0.22, boul_rot_z), col=col_props)

    # Gilded Fascia Sign: "BOULANGERIE"
    sign_pos = bay_pos + mat_rot_boul @ Vector((0.05, 0, 1.15))
    build_box("Boulangerie_Sign_Board", (0.10, 2.40, 0.42), sign_pos, mat_timber_oak, rot=(0, 0, boul_rot_z))
    build_box("Boulangerie_Sign_Gold_Plate", (0.04, 2.20, 0.32), sign_pos + mat_rot_boul @ Vector((0.04, 0, 0)), mat_gold_leaf, rot=(0, 0, boul_rot_z))

    # Upper Floor: Jettying Overhang, Colombage Half-Timbering & Stucco
    uf_h = 3.4
    uf_z = gf_z + gf_h/2.0 + uf_h/2.0
    uf_w = boul_w + 0.35
    uf_d = boul_d + 0.10
    uf_pos = boul_local_to_world(0.175, 0, uf_z)
    
    build_box("Boulangerie_UF_Stucco", (uf_w, uf_d, uf_h), uf_pos, mat_stucco, rot=(0, 0, boul_rot_z))
    
    for c_i in range(4):
        cy = -uf_d/2.0 + 0.5 + c_i * ((uf_d - 1.0) / 3.0)
        c_pos = boul_local_to_world(facade_lx - 0.10, cy, gf_z + gf_h/2.0 - 0.15)
        build_box(f"Boulangerie_Corbel_{c_i}", (0.42, 0.20, 0.36), c_pos, mat_timber_oak, rot=(0, 0, boul_rot_z))
        
    b_th = 0.15
    facade_uf_x = facade_lx + 0.35
    build_box("Boulangerie_Bressummer_Bot", (b_th, uf_d + 0.02, b_th), boul_local_to_world(facade_uf_x + 0.01, 0, uf_z - uf_h/2.0 + b_th/2.0), mat_timber_oak, rot=(0, 0, boul_rot_z))
    build_box("Boulangerie_Bressummer_Top", (b_th, uf_d + 0.02, b_th), boul_local_to_world(facade_uf_x + 0.01, 0, uf_z + uf_h/2.0 - b_th/2.0), mat_timber_oak, rot=(0, 0, boul_rot_z))
    
    for p_y in [-uf_d/2.0 + b_th/2.0, -0.6, 0.6, uf_d/2.0 - b_th/2.0]:
        build_box(f"Boulangerie_Post_{p_y:.1f}", (b_th, b_th, uf_h), boul_local_to_world(facade_uf_x + 0.01, p_y, uf_z), mat_timber_oak, rot=(0, 0, boul_rot_z))
        
    cross_y = -uf_d/2.0 + 0.95
    build_box("Boulangerie_Cross_1", (0.12, 0.12, 2.2), boul_local_to_world(facade_uf_x + 0.01, cross_y, uf_z), mat_timber_oak, rot=(math.radians(40), 0, boul_rot_z))
    build_box("Boulangerie_Cross_2", (0.12, 0.12, 2.2), boul_local_to_world(facade_uf_x + 0.01, cross_y, uf_z), mat_timber_oak, rot=(math.radians(-40), 0, boul_rot_z))
    
    uf_win_pos = boul_local_to_world(facade_uf_x + 0.01, 1.1, uf_z + 0.1)
    build_box("Boulangerie_UF_Window_Frame", (0.22, 1.20, 1.40), uf_win_pos, mat_timber_oak, rot=(0, 0, boul_rot_z))
    build_box("Boulangerie_UF_Window_Glass", (0.04, 1.00, 1.20), uf_win_pos + mat_rot_boul @ Vector((0.04, 0, 0)), mat_glass, rot=(0, 0, boul_rot_z))
    build_flower_box("Boulangerie_UF_FlowerBox", uf_win_pos + mat_rot_boul @ Vector((0.15, 0, -0.75)), size=(0.26, 1.30, 0.24), rot=(0, 0, boul_rot_z + math.pi/2))

    # Terracotta Roof & Chimney
    roof_z = uf_z + uf_h/2.0
    build_terracotta_roof("Boulangerie_Roof", boul_local_to_world(0.175, 0, roof_z), width=uf_d + 0.6, depth=uf_w + 0.8, height=2.8, pitch_deg=46.0, sag=0.065, rot=(0, 0, boul_rot_z + math.pi/2))
    build_chimney("Boulangerie_Chimney", boul_local_to_world(-1.0, 1.2, roof_z + 1.8), size=(0.75, 0.75, 2.4), rot=(0, 0, boul_rot_z))

    # ---------------------------------------------------------
    # 7. ARCHITECTURE: CAFÉ DE L'ESTIVAL (Midground Left)
    # ---------------------------------------------------------
    print("Constructing Café de l'EstIVAL...")
    cafe_rot_z = math.radians(10.0)
    mat_rot_cafe = Matrix.Rotation(cafe_rot_z, 4, 'Z')
    
    cafe_center = Vector((-5.0, 7.4, 0.0))
    cafe_gz = get_terrain_z(cafe_center.x + 2.0, cafe_center.y) # ~2.2m
    cafe_center.z = cafe_gz
    
    cafe_w = 4.0
    cafe_d = 4.8
    cafe_h = 6.4
    
    def cafe_local_to_world(lx, ly, lz):
        return cafe_center + mat_rot_cafe @ Vector((lx, ly, lz))
        
    cafe_z = 0.5 + cafe_h/2.0
    build_box("Cafe_Foundation", (cafe_w, cafe_d, 2.4), cafe_local_to_world(0, 0, -0.4), mat_sandstone_dark, rot=(0, 0, cafe_rot_z))
    build_box("Cafe_Main_Wall", (cafe_w, cafe_d, cafe_h), cafe_local_to_world(0, 0, cafe_z), mat_sandstone, rot=(0, 0, cafe_rot_z))
    
    cafe_facade_lx = cafe_w / 2.0 # +2.0
    
    # Ground Floor Casement Window
    c_win_pos = cafe_local_to_world(cafe_facade_lx + 0.02, -0.4, 0.5 + 1.4)
    build_box("Cafe_Window_Frame", (0.24, 1.80, 1.60), c_win_pos, mat_timber_oak, rot=(0, 0, cafe_rot_z))
    build_box("Cafe_Window_Glass", (0.04, 1.60, 1.40), c_win_pos + mat_rot_cafe @ Vector((0.05, 0, 0)), mat_glass, rot=(0, 0, cafe_rot_z))
    
    # Arched Sign: "CAFÉ DE L'ESTIVAL"
    c_sign_pos = c_win_pos + mat_rot_cafe @ Vector((0.06, 0, 1.15))
    build_box("Cafe_Sign_Board", (0.10, 2.10, 0.42), c_sign_pos, mat_wood_plank, rot=(0, 0, cafe_rot_z))
    build_box("Cafe_Sign_Text", (0.04, 1.90, 0.32), c_sign_pos + mat_rot_cafe @ Vector((0.04, 0, 0)), mat_gold_leaf, rot=(0, 0, cafe_rot_z))
    
    # Hanging Iron Oval Sign (Coffee Cup)
    hang_pos = cafe_local_to_world(cafe_facade_lx + 0.30, 1.4, 0.5 + 1.4 + 0.85)
    build_box("Cafe_Hang_Bracket", (0.70, 0.06, 0.06), hang_pos, mat_iron, rot=(0, 0, cafe_rot_z))
    build_cylinder("Cafe_Hang_Sign", 0.25, 0.04, hang_pos + mat_rot_cafe @ Vector((0.15, 0, -0.30)), mat_timber_oak, rot=(0, math.pi/2, cafe_rot_z))
    build_cylinder("Cafe_Hang_Cup", 0.10, 0.05, hang_pos + mat_rot_cafe @ Vector((0.15, 0, -0.30)), mat_gold_leaf, rot=(0, math.pi/2, cafe_rot_z))

    # Upper floor window with celadon shutters & red geraniums
    c_uf_pos = cafe_local_to_world(cafe_facade_lx + 0.02, -0.4, cafe_z + 1.35)
    build_box("Cafe_UF_Window_Frame", (0.22, 1.15, 1.35), c_uf_pos, mat_celadon, rot=(0, 0, cafe_rot_z))
    build_box("Cafe_UF_Window_Glass", (0.04, 0.95, 1.15), c_uf_pos + mat_rot_cafe @ Vector((0.05, 0, 0)), mat_glass, rot=(0, 0, cafe_rot_z))
    build_flower_box("Cafe_UF_FlowerBox", c_uf_pos + mat_rot_cafe @ Vector((0.15, 0, -0.72)), size=(0.26, 1.25, 0.24), rot=(0, 0, cafe_rot_z + math.pi/2))

    # Terracotta Roof & Chimney
    c_roof_z = cafe_z + cafe_h/2.0
    build_terracotta_roof("Cafe_Roof", cafe_local_to_world(0, 0, c_roof_z), width=cafe_d + 0.6, depth=cafe_w + 0.8, height=2.6, pitch_deg=44.0, sag=0.055, rot=(0, 0, cafe_rot_z + math.pi/2))
    build_chimney("Cafe_Chimney", cafe_local_to_world(-1.0, 1.2, c_roof_z + 1.6), size=(0.7, 0.7, 2.2), rot=(0, 0, cafe_rot_z))

    # ---------------------------------------------------------
    # 8. ARCHITECTURE: RESIDENTIAL COTTAGES (Right Side)
    # ---------------------------------------------------------
    print("Constructing Residential Cottages...")
    cot_rot_z = math.radians(-14.0)
    mat_rot_cot = Matrix.Rotation(cot_rot_z, 4, 'Z')
    
    cot_center = Vector((4.6, 2.5, 0.0))
    cot_gz = get_terrain_z(cot_center.x - 2.0, cot_center.y) # ~1.1m
    cot_center.z = cot_gz
    
    cot_w = 4.0 # local X
    cot_d = 5.4 # local Y
    cot_h = 7.0
    
    def cot_local_to_world(lx, ly, lz):
        return cot_center + mat_rot_cot @ Vector((lx, ly, lz))
        
    cot_z = 0.5 + cot_h/2.0
    build_box("CottageA_Foundation", (cot_w, cot_d, 2.4), cot_local_to_world(0, 0, -0.4), mat_sandstone_dark, rot=(0, 0, cot_rot_z))
    build_box("CottageA_Main_Wall", (cot_w, cot_d, cot_h), cot_local_to_world(0, 0, cot_z), mat_sandstone, rot=(0, 0, cot_rot_z))
    
    cot_facade_lx = -cot_w / 2.0 # -2.0
    
    # 4-Tier Solid Sandstone Entrance Stairs (Grounded directly on terrain!)
    cot_plat_loc = cot_local_to_world(cot_facade_lx - 0.30, -1.4, 0.0)
    cot_plat_gz = get_terrain_z(cot_plat_loc.x, cot_plat_loc.y)
    build_box("CottageA_Stair_Plat", (0.7, 1.3, 0.6), Vector((cot_plat_loc.x, cot_plat_loc.y, cot_plat_gz + 0.2)), mat_sandstone, rot=(0, 0, cot_rot_z))
    
    for st_i in range(4):
        cot_step_loc = cot_local_to_world(cot_facade_lx - 0.55 - st_i * 0.20, -1.4, 0.0)
        c_step_gz = get_terrain_z(cot_step_loc.x, cot_step_loc.y)
        sh = 0.16 + (3 - st_i) * 0.10
        build_box(f"CottageA_Stair_{st_i}", (0.24, 1.20, sh + 0.2), Vector((cot_step_loc.x, cot_step_loc.y, c_step_gz + sh/2.0 - 0.05)), mat_sandstone, rot=(0, 0, cot_rot_z))
        
    # Cottage A Heavy Timber Entrance Door
    door_cot_pos = cot_local_to_world(cot_facade_lx - 0.02, -1.4, 0.5 + 1.2)
    build_box("CottageA_Door_Frame", (0.24, 1.20, 2.30), door_cot_pos, mat_timber_oak, rot=(0, 0, cot_rot_z))
    build_box("CottageA_Door_Plank", (0.14, 1.00, 2.10), door_cot_pos + mat_rot_cot @ Vector((0.04, 0, 0)), mat_wood_plank, rot=(0, 0, cot_rot_z))

    # Windows with Celadon Sage Shutters (#5E8278) & Geranium Flower Boxes
    win_gf_pos = cot_local_to_world(cot_facade_lx - 0.02, 0.8, 0.5 + 1.3)
    build_box("CottageA_GF_Win_Frame", (0.22, 1.15, 1.40), win_gf_pos, mat_celadon, rot=(0, 0, cot_rot_z))
    build_box("CottageA_GF_Win_Glass", (0.04, 0.95, 1.20), win_gf_pos - mat_rot_cot @ Vector((0.04, 0, 0)), mat_glass, rot=(0, 0, cot_rot_z))
    # Open Shutters
    build_box("CottageA_GF_Shutter_L", (0.06, 0.48, 1.35), win_gf_pos + mat_rot_cot @ Vector((-0.05, -0.75, 0)), mat_celadon, rot=(0, 0, cot_rot_z + math.radians(-18)))
    build_box("CottageA_GF_Shutter_R", (0.06, 0.48, 1.35), win_gf_pos + mat_rot_cot @ Vector((-0.05, 0.75, 0)), mat_celadon, rot=(0, 0, cot_rot_z + math.radians(18)))
    build_flower_box("CottageA_GF_FlowerBox", win_gf_pos + mat_rot_cot @ Vector((-0.15, 0, -0.72)), size=(0.24, 1.15, 0.22), rot=(0, 0, cot_rot_z + math.pi/2))
    
    # Upper floor windows
    for w_i, wy_off in enumerate([-0.9, 1.1]):
        uf_w_pos = cot_local_to_world(cot_facade_lx - 0.02, wy_off, cot_z + 1.4)
        build_box(f"CottageA_UF_Win_Frame_{w_i}", (0.22, 1.05, 1.35), uf_w_pos, mat_celadon, rot=(0, 0, cot_rot_z))
        build_box(f"CottageA_UF_Win_Glass_{w_i}", (0.04, 0.88, 1.15), uf_w_pos - mat_rot_cot @ Vector((0.04, 0, 0)), mat_glass, rot=(0, 0, cot_rot_z))
        build_box(f"CottageA_UF_Shutter_L_{w_i}", (0.06, 0.44, 1.30), uf_w_pos + mat_rot_cot @ Vector((-0.05, -0.68, 0)), mat_celadon, rot=(0, 0, cot_rot_z + math.radians(-20)))
        build_box(f"CottageA_UF_Shutter_R_{w_i}", (0.06, 0.44, 1.30), uf_w_pos + mat_rot_cot @ Vector((-0.05, 0.68, 0)), mat_celadon, rot=(0, 0, cot_rot_z + math.radians(20)))
        build_flower_box(f"CottageA_FlowerBox_{w_i}", uf_w_pos + mat_rot_cot @ Vector((-0.15, 0, -0.72)), size=(0.24, 1.10, 0.22), rot=(0, 0, cot_rot_z + math.pi/2))

    # Roof & Chimney
    roof_a_z = cot_z + cot_h/2.0
    build_terracotta_roof("CottageA_Roof", cot_local_to_world(0, 0, roof_a_z), width=cot_d + 0.6, depth=cot_w + 0.8, height=2.7, pitch_deg=45.0, sag=0.06, rot=(0, 0, cot_rot_z + math.pi/2))
    build_chimney("CottageA_Chimney", cot_local_to_world(1.0, -1.2, roof_a_z + 1.7), size=(0.7, 0.7, 2.2), rot=(0, 0, cot_rot_z))

    # Cottage 2 (Midground Right)
    cot_b_rot_z = math.radians(-10.0)
    mat_rot_cot_b = Matrix.Rotation(cot_b_rot_z, 4, 'Z')
    
    cot_b_center = Vector((5.0, 7.8, 0.0))
    cot_b_gz = get_terrain_z(cot_b_center.x - 2.0, cot_b_center.y)
    cot_b_center.z = cot_b_gz
    
    cot_b_w = 4.0
    cot_b_d = 4.8
    cot_b_h = 6.6
    cot_b_z = 0.5 + cot_b_h/2.0
    
    def cot_b_local_to_world(lx, ly, lz):
        return cot_b_center + mat_rot_cot_b @ Vector((lx, ly, lz))
        
    build_box("CottageB_Foundation", (cot_b_w, cot_b_d, 2.4), cot_b_local_to_world(0, 0, -0.4), mat_sandstone_dark, rot=(0, 0, cot_b_rot_z))
    build_box("CottageB_Main_Wall", (cot_b_w, cot_b_d, cot_b_h), cot_b_local_to_world(0, 0, cot_b_z), mat_sandstone, rot=(0, 0, cot_b_rot_z))
    
    cot_b_facade_lx = -cot_b_w / 2.0
    b_win_pos = cot_b_local_to_world(cot_b_facade_lx - 0.02, -0.5, cot_b_z + 1.1)
    build_box("CottageB_Win_Frame", (0.22, 1.05, 1.35), b_win_pos, mat_celadon, rot=(0, 0, cot_b_rot_z))
    build_box("CottageB_Win_Glass", (0.04, 0.88, 1.15), b_win_pos - mat_rot_cot_b @ Vector((0.04, 0, 0)), mat_glass, rot=(0, 0, cot_b_rot_z))
    build_box("CottageB_Shutter_L", (0.06, 0.44, 1.30), b_win_pos + mat_rot_cot_b @ Vector((-0.05, -0.68, 0)), mat_celadon, rot=(0, 0, cot_b_rot_z + math.radians(-16)))
    build_box("CottageB_Shutter_R", (0.06, 0.44, 1.30), b_win_pos + mat_rot_cot_b @ Vector((-0.05, 0.68, 0)), mat_celadon, rot=(0, 0, cot_b_rot_z + math.radians(16)))
    build_flower_box("CottageB_FlowerBox", b_win_pos + mat_rot_cot_b @ Vector((-0.15, 0, -0.72)), size=(0.24, 1.05, 0.22), rot=(0, 0, cot_b_rot_z + math.pi/2))
    
    roof_b_z = cot_b_z + cot_b_h/2.0
    build_terracotta_roof("CottageB_Roof", cot_b_local_to_world(0, 0, roof_b_z), width=cot_b_d + 0.6, depth=cot_b_w + 0.8, height=2.5, pitch_deg=44.0, sag=0.055, rot=(0, 0, cot_b_rot_z + math.pi/2))
    build_chimney("CottageB_Chimney", cot_b_local_to_world(1.0, 0.8, roof_b_z + 1.5), size=(0.65, 0.65, 2.0), rot=(0, 0, cot_b_rot_z))

    # ---------------------------------------------------------
    # 9. ARCHITECTURE: HILLTOP ROMANESQUE CHAPEL (Background, Y = 22.0)
    # ---------------------------------------------------------
    print("Constructing Hilltop Romanesque Chapel...")
    chap_rot_z = math.radians(-8.0)
    chap_x = 2.4
    chap_y = 22.0
    chap_gz = get_terrain_z(chap_x, chap_y) # ~6.2m
    
    nave_w = 4.4
    nave_d = 6.8
    nave_h = 5.4
    nave_z = chap_gz + nave_h/2.0
    build_box("Chapel_Nave_Wall", (nave_w, nave_d, nave_h), Vector((chap_x, chap_y, nave_z)), mat_sandstone, rot=(0, 0, chap_rot_z))
    
    for bx_s in [-1, 1]:
        for by_s in [-1, 1]:
            but_x = chap_x + bx_s * (nave_w/2.0 + 0.22)
            but_y = chap_y + by_s * (nave_d/2.0 - 0.40)
            build_box(f"Chapel_Buttress_{bx_s}_{by_s}", (0.55, 0.55, nave_h * 0.85), Vector((but_x, but_y, chap_gz + nave_h*0.42)), mat_sandstone_dark, rot=(0, 0, chap_rot_z))
            
    portal_x = chap_x
    portal_y = chap_y - nave_d/2.0 - 0.05
    portal_z = chap_gz + 1.3
    build_box("Chapel_Portal_Arch", (1.5, 0.35, 2.3), Vector((portal_x, portal_y, portal_z)), mat_sandstone_dark, rot=(0, 0, chap_rot_z))
    build_cylinder("Chapel_Portal_Arch_Top", 0.70, 0.35, Vector((portal_x, portal_y, portal_z + 1.15)), mat_sandstone_dark, rot=(math.pi/2, 0, chap_rot_z))
    build_box("Chapel_Portal_Door", (1.0, 0.15, 2.0), Vector((portal_x, portal_y + 0.10, portal_z - 0.10)), mat_wood_plank, rot=(0, 0, chap_rot_z))

    chap_roof_z = nave_z + nave_h/2.0
    build_terracotta_roof("Chapel_Roof", Vector((chap_x, chap_y, chap_roof_z)), width=nave_w + 0.8, depth=nave_d + 0.8, height=2.7, pitch_deg=46.0, sag=0.045, rot=(0, 0, chap_rot_z))

    belfry_w = 1.8
    belfry_d = 0.85
    belfry_h = 3.6
    belfry_x = chap_x
    belfry_y = chap_y - nave_d/2.0 + 0.45
    belfry_z = chap_roof_z + 1.8 + belfry_h/2.0
    
    build_box("Chapel_Belfry_Base", (belfry_w, belfry_d, belfry_h), Vector((belfry_x, belfry_y, belfry_z)), mat_sandstone, rot=(0, 0, chap_rot_z))
    build_cylinder("Chapel_Belfry_Arch", 0.44, belfry_d + 0.1, Vector((belfry_x, belfry_y, belfry_z + 0.2)), mat_sandstone_dark, rot=(math.pi/2, 0, chap_rot_z))
    
    bell_z = belfry_z + 0.15
    build_cylinder("Chapel_Bronze_Bell", 0.22, 0.38, Vector((belfry_x, belfry_y, bell_z)), mat_bronze, rot=(0, 0, chap_rot_z), col=col_arch)
    
    m_spire = bpy.data.meshes.new("Mesh_Chapel_Spire")
    o_spire = bpy.data.objects.new("Chapel_Spire", m_spire)
    col_arch.objects.link(o_spire)
    bm_sp = bmesh.new()
    bmesh.ops.create_cone(bm_sp, cap_ends=True, segments=4, radius1=1.20, radius2=0.02, depth=1.8, matrix=Matrix.Rotation(math.pi/4, 4, 'Z'))
    bm_sp.to_mesh(m_spire)
    bm_sp.free()
    o_spire.location = Vector((belfry_x, belfry_y, belfry_z + belfry_h/2.0 + 0.90))
    o_spire.rotation_euler = Euler((0, 0, chap_rot_z), 'XYZ')
    st.apply_material(o_spire, mat_slate)
    
    cross_z = belfry_z + belfry_h/2.0 + 1.8 + 0.50
    build_box("Chapel_Cross_V", (0.06, 0.06, 1.00), Vector((belfry_x, belfry_y, cross_z)), mat_iron, rot=(0, 0, chap_rot_z))
    build_box("Chapel_Cross_H", (0.55, 0.06, 0.06), Vector((belfry_x, belfry_y, cross_z + 0.15)), mat_iron, rot=(0, 0, chap_rot_z))

    # ---------------------------------------------------------
    # 10. STORYTELLING PROPS & NARRATIVE ASSETS
    # ---------------------------------------------------------
    print("Placing storytelling props (Bicycle, Cat, Lantern, Easel, Flower Pots)...")
    
    # 1. Vintage Teal Commuter Bicycle outside Cafe (Leaning along street edge)
    bike_pos = cafe_local_to_world(cafe_facade_lx + 0.35, -1.2, 0.0)
    bike_z = get_terrain_z(bike_pos.x, bike_pos.y)
    bike_pos.z = bike_z
    
    build_cylinder("Bike_Wheel_F", 0.32, 0.04, bike_pos + mat_rot_cafe @ Vector((0, -0.55, 0.32)), mat_iron, rot=(0, math.pi/2, cafe_rot_z), col=col_props)
    build_cylinder("Bike_Wheel_R", 0.32, 0.04, bike_pos + mat_rot_cafe @ Vector((0, 0.55, 0.32)), mat_iron, rot=(0, math.pi/2, cafe_rot_z), col=col_props)
    build_box("Bike_Frame_Main", (0.05, 0.70, 0.05), bike_pos + mat_rot_cafe @ Vector((0, -0.05, 0.45)), mat_bike_teal, rot=(math.radians(45), 0, cafe_rot_z), col=col_props)
    build_box("Bike_Frame_SeatTube", (0.05, 0.05, 0.55), bike_pos + mat_rot_cafe @ Vector((0, 0.25, 0.50)), mat_bike_teal, rot=(math.radians(-15), 0, cafe_rot_z), col=col_props)
    build_box("Bike_Frame_ChainStay", (0.04, 0.60, 0.04), bike_pos + mat_rot_cafe @ Vector((0, 0.25, 0.32)), mat_bike_teal, rot=(0, 0, cafe_rot_z), col=col_props)
    build_box("Bike_Saddle", (0.16, 0.24, 0.06), bike_pos + mat_rot_cafe @ Vector((0, 0.20, 0.80)), mat_bike_leather, rot=(0, 0, cafe_rot_z), col=col_props)
    build_box("Bike_Stem", (0.04, 0.04, 0.30), bike_pos + mat_rot_cafe @ Vector((0, -0.45, 0.75)), mat_bike_metal, rot=(0, 0, cafe_rot_z), col=col_props)
    build_box("Bike_Handlebars", (0.50, 0.04, 0.04), bike_pos + mat_rot_cafe @ Vector((0, -0.45, 0.90)), mat_bike_metal, rot=(0, 0, cafe_rot_z), col=col_props)
    
    basket_pos = bike_pos + mat_rot_cafe @ Vector((0.05, -0.52, 0.88))
    build_box("Bike_Wicker_Basket", (0.35, 0.28, 0.24), basket_pos, mat_wicker, rot=(0, 0, cafe_rot_z), col=col_props)
    build_potted_plant("Bike_Daisy_Cluster", basket_pos - Vector((0, 0, 0.10)), plant_type="daisy", scale=0.5, col=col_props)

    # 2. Folding Chalkboard Menu Easel outside Café
    ease_pos = cafe_local_to_world(cafe_facade_lx + 0.45, 0.6, 0.0)
    ease_z = get_terrain_z(ease_pos.x, ease_pos.y)
    ease_pos.z = ease_z
    build_box("Easel_Leg_F", (0.55, 0.04, 0.95), ease_pos + mat_rot_cafe @ Vector((0, 0, 0.45)), mat_wood_plank, rot=(0, math.radians(12), cafe_rot_z), col=col_props)
    build_box("Easel_Leg_B", (0.55, 0.04, 0.95), ease_pos + mat_rot_cafe @ Vector((0.18, 0, 0.45)), mat_wood_plank, rot=(0, math.radians(-12), cafe_rot_z), col=col_props)
    build_box("Easel_Board", (0.48, 0.03, 0.70), ease_pos + mat_rot_cafe @ Vector((-0.02, 0, 0.48)), mat_chalkboard, rot=(0, math.radians(12), cafe_rot_z), col=col_props)
    build_box("Easel_Chalk_Lines", (0.40, 0.01, 0.55), ease_pos + mat_rot_cafe @ Vector((-0.03, -0.02, 0.48)), mat_chalk_text, rot=(0, math.radians(12), cafe_rot_z), col=col_props)

    # 3. Peaceful Calico Cat Curled on Cottage 1 Sunlit Step (Grounded!)
    cat_spot = cot_local_to_world(cot_facade_lx - 0.75, -1.4, 0.0)
    cat_gz = get_terrain_z(cat_spot.x, cat_spot.y)
    
    m_cat = bpy.data.meshes.new("Mesh_Calico_Cat")
    o_cat = bpy.data.objects.new("Calico_Cat", m_cat)
    col_props.objects.link(o_cat)
    bm_cat = bmesh.new()
    bmesh.ops.create_icosphere(bm_cat, subdivisions=2, radius=0.14, matrix=Matrix.Translation((0, 0, 0.08)) @ Matrix.Scale(1.4, 4, (1,0,0)) @ Matrix.Scale(0.9, 4, (0,1,0)))
    bmesh.ops.create_icosphere(bm_cat, subdivisions=2, radius=0.09, matrix=Matrix.Translation((-0.14, 0.05, 0.12)))
    bmesh.ops.create_cone(bm_cat, cap_ends=True, segments=3, radius1=0.035, radius2=0.005, depth=0.06, matrix=Matrix.Translation((-0.18, 0.08, 0.20)) @ Matrix.Rotation(math.radians(30), 4, 'Y'))
    bmesh.ops.create_cone(bm_cat, cap_ends=True, segments=3, radius1=0.035, radius2=0.005, depth=0.06, matrix=Matrix.Translation((-0.12, 0.12, 0.20)) @ Matrix.Rotation(math.radians(-30), 4, 'X'))
    bmesh.ops.create_cone(bm_cat, cap_ends=True, segments=6, radius1=0.030, radius2=0.015, depth=0.24, matrix=Matrix.Translation((0.15, -0.08, 0.05)) @ Matrix.Rotation(math.radians(75), 4, 'Z'))
    bm_cat.to_mesh(m_cat)
    bm_cat.free()
    o_cat.location = Vector((cat_spot.x, cat_spot.y, cat_gz + 0.18))
    o_cat.rotation_euler = Euler((0, 0, cot_rot_z + math.radians(20)), 'XYZ')
    st.apply_material(o_cat, mat_cat)

    # 4. Wrought-Iron Street Bracket Lantern on Cottage 1 Wall
    lan_pos = cot_local_to_world(cot_facade_lx - 0.05, -0.2, 0.5 + 2.8)
    build_box("Lantern_Bracket_H", (0.45, 0.05, 0.05), lan_pos + mat_rot_cot @ Vector((-0.22, 0, 0)), mat_iron, rot=(0, 0, cot_rot_z), col=col_props)
    build_box("Lantern_Bracket_Diag", (0.35, 0.04, 0.04), lan_pos + mat_rot_cot @ Vector((-0.18, 0, -0.18)), mat_iron, rot=(math.radians(-45), 0, cot_rot_z), col=col_props)
    build_cylinder("Lantern_Glass", 0.14, 0.32, lan_pos + mat_rot_cot @ Vector((-0.40, 0, -0.20)), mat_lantern_glow, segments=6, rot=(0, 0, cot_rot_z), col=col_props)
    
    m_lcap = bpy.data.meshes.new("Mesh_Lantern_Cap")
    o_lcap = bpy.data.objects.new("Lantern_Cap", m_lcap)
    col_props.objects.link(o_lcap)
    bm_lc = bmesh.new()
    bmesh.ops.create_cone(bm_lc, cap_ends=True, segments=6, radius1=0.18, radius2=0.02, depth=0.16)
    bm_lc.to_mesh(m_lcap)
    bm_lc.free()
    o_lcap.location = lan_pos + mat_rot_cot @ Vector((-0.40, 0, -0.02))
    st.apply_material(o_lcap, mat_iron)

    # 5. Terracotta Flower Pots (Thresholds, steps, road margins - all grounded with get_terrain_z!)
    raw_pot_spots = [
        # Boulangerie Porch
        (boul_local_to_world(facade_lx + 0.25, -2.1, 0.0), "geranium", 0.65),
        (boul_local_to_world(facade_lx + 0.25, -0.3, 0.0), "lavender", 0.60),
        (boul_local_to_world(facade_lx + 0.25, 1.8, 0.0), "geranium", 0.55),
        # Cottage 1 Steps & Flanks
        (cot_local_to_world(cot_facade_lx - 0.25, -2.0, 0.0), "lavender", 0.65),
        (cot_local_to_world(cot_facade_lx - 0.75, -2.0, 0.0), "lavender", 0.60),
        (cot_local_to_world(cot_facade_lx - 0.25, 1.8, 0.0), "geranium", 0.60),
        # Roadside curb pots
        (Vector((-1.85, 1.8, 0.0)), "lavender", 0.60),
        (Vector((-1.95, 7.8, 0.0)), "geranium", 0.60)
    ]
    for idx, (p_pos, p_type, p_scl) in enumerate(raw_pot_spots):
        pgz = get_terrain_z(p_pos.x, p_pos.y)
        build_potted_plant(f"Terracotta_Pot_{idx}", Vector((p_pos.x, p_pos.y, pgz + 0.08)), plant_type=p_type, scale=p_scl, col=col_props)

    # ---------------------------------------------------------
    # 11. BOTANICAL STRATIFICATION & WILDFLOWERS
    # ---------------------------------------------------------
    print("Scattering 3-tier botanical ecosystem (Poppies, Daisies, Buttercups, Clover, Grass)...")
    
    def scatter_flower_type(name, fl_type, spots, base_mat, center_mat=None):
        mesh_f = bpy.data.meshes.new(f"Mesh_{name}")
        obj_f = bpy.data.objects.new(name, mesh_f)
        col_veg.objects.link(obj_f)
        bm = bmesh.new()
        
        mesh_s = bpy.data.meshes.new(f"Mesh_{name}_Stems")
        obj_s = bpy.data.objects.new(f"{name}_Stems", mesh_s)
        col_veg.objects.link(obj_s)
        bm_s = bmesh.new()
        
        mesh_c = None
        obj_c = None
        bm_c = None
        if center_mat:
            mesh_c = bpy.data.meshes.new(f"Mesh_{name}_Centers")
            obj_c = bpy.data.objects.new(f"{name}_Centers", mesh_c)
            col_veg.objects.link(obj_c)
            bm_c = bmesh.new()
            
        for cx, cy, count in spots:
            for _ in range(count):
                fx = cx + random.uniform(-0.45, 0.45)
                fy = cy + random.uniform(-0.45, 0.45)
                fz = get_terrain_z(fx, fy)
                
                stem_h = random.uniform(0.25, 0.48)
                trans_stem = Matrix.Translation((fx, fy, fz + stem_h/2.0)) @ Matrix.Rotation(random.uniform(-0.12, 0.12), 4, 'X')
                bmesh.ops.create_cone(bm_s, cap_ends=True, segments=3, radius1=0.010, radius2=0.004, depth=stem_h, matrix=trans_stem)
                
                blossom_z = fz + stem_h
                if fl_type == "poppy":
                    mat_head = Matrix.Translation((fx, fy, blossom_z)) @ Matrix.Rotation(random.uniform(-0.2, 0.2), 4, 'Z')
                    bmesh.ops.create_cone(bm, cap_ends=False, segments=6, radius1=0.075, radius2=0.02, depth=0.05, matrix=mat_head)
                    if bm_c:
                        bmesh.ops.create_icosphere(bm_c, subdivisions=1, radius=0.025, matrix=Matrix.Translation((fx, fy, blossom_z + 0.02)))
                elif fl_type == "daisy":
                    mat_head = Matrix.Translation((fx, fy, blossom_z))
                    if bm_c:
                        bmesh.ops.create_icosphere(bm_c, subdivisions=1, radius=0.028, matrix=mat_head)
                    for p_i in range(6):
                        p_ang = p_i * (math.pi / 3.0)
                        mat_pet = mat_head @ Matrix.Rotation(p_ang, 4, 'Z') @ Matrix.Translation((0.045, 0, 0))
                        bmesh.ops.create_cube(bm, size=1.0, matrix=mat_pet @ Matrix.Scale(0.04, 4, (1,0,0)) @ Matrix.Scale(0.022, 4, (0,1,0)) @ Matrix.Scale(0.005, 4, (0,0,1)))
                else:
                    bmesh.ops.create_icosphere(bm, subdivisions=1, radius=0.05, matrix=Matrix.Translation((fx, fy, blossom_z)))
                    
        bm.to_mesh(mesh_f)
        bm.free()
        st.apply_material(obj_f, base_mat)
        
        bm_s.to_mesh(mesh_s)
        bm_s.free()
        st.apply_material(obj_s, mat_flower_stem)
        
        if bm_c:
            bm_c.to_mesh(mesh_c)
            bm_c.free()
            st.apply_material(obj_c, center_mat)

    # Poppy spots
    poppy_spots = [
        (-1.6, -2.4, 16),
        (-1.7, -1.0, 14),
        (1.6, -1.8, 16),
        (1.8, 0.2, 14),
        (2.0, 5.2, 12),
        (2.2, 12.0, 14),
        (1.0, 19.0, 12)
    ]
    scatter_flower_type("Poppies_Field", "poppy", poppy_spots, mat_poppy, mat_poppy_center)

    # Daisy spots
    daisy_spots = [
        (-1.2, -1.8, 20),
        (1.2, -2.4, 22),
        (1.9, 1.8, 18),
        (-1.4, 4.2, 14),
        (-1.1, 9.5, 14),
        (1.4, 15.5, 16)
    ]
    scatter_flower_type("Daisies_Field", "daisy", daisy_spots, mat_daisy_petal, mat_daisy_center)

    # Buttercup spots
    buttercup_spots = [
        (-1.3, -0.4, 18),
        (1.1, -1.0, 20),
        (1.6, 7.5, 16),
    ]
    scatter_flower_type("Buttercups_Field", "buttercup", buttercup_spots, mat_buttercup)

    # Clover spots
    clover_spots = [
        (-1.6, 0.4, 14),
        (1.4, 0.6, 16),
        (1.8, 9.5, 14),
    ]
    scatter_flower_type("Clover_Field", "clover", clover_spots, mat_clover)

    # 2. Tall Meadow Fescue Grass Verges
    mesh_grass_verge = bpy.data.meshes.new("Mesh_Tall_Grass")
    obj_grass_verge = bpy.data.objects.new("Tall_Grass_Verges", mesh_grass_verge)
    col_veg.objects.link(obj_grass_verge)
    
    bm_gv = bmesh.new()
    for gy in [y * 0.45 - 3.5 for y in range(50)]:
        rc = road_center_x(gy)
        for side in [-1, 1]:
            gx = rc + side * random.uniform(1.80, 3.2)
            gz = get_terrain_z(gx, gy)
            
            for _ in range(5):
                ang = random.uniform(0, math.pi * 2)
                tilt = random.uniform(0.15, 0.45)
                gh = random.uniform(0.38, 0.70)
                
                mat_tuft = Matrix.Translation((gx, gy, gz)) @ Matrix.Rotation(ang, 4, 'Z') @ Matrix.Rotation(tilt, 4, 'X')
                bmesh.ops.create_cone(bm_gv, cap_ends=False, segments=3, radius1=0.035, radius2=0.003, depth=gh, matrix=mat_tuft @ Matrix.Translation((0, 0, gh/2.0)))
                
    bm_gv.to_mesh(mesh_grass_verge)
    bm_gv.free()
    st.apply_material(obj_grass_verge, mat_grass)

    # 3. Climbing Wall Ivy
    def build_wall_ivy(name, loc, size=(1.2, 0.3, 3.2)):
        mesh_ivy = bpy.data.meshes.new(f"Mesh_{name}")
        obj_ivy = bpy.data.objects.new(name, mesh_ivy)
        col_veg.objects.link(obj_ivy)
        bm_ivy = bmesh.new()
        
        for _ in range(20):
            ix = random.uniform(-size[0]/2.0, size[0]/2.0)
            iy = random.uniform(-size[1]/2.0, size[1]/2.0)
            iz = random.uniform(-size[2]/2.0, size[2]/2.0)
            rad = random.uniform(0.18, 0.38)
            bmesh.ops.create_icosphere(bm_ivy, subdivisions=1, radius=rad, matrix=Matrix.Translation((ix, iy, iz)) @ Matrix.Scale(0.3, 4, (0,1,0)))
            
        bm_ivy.to_mesh(mesh_ivy)
        bm_ivy.free()
        obj_ivy.location = loc
        st.apply_material(obj_ivy, mat_leaf_canopy)
        return obj_ivy

    build_wall_ivy("Ivy_Boulangerie_Corner", boul_local_to_world(facade_lx + 0.1, -2.4, 2.2))
    build_wall_ivy("Ivy_Cafe_Front", cafe_local_to_world(cafe_facade_lx + 0.1, -2.2, 2.0))
    build_wall_ivy("Ivy_CottageA_Corner", cot_local_to_world(cot_facade_lx - 0.1, -2.4, 2.4))

    # 4. Stylized Deciduous Anime Canopy Trees (Ghibli Fluffy Volumes)
    print("Building hillside anime canopy trees...")
    def build_anime_canopy_tree(name, loc, height=8.5, radius=3.2):
        mesh_t = bpy.data.meshes.new(f"Mesh_{name}_Trunk")
        obj_t = bpy.data.objects.new(f"{name}_Trunk", mesh_t)
        col_veg.objects.link(obj_t)
        bm_t = bmesh.new()
        
        n_rings = 7
        curve_dir = random.uniform(-0.35, 0.35)
        for r_i in range(n_rings):
            t = r_i / (n_rings - 1)
            tz = t * height * 0.72
            tx = (t ** 1.8) * curve_dir * 1.2
            ty = (t ** 1.5) * random.uniform(-0.15, 0.15)
            rad = (1.0 - t * 0.55) * 0.40
            bmesh.ops.create_cone(bm_t, cap_ends=True, segments=8, radius1=rad, radius2=rad*0.8, depth=height*0.72/n_rings, matrix=Matrix.Translation((tx, ty, tz)))
        bm_t.to_mesh(mesh_t)
        bm_t.free()
        obj_t.location = loc
        st.apply_material(obj_t, mat_tree_bark)
        
        mesh_c = bpy.data.meshes.new(f"Mesh_{name}_Canopy")
        obj_c = bpy.data.objects.new(f"{name}_Canopy", mesh_c)
        col_veg.objects.link(obj_c)
        bm_c = bmesh.new()
        
        canopy_z = height * 0.68
        for _ in range(8):
            cx = random.uniform(-radius*0.55, radius*0.55) + curve_dir * 0.7
            cy = random.uniform(-radius*0.55, radius*0.55)
            cz = canopy_z + random.uniform(-radius*0.25, radius*0.45)
            c_rad = radius * random.uniform(0.45, 0.75)
            bmesh.ops.create_icosphere(bm_c, subdivisions=2, radius=c_rad, matrix=Matrix.Translation((cx, cy, cz)) @ Matrix.Scale(1.15, 4, (1,0,0)) @ Matrix.Scale(1.0, 4, (0,1,0)) @ Matrix.Scale(0.85, 4, (0,0,1)))
            
        bm_c.to_mesh(mesh_c)
        bm_c.free()
        obj_c.location = loc
        st.apply_material(obj_c, mat_leaf_canopy)
        return obj_t

    # Hillside Canopy Trees (Framing village & chapel)
    tree_spots = [
        # Hilltop Grove behind & beside Chapel (Y = 24 to 32)
        (Vector((-1.5, 27.0, get_terrain_z(-1.5, 27.0))), 8.5, 3.4),
        (Vector((6.5, 27.5, get_terrain_z(6.5, 27.5))), 9.0, 3.6),
        (Vector((2.0, 30.5, get_terrain_z(2.0, 30.5))), 10.0, 4.0),
        (Vector((5.5, 31.5, get_terrain_z(5.5, 31.5))), 10.5, 4.2),
        (Vector((-4.0, 29.0, get_terrain_z(-4.0, 29.0))), 8.8, 3.5),
        # Midground Hillside Flanks
        (Vector((-6.8, 14.0, get_terrain_z(-6.8, 14.0))), 7.8, 3.2),
        (Vector((7.5, 15.0, get_terrain_z(7.5, 15.0))), 8.0, 3.2),
        (Vector((-7.2, 7.0, get_terrain_z(-7.2, 7.0))), 7.2, 2.8),
        (Vector((7.8, 8.5, get_terrain_z(7.8, 8.5))), 7.5, 3.0),
    ]
    for idx, (t_loc, t_h, t_r) in enumerate(tree_spots):
        build_anime_canopy_tree(f"Canopy_Tree_{idx}", t_loc, height=t_h, radius=t_r)

    # ---------------------------------------------------------
    # 12. WEATHERED TERRACE BOULDERS
    # ---------------------------------------------------------
    print("Scattering sandstone boulders...")
    boulder_spots = [
        (Vector((-1.9, -1.0, get_terrain_z(-1.9, -1.0))), 0.7),
        (Vector((2.0, 0.5, get_terrain_z(2.0, 0.5))), 0.8),
        (Vector((-1.6, 9.5, get_terrain_z(-1.6, 9.5))), 1.0),
        (Vector((2.6, 13.5, get_terrain_z(2.6, 13.5))), 1.2),
        (Vector((-0.5, 21.5, get_terrain_z(-0.5, 21.5))), 1.4),
        (Vector((5.2, 23.0, get_terrain_z(5.2, 23.0))), 1.5),
    ]
    for b_idx, (b_loc, b_scl) in enumerate(boulder_spots):
        mesh_b = bpy.data.meshes.new(f"Mesh_Boulder_{b_idx}")
        obj_b = bpy.data.objects.new(f"Boulder_{b_idx}", mesh_b)
        col_terrain.objects.link(obj_b)
        bm_b = bmesh.new()
        bmesh.ops.create_icosphere(bm_b, subdivisions=2, radius=b_scl * 0.75, matrix=Matrix.Scale(1.3, 4, (1,0,0)) @ Matrix.Scale(1.0, 4, (0,1,0)) @ Matrix.Scale(0.75, 4, (0,0,1)))
        bm_b.to_mesh(mesh_b)
        bm_b.free()
        obj_b.location = b_loc
        st.apply_material(obj_b, mat_sandstone)

    # ---------------------------------------------------------
    # 13. ENVIRONMENT: MOUNTAIN RIDGES, CLOUDS & SKY
    # ---------------------------------------------------------
    print("Creating distant mountain ridges, cumulus clouds, and sky...")
    
    mesh_mount = bpy.data.meshes.new("Mesh_Distant_Mountains")
    obj_mount = bpy.data.objects.new("Distant_Mountains", mesh_mount)
    col_env.objects.link(obj_mount)
    bm_m = bmesh.new()
    
    m_nx = 32
    m_ny = 8
    m_verts = []
    for j in range(m_ny):
        my = 34.0 + j * 2.2
        row = []
        for i in range(m_nx):
            mx = -26.0 + i * 1.7
            mz = 9.0 + 4.2 * math.sin(mx * 0.14 + my * 0.08) + 2.0 * math.cos(mx * 0.24) + (my - 34.0) * 0.35
            v = bm_m.verts.new((mx, my, mz))
            row.append(v)
        m_verts.append(row)
        
    for j in range(m_ny - 1):
        for i in range(m_nx - 1):
            bm_m.faces.new((m_verts[j][i], m_verts[j][i+1], m_verts[j+1][i+1], m_verts[j+1][i]))
            
    bm_m.to_mesh(mesh_mount)
    bm_m.free()
    st.apply_material(obj_mount, mat_mountain)

    # Stylized Cumulus Clouds
    def build_cumulus_cloud(name, loc, size=(10.0, 5.0, 4.0)):
        mesh_c = bpy.data.meshes.new(f"Mesh_{name}")
        obj_c = bpy.data.objects.new(name, mesh_c)
        col_env.objects.link(obj_c)
        bm_cl = bmesh.new()
        
        for _ in range(8):
            px = random.uniform(-size[0]*0.35, size[0]*0.35)
            py = random.uniform(-size[1]*0.35, size[1]*0.35)
            pz = random.uniform(0.0, size[2]*0.4)
            prad = random.uniform(size[2]*0.35, size[2]*0.65)
            bmesh.ops.create_icosphere(bm_cl, subdivisions=2, radius=prad, matrix=Matrix.Translation((px, py, pz)) @ Matrix.Scale(1.2, 4, (1,0,0)) @ Matrix.Scale(1.0, 4, (0,1,0)) @ Matrix.Scale(0.75, 4, (0,0,1)))
            
        bm_cl.to_mesh(mesh_c)
        bm_cl.free()
        obj_c.location = loc
        st.apply_material(obj_c, mat_cloud)
        return obj_c

    build_cumulus_cloud("Cloud_Left", Vector((-8.0, 28.0, 16.0)), size=(10.0, 5.0, 3.8))
    build_cumulus_cloud("Cloud_Center", Vector((3.0, 31.0, 18.0)), size=(12.0, 6.0, 4.2))
    build_cumulus_cloud("Cloud_Right", Vector((12.0, 29.0, 15.5)), size=(9.0, 4.8, 3.5))

    # Swallows
    mesh_birds = bpy.data.meshes.new("Mesh_Swallows")
    obj_birds = bpy.data.objects.new("Swallow_Silhouettes", mesh_birds)
    col_env.objects.link(obj_birds)
    bm_b = bmesh.new()
    swallow_coords = [
        Vector((-1.2, 14.0, 10.5)),
        Vector((-0.4, 16.0, 11.8)),
        Vector((4.2, 18.0, 12.5))
    ]
    for b_pos in swallow_coords:
        bmesh.ops.create_cube(bm_b, size=0.25, matrix=Matrix.Translation(b_pos) @ Matrix.Scale(1.8, 4, (1,0,0)) @ Matrix.Scale(0.3, 4, (0,1,0)) @ Matrix.Scale(0.08, 4, (0,0,1)) @ Matrix.Rotation(math.radians(-25), 4, 'Y'))
    bm_b.to_mesh(mesh_birds)
    bm_b.free()
    st.apply_material(obj_birds, mat_iron)

    # ---------------------------------------------------------
    # 14. LIGHTING, WORLD & CINEMATIC CAMERA SETUP
    # ---------------------------------------------------------
    print("Setting up Golden Hour lighting and cinematic framing camera...")
    
    # World Anime Sky
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("World_Anime")
        bpy.context.scene.world = world
    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()
    
    w_out = w_nodes.new("ShaderNodeOutputWorld")
    w_bg = w_nodes.new("ShaderNodeBackground")
    w_ramp = w_nodes.new("ShaderNodeValToRGB")
    w_coord = w_nodes.new("ShaderNodeTexCoord")
    
    w_ramp.color_ramp.elements[0].position = 0.35
    w_ramp.color_ramp.elements[0].color = (0.75, 0.88, 0.96, 1.0)
    w_ramp.color_ramp.elements[1].position = 0.85
    w_ramp.color_ramp.elements[1].color = (0.18, 0.48, 0.82, 1.0)
    
    w_links.new(w_coord.outputs["Generated"], w_ramp.inputs["Fac"])
    w_links.new(w_ramp.outputs["Color"], w_bg.inputs["Color"])
    w_links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])
    w_bg.inputs["Strength"].default_value = 1.0

    # Key Sun Light (Warm amber sunlight casting lateral shadows from the left)
    sun_data = bpy.data.lights.new(name="Sun_Key", type='SUN')
    sun_data.energy = 4.2
    sun_data.color = (1.0, 0.90, 0.74) # 4800K warm amber
    sun_data.angle = math.radians(3.5)
    sun_obj = bpy.data.objects.new(name="Sun_Key", object_data=sun_data)
    col_lights.objects.link(sun_obj)
    sun_obj.rotation_euler = Euler((math.radians(48.0), math.radians(10.0), math.radians(292.0)), 'XYZ')

    # Sky Fill Light (Soft cerulean bounce fill)
    fill_data = bpy.data.lights.new(name="Sky_Fill", type='SUN')
    fill_data.energy = 1.2
    fill_data.color = (0.65, 0.82, 0.98) # 7500K cerulean bounce
    fill_obj = bpy.data.objects.new(name="Sky_Fill", object_data=fill_data)
    col_lights.objects.link(fill_obj)
    fill_obj.rotation_euler = Euler((math.radians(70.0), 0.0, math.radians(120.0)), 'XYZ')

    # Local Interior Bakery Light
    bakery_light_data = bpy.data.lights.new(name="Light_Bakery_Interior", type='POINT')
    bakery_light_data.energy = 60.0
    bakery_light_data.color = (1.0, 0.65, 0.20)
    bakery_light_data.shadow_soft_size = 0.5
    bakery_light_obj = bpy.data.objects.new(name="Light_Bakery_Interior", object_data=bakery_light_data)
    col_lights.objects.link(bakery_light_obj)
    bakery_light_obj.location = bay_pos - mat_rot_boul @ Vector((0.2, 0, 0))

    # Local Lantern Light
    lan_light_data = bpy.data.lights.new(name="Light_Street_Lantern", type='POINT')
    lan_light_data.energy = 25.0
    lan_light_data.color = (1.0, 0.72, 0.28)
    lan_light_data.shadow_soft_size = 0.3
    lan_light_obj = bpy.data.objects.new(name="Light_Street_Lantern", object_data=lan_light_data)
    col_lights.objects.link(lan_light_obj)
    lan_light_obj.location = lan_pos + mat_rot_cot @ Vector((-0.40, 0, -0.20))

    # Primary Camera Setup (Wide-Angle 28mm Eye Level looking down village street toward chapel)
    cam_data = bpy.data.cameras.new(name="Main_Camera")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 200.0
    
    cam_obj = bpy.data.objects.new("Main_Camera", object_data=cam_data)
    col_lights.objects.link(cam_obj)
    
    # Vantage point: X = 0.0, Y = -2.8, Z = 1.65, tilted up slightly looking at chapel
    cam_obj.location = Vector((0.0, -2.8, 1.65))
    cam_obj.rotation_euler = Euler((math.radians(93.5), 0.0, math.radians(2.0)), 'XYZ')
    
    bpy.context.scene.camera = cam_obj

    # Scene & Render Settings
    bpy.context.scene.render.engine = 'BLENDER_EEVEE'
    bpy.context.scene.render.resolution_x = 1920
    bpy.context.scene.render.resolution_y = 1080
    bpy.context.scene.view_settings.view_transform = 'AgX'
    bpy.context.scene.view_settings.look = 'AgX - Medium High Contrast'

    print("Scene construction complete! Saving scene.blend...")
    st.export_blend("scene.blend")
    print("scene.blend successfully generated!")

if __name__ == "__main__":
    run()
