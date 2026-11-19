import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler, Quaternion
import random
import materials_lib

def create_cylinder_path(bm, points, radii, segments=8):
    """Extrude a smooth cylinder along a 3D path with per-vertex radii."""
    if len(points) < 2:
        return []
    
    rings = []
    for i, p in enumerate(points):
        if i == 0:
            tangent = (points[1] - points[0]).normalized()
        elif i == len(points) - 1:
            tangent = (points[-1] - points[-2]).normalized()
        else:
            tangent = (points[i+1] - points[i-1]).normalized()
            
        up = Vector((0, 0, 1))
        if abs(tangent.dot(up)) > 0.9:
            up = Vector((1, 0, 0))
        side = tangent.cross(up).normalized()
        normal = side.cross(tangent).normalized()
        
        r = radii[i]
        ring = []
        for s in range(segments):
            angle = (s / segments) * 2.0 * math.pi
            offset = (side * math.cos(angle) + normal * math.sin(angle)) * r
            v = bm.verts.new(p + offset)
            ring.append(v)
        rings.append(ring)
        
    for i in range(len(rings) - 1):
        for s in range(segments):
            s_next = (s + 1) % segments
            v1 = rings[i][s]
            v2 = rings[i+1][s]
            v3 = rings[i+1][s_next]
            v4 = rings[i][s_next]
            bm.faces.new((v1, v2, v3, v4))
            
    return rings

def create_leaf_cloud(bm, center_pos, size=(3.0, 3.0, 1.5), leaf_count=70, leaf_scale=0.55):
    """Generate realistic organic clusters of planar leaf cards with natural curvature."""
    for _ in range(leaf_count):
        theta = random.uniform(0, 2.0 * math.pi)
        phi = random.uniform(-0.5 * math.pi, 0.5 * math.pi)
        r = (random.random() ** 0.5)
        
        px = center_pos.x + math.cos(theta) * math.cos(phi) * size[0] * r
        py = center_pos.y + math.sin(theta) * math.cos(phi) * size[1] * r
        pz = center_pos.z + math.sin(phi) * size[2] * r
        pos = Vector((px, py, pz))
        
        outward = (pos - center_pos).normalized()
        yaw = math.atan2(outward.y, outward.x) + random.uniform(-0.6, 0.6)
        pitch = random.uniform(-0.35, 0.55)
        roll = random.uniform(-0.8, 0.8)
        
        rot = Euler((pitch, roll, yaw), 'XYZ').to_matrix()
        
        ll = leaf_scale * random.uniform(0.75, 1.25)
        lw = ll * 0.48
        
        p0 = pos
        p1 = pos + rot @ Vector((ll * 0.5, 0, 0.04 * ll))
        p2 = pos + rot @ Vector((ll, 0, -0.06 * ll))
        
        side_0 = rot @ Vector((0, lw * 0.25, 0))
        side_1 = rot @ Vector((0, lw * 0.50, 0))
        
        v0a = bm.verts.new(p0 - side_0)
        v0b = bm.verts.new(p0 + side_0)
        v1a = bm.verts.new(p1 - side_1)
        v1b = bm.verts.new(p1 + side_1)
        v2 = bm.verts.new(p2)
        
        bm.faces.new((v0a, v0b, v1b, v1a))
        bm.faces.new((v1a, v1b, v2))

def build_alocasia_leaf_mesh(bm, base_pos, length=1.7, width=0.82, angle_pitch=0.65, angle_yaw=0.0):
    """Generate high-detail sagittate Alocasia broadleaf with petiole, raised primary vein, and lobes."""
    petiole_len = length * 1.15
    petiole_pts = []
    petiole_radii = []
    n_pet = 9
    for i in range(n_pet):
        t = i / (n_pet - 1)
        arc_x = math.sin(angle_yaw) * (t * petiole_len * math.cos(angle_pitch * 0.5))
        arc_y = math.cos(angle_yaw) * (t * petiole_len * math.cos(angle_pitch * 0.5))
        arc_z = (math.sin(t * math.pi * 0.5) * petiole_len * math.sin(angle_pitch)) - (t**2 * 0.22)
        petiole_pts.append(base_pos + Vector((arc_x, arc_y, arc_z)))
        petiole_radii.append(0.048 * (1.0 - 0.45 * t))
        
    create_cylinder_path(bm, petiole_pts, petiole_radii, segments=6)
    
    leaf_origin = petiole_pts[-1]
    rot = Euler((math.radians(42.0) * angle_pitch, 0.0, angle_yaw), 'XYZ').to_matrix()
    
    seg_l = 15
    seg_w = 8
    verts_grid = []
    
    for i in range(seg_l + 1):
        t = i / seg_l
        if t < 0.2:
            w = width * (t / 0.2) * 0.95
            z_off = -math.sin(t * math.pi) * 0.08
        elif t < 0.65:
            w = width * (1.0 - 0.15 * (((t - 0.2) / 0.45) ** 2))
            z_off = math.sin((t - 0.2) / 0.45 * math.pi) * 0.06
        else:
            w = width * 0.85 * max(0.0, 1.0 - ((t - 0.65) / 0.35)) ** 1.3
            z_off = -math.sin((t - 0.65) / 0.35 * math.pi * 0.5) * 0.22
            
        row = []
        y = t * length
        for j in range(seg_w + 1):
            u = (j / seg_w) * 2.0 - 1.0
            x = u * w * 0.5
            v_depth = -abs(u) * 0.07 + (0.02 if abs(u) < 0.08 else 0.0)
            z = z_off + v_depth - (u ** 2) * 0.05
            
            local_p = rot @ Vector((x, y, z))
            v = bm.verts.new(leaf_origin + local_p)
            row.append(v)
        verts_grid.append(row)
        
    for i in range(seg_l):
        for j in range(seg_w):
            v1 = verts_grid[i][j]
            v2 = verts_grid[i+1][j]
            v3 = verts_grid[i+1][j+1]
            v4 = verts_grid[i][j+1]
            bm.faces.new((v1, v2, v3, v4))

def build_alocasia_clump(collection, location=Vector((-4.8, -10.5, 0.35)), scale=1.0, count=6):
    """Build hero clump of Alocasia broadleaves with waxy shader and glassy dew droplets."""
    bm = bmesh.new()
    random.seed(42)
    
    for idx in range(count):
        yaw = (idx / count) * 2.0 * math.pi + random.uniform(-0.25, 0.25)
        pitch = random.uniform(0.55, 0.85)
        leaf_len = scale * random.uniform(1.4, 1.9)
        leaf_wid = scale * random.uniform(0.70, 0.90)
        offset = Vector((random.uniform(-0.18, 0.18), random.uniform(-0.18, 0.18), 0.0))
        build_alocasia_leaf_mesh(bm, offset, length=leaf_len, width=leaf_wid, angle_pitch=pitch, angle_yaw=yaw)
        
    mesh = bpy.data.meshes.new("Mesh_Alocasia_Clump")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    
    obj = bpy.data.objects.new("Hero_Alocasia_Clump", mesh)
    obj.location = location
    mat = materials_lib.create_broadleaf_shader()
    obj.data.materials.append(mat)
    collection.objects.link(obj)
    
    # Dew droplets
    bm_dew = bmesh.new()
    for _ in range(50):
        dx = random.uniform(-0.7, 0.7) * scale
        dy = random.uniform(-0.7, 0.7) * scale
        dz = random.uniform(0.6, 1.6) * scale
        r = random.uniform(0.008, 0.022) * scale
        bmesh.ops.create_icosphere(bm_dew, subdivisions=1, radius=r, matrix=Matrix.Translation(Vector((dx, dy, dz))))
    mesh_dew = bpy.data.meshes.new("Mesh_Dew_Beads")
    bm_dew.to_mesh(mesh_dew)
    bm_dew.free()
    dew_obj = bpy.data.objects.new("Hero_Alocasia_Dew", mesh_dew)
    dew_obj.location = location
    dew_mat = materials_lib.create_dew_shader()
    dew_obj.data.materials.append(dew_mat)
    collection.objects.link(dew_obj)
    return obj

def build_ganoderma_conk(bm, center_pos, normal_dir, radius=0.15):
    """Create a semicircular tiered bracket fungus shelf with concentric growth ridges."""
    seg_r = 7
    seg_a = 9
    
    tangent = Vector((0, 0, 1)).cross(normal_dir).normalized()
    if tangent.length < 0.1:
        tangent = Vector((1, 0, 0)).cross(normal_dir).normalized()
    bitangent = normal_dir.cross(tangent).normalized()
    
    verts_grid = []
    for i in range(seg_r + 1):
        r_frac = i / seg_r
        r = radius * r_frac
        row = []
        for j in range(seg_a + 1):
            angle = ((j / seg_a) - 0.5) * math.pi * 0.95
            dx = math.cos(angle) * r
            dy = math.sin(angle) * r
            dz = - (r_frac ** 1.8) * 0.035 + 0.006 * math.sin(r_frac * math.pi * 4.0)
            
            pos = center_pos + normal_dir * dx + tangent * dy + bitangent * dz
            v = bm.verts.new(pos)
            row.append(v)
        verts_grid.append(row)
        
    for i in range(seg_r):
        for j in range(seg_a):
            v1 = verts_grid[i][j]
            v2 = verts_grid[i+1][j]
            v3 = verts_grid[i+1][j+1]
            v4 = verts_grid[i][j+1]
            bm.faces.new((v1, v2, v3, v4))

def build_hero_nurse_log(collection, p_start=Vector((-5.8, -12.5, 0.45)), p_end=Vector((-2.0, -8.0, 0.05)), radius=0.375):
    """Build hero decomposed nurse log with 8 Ganoderma conks, maidenhair fern fronds and moss."""
    bm = bmesh.new()
    n_seg = 18
    log_pts = []
    log_radii = []
    
    for i in range(n_seg + 1):
        t = i / n_seg
        p = p_start.lerp(p_end, t)
        sag = -math.sin(t * math.pi) * 0.09
        p.z += sag
        log_pts.append(p)
        r = radius * (1.0 - 0.18 * t) + 0.025 * math.sin(t * 14.0)
        log_radii.append(r)
        
    rings = create_cylinder_path(bm, log_pts, log_radii, segments=12)
    
    random.seed(101)
    for idx in range(8):
        t_conk = 0.15 + (idx / 8.0) * 0.70 + random.uniform(-0.03, 0.03)
        ring_idx = int(t_conk * n_seg)
        p_center = log_pts[ring_idx]
        r_log = log_radii[ring_idx]
        
        side_angle = random.choice([-0.85, -0.5, 0.5, 0.85])
        normal_conk = Vector((math.cos(side_angle), math.sin(side_angle), 0.22)).normalized()
        conk_pos = p_center + normal_conk * (r_log * 0.95)
        conk_rad = random.uniform(0.09, 0.19)
        build_ganoderma_conk(bm, conk_pos, normal_conk, radius=conk_rad)
        
    mesh = bpy.data.meshes.new("Mesh_Hero_Nurse_Log")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    
    obj = bpy.data.objects.new("Hero_Nurse_Log", mesh)
    mat_bark = materials_lib.create_bark_shader()
    obj.data.materials.append(mat_bark)
    collection.objects.link(obj)
    
    bm_ferns = bmesh.new()
    for f in range(16):
        t_f = 0.1 + (f / 16.0) * 0.8
        pf = p_start.lerp(p_end, t_f)
        pf.z += radius * 0.9
        for frond in range(3):
            ang = random.uniform(0, 2.0 * math.pi)
            frond_len = random.uniform(0.08, 0.16)
            p1 = pf
            p2 = pf + Vector((math.cos(ang)*frond_len, math.sin(ang)*frond_len, frond_len * 0.85))
            p3 = p2 + Vector((math.cos(ang)*frond_len*0.5, math.sin(ang)*frond_len*0.5, -0.03))
            v_a = bm_ferns.verts.new(p1)
            v_b = bm_ferns.verts.new(p2)
            v_c = bm_ferns.verts.new(p3)
            bm_ferns.edges.new((v_a, v_b))
            bm_ferns.edges.new((v_b, v_c))
            
    mesh_ferns = bpy.data.meshes.new("Mesh_Nurse_Log_Ferns")
    bm_ferns.to_mesh(mesh_ferns)
    bm_ferns.free()
    fern_obj = bpy.data.objects.new("Hero_Nurse_Log_Ferns", mesh_ferns)
    fern_mat = materials_lib.create_fern_shader()
    fern_obj.data.materials.append(fern_mat)
    collection.objects.link(fern_obj)
    return obj

def build_ceiba_tree(collection, location=Vector((-18.0, -4.0, 5.6)), height=36.0):
    """Build Ceiba pentandra (Kapok) with 4 massive 3.5m high buttress root fins and multi-layered foliage clouds."""
    bm_trunk = bmesh.new()
    
    trunk_pts = [
        Vector((0, 0, 0)),
        Vector((0, 0, 4.5)),
        Vector((0.3, -0.4, 14.0)),
        Vector((-0.5, 0.3, 24.0)),
        Vector((0, 0, height))
    ]
    trunk_radii = [2.4, 1.4, 1.1, 0.8, 0.45]
    create_cylinder_path(bm_trunk, trunk_pts, trunk_radii, segments=12)
    
    angles = [0.25, 1.8, 3.4, 4.95]
    for ang in angles:
        flare_dir = Vector((math.cos(ang), math.sin(ang), 0))
        pts_fin = [
            flare_dir * 4.6 + Vector((0, 0, -1.2)),
            flare_dir * 3.8 + Vector((0, 0, 0.6)),
            flare_dir * 2.2 + Vector((0, 0, 2.4)),
            flare_dir * 0.9 + Vector((0, 0, 4.0)),
            Vector((0, 0, 4.5))
        ]
        create_cylinder_path(bm_trunk, pts_fin, [0.18, 0.16, 0.14, 0.12, 0.10], segments=4)
        
    random.seed(202)
    canopy_boughs = 9
    branch_tips = []
    for b in range(canopy_boughs):
        b_ang = (b / canopy_boughs) * 2.0 * math.pi + random.uniform(-0.2, 0.2)
        b_len = random.uniform(9.0, 15.0)
        b_dir = Vector((math.cos(b_ang), math.sin(b_ang), 0.28)).normalized()
        start_z = random.uniform(24.0, 32.0)
        p0 = Vector((0, 0, start_z))
        p1 = p0 + b_dir * (b_len * 0.5) + Vector((0, 0, 1.8))
        p2 = p0 + b_dir * b_len + Vector((0, 0, 0.6))
        create_cylinder_path(bm_trunk, [p0, p1, p2], [0.38, 0.24, 0.12], segments=5)
        branch_tips.append(p2)
        
    mesh_trunk = bpy.data.meshes.new("Mesh_Ceiba_Trunk")
    bm_trunk.to_mesh(mesh_trunk)
    bm_trunk.free()
    mesh_trunk.polygons.foreach_set("use_smooth", [True] * len(mesh_trunk.polygons))
    
    obj_trunk = bpy.data.objects.new("Rainforest_Ceiba_Pentandra", mesh_trunk)
    obj_trunk.location = location
    mat_bark = materials_lib.create_bark_shader()
    obj_trunk.data.materials.append(mat_bark)
    collection.objects.link(obj_trunk)
    
    bm_leaves = bmesh.new()
    for tip in branch_tips:
        create_leaf_cloud(bm_leaves, tip, size=(4.2, 4.2, 2.0), leaf_count=120, leaf_scale=0.6)
    create_leaf_cloud(bm_leaves, Vector((0, 0, height)), size=(6.5, 6.5, 3.0), leaf_count=220, leaf_scale=0.65)
    
    mesh_leaves = bpy.data.meshes.new("Mesh_Ceiba_Foliage")
    bm_leaves.to_mesh(mesh_leaves)
    bm_leaves.free()
    mesh_leaves.polygons.foreach_set("use_smooth", [True] * len(mesh_leaves.polygons))
    
    obj_leaves = bpy.data.objects.new("Rainforest_Ceiba_Foliage", mesh_leaves)
    obj_leaves.location = location
    mat_leaf = materials_lib.create_broadleaf_shader()
    obj_leaves.data.materials.append(mat_leaf)
    collection.objects.link(obj_leaves)
    return obj_trunk

def build_ficus_tree(collection, location=Vector((-11.0, -2.0, 5.0)), height=28.0):
    """Build Ficus insipida (Wild River Fig) with 14m overhanging boughs, 20+ aerial roots, and realistic leaf clouds."""
    bm_trunk = bmesh.new()
    
    trunk_pts = [
        Vector((0, 0, 0)),
        Vector((0.6, 0.2, 5.0)),
        Vector((2.0, 0.6, 13.0)),
        Vector((3.5, 0.8, 19.0)),
        Vector((4.8, 1.0, height))
    ]
    create_cylinder_path(bm_trunk, trunk_pts, [1.9, 1.5, 1.2, 0.9, 0.5], segments=10)
    
    bough1_pts = [
        Vector((3.5, 0.8, 19.0)),
        Vector((7.0, 1.2, 17.5)),
        Vector((11.0, 1.5, 14.8)),
        Vector((14.8, 1.8, 12.2))
    ]
    create_cylinder_path(bm_trunk, bough1_pts, [0.85, 0.62, 0.44, 0.26], segments=7)
    
    bough2_pts = [
        Vector((2.0, 0.6, 13.0)),
        Vector((5.5, -1.8, 11.2)),
        Vector((9.8, -2.8, 9.0)),
        Vector((13.2, -3.5, 7.2))
    ]
    create_cylinder_path(bm_trunk, bough2_pts, [0.70, 0.50, 0.35, 0.20], segments=6)
    
    random.seed(303)
    for r in range(20):
        t_att = random.uniform(0.18, 0.95)
        if random.random() < 0.55:
            p_top = bough1_pts[0].lerp(bough1_pts[-1], t_att)
        else:
            p_top = bough2_pts[0].lerp(bough2_pts[-1], t_att)
            
        p_top.x += random.uniform(-0.35, 0.35)
        p_top.y += random.uniform(-0.35, 0.35)
        
        root_pts = []
        root_radii = []
        n_rp = 7
        for step in range(n_rp):
            st = step / (n_rp - 1)
            rz = p_top.z * (1.0 - st) + (-5.4) * st
            rx = p_top.x + math.sin(st * math.pi * 2.0 + r) * 0.14
            ry = p_top.y + math.cos(st * math.pi * 2.0 + r) * 0.14
            root_pts.append(Vector((rx, ry, rz)))
            root_radii.append(random.uniform(0.025, 0.055))
            
        create_cylinder_path(bm_trunk, root_pts, root_radii, segments=5)
        
    mesh_trunk = bpy.data.meshes.new("Mesh_Ficus_Trunk")
    bm_trunk.to_mesh(mesh_trunk)
    bm_trunk.free()
    mesh_trunk.polygons.foreach_set("use_smooth", [True] * len(mesh_trunk.polygons))
    
    obj_trunk = bpy.data.objects.new("Rainforest_Ficus_Insipida", mesh_trunk)
    obj_trunk.location = location
    mat_bark = materials_lib.create_bark_shader()
    obj_trunk.data.materials.append(mat_bark)
    collection.objects.link(obj_trunk)
    
    bm_leaves = bmesh.new()
    leaf_clusters = [
        (Vector((7.0, 1.2, 18.0)), (4.5, 4.5, 2.0), 140),
        (Vector((11.0, 1.5, 15.5)), (4.0, 4.0, 1.8), 120),
        (Vector((14.5, 1.8, 13.0)), (3.5, 3.5, 1.6), 90),
        (Vector((5.5, -1.8, 12.0)), (3.8, 3.8, 1.8), 110),
        (Vector((9.8, -2.8, 9.8)), (3.4, 3.4, 1.6), 80),
        (Vector((2.5, 0.5, 21.0)), (5.0, 5.0, 2.5), 180)
    ]
    for pos, sz, cnt in leaf_clusters:
        create_leaf_cloud(bm_leaves, pos, size=sz, leaf_count=cnt, leaf_scale=0.55)
        
    mesh_leaves = bpy.data.meshes.new("Mesh_Ficus_Foliage")
    bm_leaves.to_mesh(mesh_leaves)
    bm_leaves.free()
    mesh_leaves.polygons.foreach_set("use_smooth", [True] * len(mesh_leaves.polygons))
    
    obj_leaves = bpy.data.objects.new("Rainforest_Ficus_Foliage", mesh_leaves)
    obj_leaves.location = location
    mat_leaf = materials_lib.create_broadleaf_shader()
    obj_leaves.data.materials.append(mat_leaf)
    collection.objects.link(obj_leaves)
    return obj_trunk

def build_tree_fern(collection, location=Vector((-14.0, -8.0, 5.2)), height=7.5):
    """Build Cyathea dealbata (Tree Fern) with fibrous trunk and 3m umbrella crown of bi-pinnate fronds."""
    bm = bmesh.new()
    
    pts = [
        Vector((0, 0, 0)),
        Vector((0.12, -0.1, height * 0.35)),
        Vector((-0.1, 0.14, height * 0.7)),
        Vector((0, 0, height))
    ]
    radii = [0.22, 0.18, 0.16, 0.14]
    create_cylinder_path(bm, pts, radii, segments=7)
    
    frond_count = 14
    for f in range(frond_count):
        ang = (f / frond_count) * 2.0 * math.pi
        frond_len = 3.4
        f_pts = []
        f_radii = []
        n_fp = 7
        for step in range(n_fp):
            st = step / (n_fp - 1)
            fx = math.cos(ang) * (st * frond_len)
            fy = math.sin(ang) * (st * frond_len)
            fz = height + math.sin(st * math.pi * 0.6) * 0.65 - (st ** 2.2) * 1.2
            f_pts.append(Vector((fx, fy, fz)))
            f_radii.append(0.035 * (1.0 - 0.7 * st))
        create_cylinder_path(bm, f_pts, f_radii, segments=4)
        
        for step in range(1, n_fp - 1):
            p = f_pts[step]
            p_next = f_pts[step+1]
            tang = (p_next - p).normalized()
            side = tang.cross(Vector((0, 0, 1))).normalized() * (0.38 * (1.0 - step / n_fp))
            v1 = bm.verts.new(p - side)
            v2 = bm.verts.new(p + side)
            v3 = bm.verts.new(p_next + side * 0.8)
            v4 = bm.verts.new(p_next - side * 0.8)
            bm.faces.new((v1, v2, v3, v4))
            
    mesh = bpy.data.meshes.new("Mesh_Tree_Fern")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    
    obj = bpy.data.objects.new("Rainforest_Tree_Fern", mesh)
    obj.location = location
    mat_fern = materials_lib.create_fern_shader()
    obj.data.materials.append(mat_fern)
    collection.objects.link(obj)
    return obj

def build_tallgrass_tussock(collection, location=Vector((15.0, -10.0, 1.8)), scale=1.0, variety='elephant'):
    """Build dense Pennisetum Elephant Grass or Themeda Red Oat Grass tussock with glowing backlit feathery plumes."""
    bm = bmesh.new()
    random.seed(int(abs(location.x * 120 + location.y * 35)))
    
    n_culms = 22 if variety == 'elephant' else 14
    height_base = 2.5 * scale if variety == 'elephant' else 1.35 * scale
    
    for c in range(n_culms):
        ang = (c / n_culms) * 2.0 * math.pi + random.uniform(-0.25, 0.25)
        spread = random.uniform(0.18, 0.48)
        h = height_base * random.uniform(0.85, 1.15)
        
        pts = []
        radii = []
        n_p = 7
        for i in range(n_p):
            t = i / (n_p - 1)
            cx = math.cos(ang) * (t * spread * h)
            cy = math.sin(ang) * (t * spread * h)
            cz = (t * h) - (t ** 2.5) * (0.35 * h)
            pts.append(Vector((cx, cy, cz)))
            radii.append(0.018 * (1.0 - 0.6 * t))
            
        create_cylinder_path(bm, pts, radii, segments=4)
        
        blade_len = 0.85 * scale
        for b in range(2):
            b_ang = ang + random.uniform(-0.55, 0.55)
            p_base = pts[int(n_p * 0.4)]
            p_tip = p_base + Vector((math.cos(b_ang) * blade_len, math.sin(b_ang) * blade_len, -blade_len * 0.32))
            p_mid = (p_base + p_tip) * 0.5 + Vector((0, 0, 0.16 * blade_len))
            
            w = 0.038 * scale
            side = Vector((-math.sin(b_ang), math.cos(b_ang), 0)) * (w * 0.5)
            v1 = bm.verts.new(p_base - side)
            v2 = bm.verts.new(p_base + side)
            v3 = bm.verts.new(p_mid + side * 0.8)
            v4 = bm.verts.new(p_mid - side * 0.8)
            v5 = bm.verts.new(p_tip)
            bm.faces.new((v1, v2, v3, v4))
            bm.faces.new((v4, v3, v5))
            
        if variety == 'elephant':
            plume_p0 = pts[-2]
            plume_p1 = pts[-1] + (pts[-1] - pts[-2]).normalized() * (0.30 * scale)
            create_cylinder_path(bm, [plume_p0, plume_p1], [0.048 * scale, 0.016 * scale], segments=6)
            
    mesh = bpy.data.meshes.new(f"Mesh_Tallgrass_{variety}")
    bm.to_mesh(mesh)
    bm.free()
    mesh.polygons.foreach_set("use_smooth", [True] * len(mesh.polygons))
    mesh.update()
    
    obj = bpy.data.objects.new(f"Savanna_Tallgrass_{variety}", mesh)
    obj.location = location
    mat_grass = materials_lib.create_tallgrass_shader()
    obj.data.materials.append(mat_grass)
    collection.objects.link(obj)
    return obj

def build_reed_clump(collection, location=Vector((6.0, -10.0, 0.1)), scale=1.0):
    """Build Cyperus papyrus (Umbrella Sedge) and Typha cattails for riparian waterline."""
    bm = bmesh.new()
    random.seed(int(abs(location.x * 50 + location.y * 30)))
    
    n_stems = 12
    for s in range(n_stems):
        ang = (s / n_stems) * 2.0 * math.pi + random.uniform(-0.3, 0.3)
        h = random.uniform(1.3, 1.8) * scale
        p0 = Vector((random.uniform(-0.18, 0.18), random.uniform(-0.18, 0.18), 0.0))
        p1 = p0 + Vector((math.cos(ang)*0.18, math.sin(ang)*0.18, h))
        create_cylinder_path(bm, [p0, p1], [0.020, 0.012], segments=4)
        
        # Papyrus umbel head
        for ray in range(9):
            r_ang = (ray / 9.0) * 2.0 * math.pi + random.uniform(-0.2, 0.2)
            r_len = random.uniform(0.24, 0.40) * scale
            r_tip = p1 + Vector((math.cos(r_ang)*r_len, math.sin(r_ang)*r_len, random.uniform(-0.08, 0.14)))
            v_a = bm.verts.new(p1)
            v_b = bm.verts.new(r_tip)
            bm.edges.new((v_a, v_b))
            
    mesh = bpy.data.meshes.new("Mesh_Riparian_Reeds")
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new("Riparian_Reeds", mesh)
    obj.location = location
    mat_grass = materials_lib.create_tallgrass_shader()
    obj.data.materials.append(mat_grass)
    collection.objects.link(obj)
    return obj

def build_acacia_tree(collection, location=Vector((45.0, 38.0, 2.2)), height=10.5):
    """Build iconic flat-topped Acacia tortilis (Umbrella Thorn) with realistic spreading scaffold and bipinnate foliage cards."""
    bm_wood = bmesh.new()
    
    trunk_pts = [
        Vector((0, 0, 0)),
        Vector((0.25, 0.15, height * 0.35)),
        Vector((0.45, -0.25, height * 0.60))
    ]
    create_cylinder_path(bm_wood, trunk_pts, [0.48, 0.35, 0.28], segments=7)
    
    fork_pt = trunk_pts[-1]
    n_scaffolds = 8
    canopy_pts = []
    for b in range(n_scaffolds):
        ang = (b / n_scaffolds) * 2.0 * math.pi + random.uniform(-0.2, 0.2)
        b_len = random.uniform(5.5, 7.5)
        bx = math.cos(ang) * b_len
        by = math.sin(ang) * b_len
        bz = height * 0.95 + random.uniform(-0.3, 0.4)
        p_mid = fork_pt + Vector((bx * 0.5, by * 0.5, (bz - fork_pt.z) * 0.7))
        p_end = fork_pt + Vector((bx, by, bz - fork_pt.z))
        create_cylinder_path(bm_wood, [fork_pt, p_mid, p_end], [0.20, 0.12, 0.06], segments=4)
        canopy_pts.append(p_end)
        
    mesh_wood = bpy.data.meshes.new("Mesh_Acacia_Wood")
    bm_wood.to_mesh(mesh_wood)
    bm_wood.free()
    mesh_wood.polygons.foreach_set("use_smooth", [True] * len(mesh_wood.polygons))
    
    obj_wood = bpy.data.objects.new("Savanna_Acacia_Wood", mesh_wood)
    obj_wood.location = location
    mat_bark = materials_lib.create_bark_shader()
    obj_wood.data.materials.append(mat_bark)
    collection.objects.link(obj_wood)
    
    bm_fol = bmesh.new()
    for cp in canopy_pts:
        create_leaf_cloud(bm_fol, cp, size=(3.5, 3.5, 0.55), leaf_count=75, leaf_scale=0.38)
    create_leaf_cloud(bm_fol, Vector((0, 0, height)), size=(6.0, 6.0, 0.65), leaf_count=160, leaf_scale=0.40)
    
    mesh_fol = bpy.data.meshes.new("Mesh_Acacia_Foliage")
    bm_fol.to_mesh(mesh_fol)
    bm_fol.free()
    mesh_fol.polygons.foreach_set("use_smooth", [True] * len(mesh_fol.polygons))
    
    obj_fol = bpy.data.objects.new("Savanna_Acacia_Foliage", mesh_fol)
    obj_fol.location = location
    mat_fol = materials_lib.create_broadleaf_shader()
    obj_fol.data.materials.append(mat_fol)
    collection.objects.link(obj_fol)
    return obj_wood
