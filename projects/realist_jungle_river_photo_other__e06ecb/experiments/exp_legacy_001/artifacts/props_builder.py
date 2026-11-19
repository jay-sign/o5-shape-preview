import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler
import random
import materials_lib

def build_drift_snag(collection, location=Vector((4.2, 2.8, -0.15))):
    """Build midground fallen ironwood snag branch with trapped river foam and water hyacinths."""
    bm = bmesh.new()
    
    # 1. Weathered snag branch
    p0 = Vector((-1.8, -0.6, 0.15))
    p1 = Vector((0.0, 0.0, 0.05))
    p2 = Vector((1.6, 0.8, -0.35))
    p3 = Vector((2.8, 1.2, -0.55))
    
    # Branch fork
    p_fork = Vector((0.8, -0.9, -0.2))
    
    # Main log
    for seg_pts, radii in [
        ([p0, p1, p2, p3], [0.22, 0.18, 0.14, 0.08]),
        ([p1, p_fork], [0.14, 0.07])
    ]:
        for i in range(len(seg_pts) - 1):
            pa = seg_pts[i]
            pb = seg_pts[i+1]
            ra = radii[i]
            rb = radii[i+1]
            
            tang = (pb - pa).normalized()
            up = Vector((0, 0, 1))
            side = tang.cross(up).normalized() * ra
            norm = side.cross(tang).normalized() * ra
            
            side_b = tang.cross(up).normalized() * rb
            norm_b = side_b.cross(tang).normalized() * rb
            
            # Simple 6-sided cylinder
            r1 = []
            r2 = []
            for s in range(6):
                ang = (s / 6.0) * 2.0 * math.pi
                r1.append(bm.verts.new(pa + side * math.cos(ang) + norm * math.sin(ang)))
                r2.append(bm.verts.new(pb + side_b * math.cos(ang) + norm_b * math.sin(ang)))
            for s in range(6):
                s_next = (s + 1) % 6
                bm.faces.new((r1[s], r2[s], r2[s_next], r1[s_next]))
                
    mesh_snag = bpy.data.meshes.new("Mesh_Drift_Snag")
    bm.to_mesh(mesh_snag)
    bm.free()
    mesh_snag.polygons.foreach_set("use_smooth", [True] * len(mesh_snag.polygons))
    
    snag_obj = bpy.data.objects.new("Hero_Drift_Snag", mesh_snag)
    snag_obj.location = location
    mat_bark = materials_lib.create_bark_shader()
    snag_obj.data.materials.append(mat_bark)
    collection.objects.link(snag_obj)
    
    # 2. Organic river foam cluster trapped against snag
    bm_foam = bmesh.new()
    random.seed(404)
    for _ in range(25):
        fx = random.uniform(-1.2, 0.8)
        fy = random.uniform(-0.8, 0.2)
        fz = 0.02 + random.uniform(-0.02, 0.04)
        rad = random.uniform(0.08, 0.22)
        mat_f = Matrix.Translation(Vector((fx, fy, fz))) @ Matrix.Diagonal(Vector((rad, rad*1.3, rad*0.35, 1.0)))
        bmesh.ops.create_icosphere(bm_foam, subdivisions=1, radius=1.0, matrix=mat_f)
        
    mesh_foam = bpy.data.meshes.new("Mesh_River_Foam")
    bm_foam.to_mesh(mesh_foam)
    bm_foam.free()
    foam_obj = bpy.data.objects.new("Hero_River_Foam", mesh_foam)
    foam_obj.location = location
    mat_foam = materials_lib.create_foam_shader()
    foam_obj.data.materials.append(mat_foam)
    collection.objects.link(foam_obj)
    
    # 3. Floating water hyacinths (Eichhornia crassipes)
    bm_hy = bmesh.new()
    for h in range(6):
        hx = random.uniform(-0.8, 0.6)
        hy = random.uniform(-0.6, 0.4)
        # Rounded bulbous leaves
        for leaf in range(5):
            lang = (leaf / 5.0) * 2.0 * math.pi
            lx = hx + math.cos(lang) * 0.12
            ly = hy + math.sin(lang) * 0.12
            mat_l = Matrix.Translation(Vector((lx, ly, 0.03))) @ Matrix.Diagonal(Vector((0.08, 0.08, 0.02, 1.0)))
            bmesh.ops.create_icosphere(bm_hy, subdivisions=1, radius=1.0, matrix=mat_l)
            
    mesh_hy = bpy.data.meshes.new("Mesh_Water_Hyacinths")
    bm_hy.to_mesh(mesh_hy)
    bm_hy.free()
    hy_obj = bpy.data.objects.new("Hero_Water_Hyacinths", mesh_hy)
    hy_obj.location = location
    mat_hy = materials_lib.create_hyacinth_shader()
    hy_obj.data.materials.append(mat_hy)
    collection.objects.link(hy_obj)
    
    return snag_obj

def build_tapir_tracks(collection, points):
    """Build 3-toed Lowland Tapir footprint impressions stamped into wet plastic mud."""
    bm = bmesh.new()
    
    for pt in points:
        # 3-toed hoof impression
        center = pt + Vector((0, 0, -0.015))
        # Central main pad
        mat_pad = Matrix.Translation(center) @ Matrix.Diagonal(Vector((0.06, 0.07, 0.02, 1.0)))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=mat_pad)
        
        # Three toes
        for toe_ang in [-0.5, 0.0, 0.5]:
            tx = math.sin(toe_ang) * 0.08
            ty = math.cos(toe_ang) * 0.08
            mat_toe = Matrix.Translation(center + Vector((tx, ty, 0.005))) @ Matrix.Diagonal(Vector((0.03, 0.04, 0.015, 1.0)))
            bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=mat_toe)
            
    mesh = bpy.data.meshes.new("Mesh_Tapir_Tracks")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Story_Tapir_Footprints", mesh)
    mat_mud = materials_lib.create_terrain_shader()
    obj.data.materials.append(mat_mud)
    collection.objects.link(obj)
    return obj

def build_damselflies(collection, locations):
    """Build electric-blue hovering damselflies catching specular highlights above water."""
    bm = bmesh.new()
    
    for loc in locations:
        # Slender thorax & abdomen
        p_head = loc + Vector((0, 0.04, 0))
        p_tail = loc - Vector((0, 0.08, 0))
        
        # Abdomen cylinder
        tang = (p_head - p_tail).normalized()
        side = Vector((1, 0, 0)) * 0.004
        up = Vector((0, 0, 1)) * 0.004
        
        v1 = bm.verts.new(p_tail - side)
        v2 = bm.verts.new(p_tail + side)
        v3 = bm.verts.new(p_head + side)
        v4 = bm.verts.new(p_head - side)
        bm.faces.new((v1, v2, v3, v4))
        
        # Four transparent iridescent wings
        for w_side in [-1, 1]:
            w_tip1 = loc + Vector((w_side * 0.06, 0.02, 0.015))
            w_tip2 = loc + Vector((w_side * 0.05, -0.02, 0.012))
            
            va = bm.verts.new(loc)
            vb = bm.verts.new(loc + Vector((w_side * 0.02, 0.01, 0.005)))
            vc = bm.verts.new(w_tip1)
            bm.faces.new((va, vb, vc))
            
            vd = bm.verts.new(loc)
            ve = bm.verts.new(loc + Vector((w_side * 0.02, -0.01, 0.005)))
            vf = bm.verts.new(w_tip2)
            bm.faces.new((vd, ve, vf))
            
    mesh = bpy.data.meshes.new("Mesh_Damselflies")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Story_Damselflies", mesh)
    mat_damsel = materials_lib.create_damselfly_shader()
    obj.data.materials.append(mat_damsel)
    collection.objects.link(obj)
    return obj

def build_heliconia_clump(collection, location=Vector((-6.5, -9.0, 1.2)), scale=1.0):
    """Build Heliconia rostrata with scarlet/yellow pendant lobster-claw inflorescences and paddle leaves."""
    bm = bmesh.new()
    random.seed(int(abs(location.x * 70 + location.y * 40)))
    
    # 1. Stems with paddle leaves
    for idx in range(4):
        ang = (idx / 4.0) * 2.0 * math.pi + random.uniform(-0.2, 0.2)
        h = random.uniform(2.0, 2.7) * scale
        
        p0 = Vector((0, 0, 0))
        p1 = Vector((math.cos(ang)*0.3, math.sin(ang)*0.3, h))
        
        # Arching paddle blade
        p_blade_top = p1 + Vector((math.cos(ang)*0.6, math.sin(ang)*0.6, 0.4))
        
        tang = (p_blade_top - p1).normalized()
        side = tang.cross(Vector((0, 0, 1))).normalized() * (0.22 * scale)
        
        v1 = bm.verts.new(p1 - side * 0.3)
        v2 = bm.verts.new(p1 + side * 0.3)
        v3 = bm.verts.new((p1 + p_blade_top)*0.5 + side)
        v4 = bm.verts.new((p1 + p_blade_top)*0.5 - side)
        v5 = bm.verts.new(p_blade_top)
        
        bm.faces.new((v1, v2, v3, v4))
        bm.faces.new((v4, v3, v5))
        
    mesh_fol = bpy.data.meshes.new("Mesh_Heliconia_Foliage")
    bm.to_mesh(mesh_fol)
    bm.free()
    
    obj_fol = bpy.data.objects.new("Rainforest_Heliconia_Foliage", mesh_fol)
    obj_fol.location = location
    mat_leaf = materials_lib.create_broadleaf_shader()
    obj_fol.data.materials.append(mat_leaf)
    collection.objects.link(obj_fol)
    
    # 2. Pendant zig-zagging lobster-claw flower spikes
    bm_flower = bmesh.new()
    p_flower_top = Vector((0.2, 0.1, 1.8 * scale))
    n_bracts = 6
    for b in range(n_bracts):
        # Zig-zagging scarlet/yellow bract
        b_side = 1 if b % 2 == 0 else -1
        b_z = p_flower_top.z - (b * 0.15 * scale)
        b_origin = Vector((p_flower_top.x + b_side * 0.03, p_flower_top.y, b_z))
        b_tip = b_origin + Vector((b_side * 0.25 * scale, 0, -0.06 * scale))
        
        v_a = bm_flower.verts.new(b_origin)
        v_b = bm_flower.verts.new(b_origin + Vector((0, 0.04 * scale, 0.02 * scale)))
        v_c = bm_flower.verts.new(b_tip)
        v_d = bm_flower.verts.new(b_origin + Vector((0, -0.04 * scale, -0.02 * scale)))
        bm_flower.faces.new((v_a, v_b, v_c))
        bm_flower.faces.new((v_a, v_c, v_d))
        
    mesh_flower = bpy.data.meshes.new("Mesh_Heliconia_Flowers")
    bm_flower.to_mesh(mesh_flower)
    bm_flower.free()
    
    obj_flower = bpy.data.objects.new("Rainforest_Heliconia_Flowers", mesh_flower)
    obj_flower.location = location
    mat_flower = materials_lib.create_flower_shader()
    obj_flower.data.materials.append(mat_flower)
    collection.objects.link(obj_flower)
    
    return obj_fol

def build_peach_palm(collection, location=Vector((-16.0, -12.0, 5.0)), height=11.0):
    """Build Peach Palm (Bactris gasipaes) with clustered spiny ringed trunks and arching pinnate fronds."""
    bm = bmesh.new()
    random.seed(int(abs(location.x * 60 + location.y * 30)))
    
    # 2-3 clustered slender trunks
    n_trunks = 2
    for tr in range(n_trunks):
        ang_lean = (tr / n_trunks) * 2.0 * math.pi
        h = height * random.uniform(0.85, 1.05)
        
        pts = [
            Vector((random.uniform(-0.3, 0.3), random.uniform(-0.3, 0.3), 0)),
            Vector((math.cos(ang_lean)*0.3, math.sin(ang_lean)*0.3, h * 0.5)),
            Vector((math.cos(ang_lean)*0.8, math.sin(ang_lean)*0.8, h))
        ]
        
        # Trunk rings
        for i in range(len(pts) - 1):
            pa = pts[i]
            pb = pts[i+1]
            tang = (pb - pa).normalized()
            up = Vector((0, 0, 1))
            side = tang.cross(up).normalized() * 0.16
            norm = side.cross(tang).normalized() * 0.16
            
            r1 = []
            r2 = []
            for s in range(6):
                ang = (s / 6.0) * 2.0 * math.pi
                r1.append(bm.verts.new(pa + side * math.cos(ang) + norm * math.sin(ang)))
                r2.append(bm.verts.new(pb + side * math.cos(ang) + norm * math.sin(ang)))
            for s in range(6):
                s_next = (s + 1) % 6
                bm.faces.new((r1[s], r2[s], r2[s_next], r1[s_next]))
                
        # Arching pinnate fronds
        top_pt = pts[-1]
        n_fronds = 9
        for f in range(n_fronds):
            f_ang = (f / n_fronds) * 2.0 * math.pi
            f_len = 3.5
            p_f_mid = top_pt + Vector((math.cos(f_ang)*f_len*0.6, math.sin(f_ang)*f_len*0.6, 0.6))
            p_f_tip = top_pt + Vector((math.cos(f_ang)*f_len, math.sin(f_ang)*f_len, -0.8))
            
            v1 = bm.verts.new(top_pt)
            v2 = bm.verts.new(p_f_mid + Vector((0, 0, 0.2)))
            v3 = bm.verts.new(p_f_tip)
            bm.edges.new((v1, v2))
            bm.edges.new((v2, v3))
            
            # Feather leaflets
            side_f = Vector((-math.sin(f_ang), math.cos(f_ang), 0)) * 0.45
            va = bm.verts.new(p_f_mid - side_f)
            vb = bm.verts.new(p_f_mid + side_f)
            bm.faces.new((v1, va, v2))
            bm.faces.new((v1, v2, vb))
            
    mesh = bpy.data.meshes.new("Mesh_Peach_Palm")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    
    obj = bpy.data.objects.new("Rainforest_Peach_Palm", mesh)
    obj.location = location
    mat_bark = materials_lib.create_bark_shader()
    obj.data.materials.append(mat_bark)
    collection.objects.link(obj)
    return obj

def build_river_mist_volume(collection, bounds_min=(-15.0, -55.0, -0.5), bounds_max=(30.0, 55.0, 6.0)):
    """Build localized river evaporation haze domain with Henyey-Greenstein g=+0.72 forward scattering."""
    bm = bmesh.new()
    
    x0, y0, z0 = bounds_min
    x1, y1, z1 = bounds_max
    
    # Cube bounding volume
    verts = [
        bm.verts.new((x0, y0, z0)),
        bm.verts.new((x1, y0, z0)),
        bm.verts.new((x1, y1, z0)),
        bm.verts.new((x0, y1, z0)),
        bm.verts.new((x0, y0, z1)),
        bm.verts.new((x1, y0, z1)),
        bm.verts.new((x1, y1, z1)),
        bm.verts.new((x0, y1, z1)),
    ]
    
    faces = [
        (0, 1, 2, 3), # bottom
        (4, 7, 6, 5), # top
        (0, 4, 5, 1), # front
        (1, 5, 6, 2), # right
        (2, 6, 7, 3), # back
        (3, 7, 4, 0), # left
    ]
    for f in faces:
        bm.faces.new((verts[f[0]], verts[f[1]], verts[f[2]], verts[f[3]]))
        
    mesh = bpy.data.meshes.new("Mesh_River_Mist_Box")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Atmosphere_River_Mist_Domain", mesh)
    mat_mist = materials_lib.create_mist_shader()
    obj.data.materials.append(mat_mist)
    collection.objects.link(obj)
    return obj

def scatter_river_pebbles(collection, points):
    """Scatter smooth quartzite river stones along the point bar sand margin."""
    bm = bmesh.new()
    for pt in points:
        rad = random.uniform(0.04, 0.14)
        mat_p = Matrix.Translation(pt) @ Matrix.Diagonal(Vector((rad, rad*0.8, rad*0.5, 1.0)))
        bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1.0, matrix=mat_p)
        
    mesh = bpy.data.meshes.new("Mesh_River_Pebbles")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Env_River_Pebbles", mesh)
    mat_peb = materials_lib.create_pebble_shader()
    obj.data.materials.append(mat_peb)
    collection.objects.link(obj)
    return obj
