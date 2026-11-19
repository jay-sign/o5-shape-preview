"""
Classroom Geometry Module for Blender 5.0
Procedural construction of Japanese High School Classroom (Golden Hour).
Exact Japanese MEXT dimensions, JIS furniture, hero props, exterior courtyard, and cinematic lighting.
"""

import math
import numpy as np
import bpy
import bmesh
import shape_tools as st
from mathutils import Vector, Matrix, Euler
import classroom_materials

def create_mesh_object(name, collection, bm=None):
    mesh = bpy.data.meshes.new(name)
    if bm:
        bm.to_mesh(mesh)
        bm.free()
    obj = bpy.data.objects.new(name, mesh)
    collection.objects.link(obj)
    return obj

def add_box(bm, center, size, mat_index=0):
    cx, cy, cz = center
    sx, sy, sz = size[0] / 2.0, size[1] / 2.0, size[2] / 2.0
    verts = [
        bm.verts.new((cx - sx, cy - sy, cz - sz)),
        bm.verts.new((cx + sx, cy - sy, cz - sz)),
        bm.verts.new((cx + sx, cy + sy, cz - sz)),
        bm.verts.new((cx - sx, cy + sy, cz - sz)),
        bm.verts.new((cx - sx, cy - sy, cz + sz)),
        bm.verts.new((cx + sx, cy - sy, cz + sz)),
        bm.verts.new((cx + sx, cy + sy, cz + sz)),
        bm.verts.new((cx - sx, cy + sy, cz + sz)),
    ]
    faces = [
        bm.faces.new((verts[0], verts[1], verts[2], verts[3])), # bottom
        bm.faces.new((verts[4], verts[7], verts[6], verts[5])), # top
        bm.faces.new((verts[0], verts[4], verts[5], verts[1])), # front (-Y)
        bm.faces.new((verts[2], verts[6], verts[7], verts[3])), # back (+Y)
        bm.faces.new((verts[0], verts[3], verts[7], verts[4])), # left (-X)
        bm.faces.new((verts[1], verts[5], verts[6], verts[2])), # right (+X)
    ]
    for f in faces:
        f.material_index = mat_index
    return faces

def add_cylinder(bm, center, radius, height, segments=16, axis='Z', mat_index=0):
    cx, cy, cz = center
    half_h = height / 2.0
    bot_verts = []
    top_verts = []
    for i in range(segments):
        theta = 2.0 * math.pi * i / segments
        cos_t = math.cos(theta) * radius
        sin_t = math.sin(theta) * radius
        if axis == 'Z':
            b = bm.verts.new((cx + cos_t, cy + sin_t, cz - half_h))
            t = bm.verts.new((cx + cos_t, cy + sin_t, cz + half_h))
        elif axis == 'Y':
            b = bm.verts.new((cx + cos_t, cy - half_h, cz + sin_t))
            t = bm.verts.new((cx + cos_t, cy + half_h, cz + sin_t))
        else: # X
            b = bm.verts.new((cx - half_h, cy + cos_t, cz + sin_t))
            t = bm.verts.new((cx + half_h, cy + cos_t, cz + sin_t))
        bot_verts.append(b)
        top_verts.append(t)
    
    for i in range(segments):
        next_i = (i + 1) % segments
        f = bm.faces.new((bot_verts[i], top_verts[i], top_verts[next_i], bot_verts[next_i]))
        f.material_index = mat_index
    fb = bm.faces.new(reversed(bot_verts))
    fb.material_index = mat_index
    ft = bm.faces.new(top_verts)
    ft.material_index = mat_index

def add_poster_plane(bm, center, size, uv_rect, normal_axis='-Y', mat_index=0):
    """Adds a quad facing normal_axis with precise UV rectangle (u_min, v_min, u_max, v_max)."""
    cx, cy, cz = center
    sx, sz = size[0] / 2.0, size[1] / 2.0
    u_min, v_min, u_max, v_max = uv_rect
    
    if normal_axis == '-Y':
        v1 = bm.verts.new((cx - sx, cy, cz - sz))
        v2 = bm.verts.new((cx + sx, cy, cz - sz))
        v3 = bm.verts.new((cx + sx, cy, cz + sz))
        v4 = bm.verts.new((cx - sx, cy, cz + sz))
    elif normal_axis == '+X':
        v1 = bm.verts.new((cx, cy - sx, cz - sz))
        v2 = bm.verts.new((cx, cy + sx, cz - sz))
        v3 = bm.verts.new((cx, cy + sx, cz + sz))
        v4 = bm.verts.new((cx, cy - sx, cz + sz))
    else: # -X
        v1 = bm.verts.new((cx, cy + sx, cz - sz))
        v2 = bm.verts.new((cx, cy - sx, cz - sz))
        v3 = bm.verts.new((cx, cy - sx, cz + sz))
        v4 = bm.verts.new((cx, cy + sx, cz + sz))
        
    f = bm.faces.new((v1, v2, v3, v4))
    f.material_index = mat_index
    return f, [(u_min, v_min), (u_max, v_min), (u_max, v_max), (u_min, v_max)]


# ==============================================================================
# 1. CLASSROOM ARCHITECTURAL SHELL (Floor, Ceiling, Window Wall, Walls)
# ==============================================================================
def build_classroom_shell(col, mats):
    # Floor (Honey Beech Parquet) at Z = 0.00m
    bm_floor = bmesh.new()
    add_box(bm_floor, (0, 0, -0.02), (7.80, 9.20, 0.04), mat_index=0)
    floor_obj = create_mesh_object("Room_Floor", col, bm_floor)
    floor_obj.data.materials.append(mats["M_Parquet_Floor"])

    # Ceiling (Acoustic Tiles) at Z = 3.10m
    bm_ceil = bmesh.new()
    add_box(bm_ceil, (0, 0, 3.12), (7.80, 9.20, 0.04), mat_index=0)
    for by in [-2.5, 0.0, 2.5]:
        add_box(bm_ceil, (0, by, 3.08), (7.20, 0.12, 0.04), mat_index=0)
    ceil_obj = create_mesh_object("Room_Ceiling", col, bm_ceil)
    ceil_obj.data.materials.append(mats["M_Ceiling_Tile"])

    # Front Wall (North Face, Y = +4.25m)
    bm_front_wall = bmesh.new()
    add_box(bm_front_wall, (0, 4.24, 0.50), (7.20, 0.04, 1.00), mat_index=0)
    add_box(bm_front_wall, (0, 4.22, 1.00), (7.20, 0.06, 0.04), mat_index=0)
    add_box(bm_front_wall, (0, 4.22, 0.04), (7.20, 0.06, 0.08), mat_index=0)
    front_wainscot_obj = create_mesh_object("Front_Wall_Wainscot", col, bm_front_wall)
    front_wainscot_obj.data.materials.append(mats["M_Wainscot_Wood"])

    bm_front_plaster = bmesh.new()
    add_box(bm_front_plaster, (0, 4.25, 2.05), (7.20, 0.04, 2.10), mat_index=0)
    front_plaster_obj = create_mesh_object("Front_Wall_Plaster", col, bm_front_plaster)
    front_plaster_obj.data.materials.append(mats["M_Wall_Plaster"])

    # Window Wall (West Face, X = -3.60m)
    bm_win_wall = bmesh.new()
    add_box(bm_win_wall, (-3.58, 0, 0.425), (0.06, 8.50, 0.85), mat_index=0)
    add_box(bm_win_wall, (-3.50, 0, 0.86), (0.24, 8.50, 0.03), mat_index=0)
    add_box(bm_win_wall, (-3.58, 0, 2.975), (0.06, 8.50, 0.25), mat_index=0)
    
    pillar_ys = [-3.80, -1.90, 0.00, 1.90, 3.80]
    for py in pillar_ys:
        add_box(bm_win_wall, (-3.55, py, 1.55), (0.14, 0.16, 3.10), mat_index=0)
        
    win_wall_obj = create_mesh_object("Window_Wall_Structure", col, bm_win_wall)
    win_wall_obj.data.materials.append(mats["M_Wall_Plaster"])

    # 4 Window Bays (Champagne Aluminum Frames & Crystal Clear Glass)
    bm_win_frame = bmesh.new()
    bm_win_glass = bmesh.new()
    
    bay_centers = [-2.85, -0.95, 0.95, 2.85]
    for bi, by in enumerate(bay_centers):
        add_box(bm_win_frame, (-3.55, by - 0.85, 1.875), (0.06, 0.03, 1.95), mat_index=0)
        add_box(bm_win_frame, (-3.55, by + 0.85, 1.875), (0.06, 0.03, 1.95), mat_index=0)
        add_box(bm_win_frame, (-3.55, by, 0.88), (0.06, 1.72, 0.03), mat_index=0)
        add_box(bm_win_frame, (-3.55, by, 2.83), (0.06, 1.72, 0.03), mat_index=0)
        add_box(bm_win_frame, (-3.55, by, 2.20), (0.06, 1.72, 0.03), mat_index=0)
        add_box(bm_win_frame, (-3.55, by, 1.54), (0.06, 0.03, 1.30), mat_index=0)
        
        # Upper transom glass
        add_box(bm_win_glass, (-3.55, by, 2.515), (0.004, 1.66, 0.59), mat_index=0)
        # Lower panes
        add_box(bm_win_glass, (-3.55, by - 0.42, 1.54), (0.004, 0.80, 1.28), mat_index=0)
        add_box(bm_win_glass, (-3.55, by + 0.42, 1.54), (0.004, 0.80, 1.28), mat_index=0)
        
    win_frame_obj = create_mesh_object("Window_Frames", col, bm_win_frame)
    win_frame_obj.data.materials.append(mats["M_Window_Frame"])
    
    win_glass_obj = create_mesh_object("Window_Glass", col, bm_win_glass)
    win_glass_obj.data.materials.append(mats["M_Window_Glass"])

    # Linen Curtains (Tied neatly to the 5 vertical columns)
    bm_tracks = bmesh.new()
    add_box(bm_tracks, (-3.42, 0, 2.92), (0.03, 7.80, 0.02), mat_index=0)
    track_obj = create_mesh_object("Curtain_Tracks", col, bm_tracks)
    track_obj.data.materials.append(mats["M_Window_Frame"])

    bm_curtains = bmesh.new()
    for py in pillar_ys:
        add_box(bm_curtains, (-3.40, py, 1.90), (0.06, 0.18, 1.95), mat_index=0)
        add_box(bm_curtains, (-3.38, py, 1.55), (0.08, 0.20, 0.05), mat_index=0)
        add_box(bm_curtains, (-3.39, py, 0.95), (0.08, 0.22, 0.15), mat_index=0)
        
    curtains_obj = create_mesh_object("Window_Curtains", col, bm_curtains)
    curtains_obj.data.materials.append(mats["M_Curtain_Linen"])

    # Fluorescent Light Fixtures on Ceiling
    bm_lights_casing = bmesh.new()
    bm_lights_tubes = bmesh.new()
    fixture_pos = [
        (-1.60, -2.50), (-1.60, 0.00), (-1.60, 2.50),
        ( 1.60, -2.50), ( 1.60, 0.00), ( 1.60, 2.50),
    ]
    for fx, fy in fixture_pos:
        add_box(bm_lights_casing, (fx, fy, 3.04), (0.30, 1.30, 0.05), mat_index=0)
        add_cylinder(bm_lights_tubes, (fx - 0.07, fy, 3.00), 0.016, 1.20, segments=12, axis='Y', mat_index=0)
        add_cylinder(bm_lights_tubes, (fx + 0.07, fy, 3.00), 0.016, 1.20, segments=12, axis='Y', mat_index=0)
        
    lights_case_obj = create_mesh_object("Fluorescent_Casings", col, bm_lights_casing)
    lights_case_obj.data.materials.append(mats["M_Steel_Grey"])
    
    lights_tube_obj = create_mesh_object("Fluorescent_Tubes", col, bm_lights_tubes)
    lights_tube_obj.data.materials.append(mats["M_Fluorescent_Light"])


# ==============================================================================
# 2. FRONT STAGE, CHALKBOARD & ARTWORK (North Wall at Y = +4.25m)
# ==============================================================================
def build_front_stage_and_chalkboard(col, mats):
    # Main Chalkboard Panel (4.50m x 1.20m, centered at X = 0.00, Y = +4.21m, Z = 1.55m)
    bm_board = bmesh.new()
    w_half = 2.25
    h_half = 0.60
    cz = 1.55
    cy = 4.21
    v1 = bm_board.verts.new((-w_half, cy, cz - h_half))
    v2 = bm_board.verts.new(( w_half, cy, cz - h_half))
    v3 = bm_board.verts.new(( w_half, cy, cz + h_half))
    v4 = bm_board.verts.new((-w_half, cy, cz + h_half))
    f = bm_board.faces.new((v1, v2, v3, v4))
    
    board_obj = create_mesh_object("Front_Chalkboard", col, bm_board)
    board_obj.data.materials.append(mats["M_Chalkboard"])
    
    uv_layer = board_obj.data.uv_layers.new(name="UVMap")
    for poly in board_obj.data.polygons:
        for loop_idx in poly.loop_indices:
            v_idx = board_obj.data.loops[loop_idx].vertex_index
            vx, vy, vz = board_obj.data.vertices[v_idx].co
            u = (vx + w_half) / (2.0 * w_half)
            v = (vz - (cz - h_half)) / (2.0 * h_half)
            uv_layer.data[loop_idx].uv = (u, v)

    # Chalkboard Frame & Tray
    bm_frame = bmesh.new()
    add_box(bm_frame, (-2.26, 4.20, 1.55), (0.04, 0.04, 1.24), mat_index=0)
    add_box(bm_frame, ( 2.26, 4.20, 1.55), (0.04, 0.04, 1.24), mat_index=0)
    add_box(bm_frame, (0.00, 4.20, 2.16), (4.56, 0.04, 0.04), mat_index=0)
    add_box(bm_frame, (0.00, 4.16, 0.94), (4.60, 0.10, 0.02), mat_index=0)
    add_box(bm_frame, (0.00, 4.11, 0.96), (4.60, 0.01, 0.03), mat_index=0)
    
    frame_obj = create_mesh_object("Chalkboard_Frame", col, bm_frame)
    frame_obj.data.materials.append(mats["M_Window_Frame"])

    # Chalk Erasers & Hagoromo Chalk Sticks
    bm_erasers = bmesh.new()
    bm_chalk_w = bmesh.new()
    bm_chalk_y = bmesh.new()
    bm_chalk_p = bmesh.new()
    bm_chalk_b = bmesh.new()
    
    add_box(bm_erasers, (-0.60, 4.16, 0.98), (0.16, 0.06, 0.04), mat_index=0)
    add_box(bm_erasers, ( 0.85, 4.16, 0.97), (0.16, 0.06, 0.03), mat_index=0)
    
    add_cylinder(bm_chalk_w, (-0.30, 4.16, 0.96), 0.006, 0.07, segments=8, axis='X', mat_index=0)
    add_cylinder(bm_chalk_w, (-0.18, 4.16, 0.96), 0.006, 0.04, segments=8, axis='X', mat_index=0)
    add_cylinder(bm_chalk_y, ( 0.15, 4.16, 0.96), 0.006, 0.06, segments=8, axis='X', mat_index=0)
    add_cylinder(bm_chalk_p, ( 0.35, 4.16, 0.96), 0.006, 0.05, segments=8, axis='X', mat_index=0)
    add_cylinder(bm_chalk_b, ( 0.50, 4.16, 0.96), 0.006, 0.07, segments=8, axis='X', mat_index=0)
    
    erasers_obj = create_mesh_object("Chalk_Erasers", col, bm_erasers)
    erasers_obj.data.materials.append(mats["M_Eraser_Felt"])
    
    cw_obj = create_mesh_object("Chalk_White", col, bm_chalk_w)
    cw_obj.data.materials.append(mats["M_Chalk_White"])
    cy_obj = create_mesh_object("Chalk_Yellow", col, bm_chalk_y)
    cy_obj.data.materials.append(mats["M_Chalk_Yellow"])
    cp_obj = create_mesh_object("Chalk_Pink", col, bm_chalk_p)
    cp_obj.data.materials.append(mats["M_Chalk_Pink"])
    cb_obj = create_mesh_object("Chalk_Blue", col, bm_chalk_b)
    cb_obj.data.materials.append(mats["M_Chalk_Blue"])

    # Teacher's Podium Platform & Lectern Desk
    bm_podium = bmesh.new()
    add_box(bm_podium, (0.00, 3.65, 0.06), (1.80, 0.90, 0.12), mat_index=0)
    add_box(bm_podium, (0.00, 3.70, 0.525), (0.90, 0.50, 0.69), mat_index=0)
    add_box(bm_podium, (0.00, 3.70, 0.88), (0.94, 0.54, 0.03), mat_index=0)
    
    podium_obj = create_mesh_object("Teacher_Podium", col, bm_podium)
    podium_obj.data.materials.append(mats["M_Wainscot_Wood"])

    # Ceramic Pot with Green Pothos Plant & Attendance Ledger
    bm_pot = bmesh.new()
    bm_plant = bmesh.new()
    add_cylinder(bm_pot, (-0.25, 3.70, 0.94), 0.06, 0.09, segments=16, axis='Z', mat_index=0)
    add_cylinder(bm_pot, (-0.25, 3.70, 0.897), 0.075, 0.015, segments=16, axis='Z', mat_index=0)
    
    for li in range(14):
        angle = li * (2.0 * math.pi / 14) + 0.3
        lx = -0.25 + 0.075 * math.cos(angle)
        ly = 3.70 + 0.075 * math.sin(angle)
        lz = 0.97 + 0.02 * math.sin(li)
        add_box(bm_plant, (lx, ly, lz), (0.05, 0.05, 0.006), mat_index=0)
        
    pot_obj = create_mesh_object("Teacher_Pot", col, bm_pot)
    pot_obj.data.materials.append(mats["M_Ceramic_White"])
    plant_obj = create_mesh_object("Teacher_Pothos", col, bm_plant)
    plant_obj.data.materials.append(mats["M_Plant_Leaf"])

    bm_ledger = bmesh.new()
    add_box(bm_ledger, (0.18, 3.70, 0.905), (0.28, 0.20, 0.02), mat_index=0)
    ledger_obj = create_mesh_object("Attendance_Ledger", col, bm_ledger)
    ledger_obj.data.materials.append(mats["M_Posca_Green"])

    # Steel Cleaning Locker (Front-Left Corner, X = -2.85m, Y = +3.95m)
    bm_locker = bmesh.new()
    add_box(bm_locker, (-2.85, 3.95, 0.925), (0.80, 0.45, 1.85), mat_index=0)
    add_box(bm_locker, (-2.83, 3.70, 0.925), (0.76, 0.03, 1.80), mat_index=0)
    add_box(bm_locker, (-2.48, 3.68, 0.925), (0.02, 0.04, 0.12), mat_index=0)
    locker_obj = create_mesh_object("Cleaning_Locker", col, bm_locker)
    locker_obj.data.materials.append(mats["M_Steel_Grey"])

    # Straw Broom
    bm_broom = bmesh.new()
    add_cylinder(bm_broom, (-2.65, 3.85, 0.90), 0.012, 1.20, segments=8, axis='Z', mat_index=0)
    add_box(bm_broom, (-2.65, 3.85, 0.25), (0.16, 0.06, 0.25), mat_index=0)
    broom_obj = create_mesh_object("Locker_Broom", col, bm_broom)
    broom_obj.data.materials.append(mats["M_Desk_Wood"])

    # Seiko Classroom Analog Clock (Centered above chalkboard at X = +0.80m, Y = +4.22m, Z = 2.50m)
    bm_clock = bmesh.new()
    add_cylinder(bm_clock, (0.80, 4.22, 2.50), 0.17, 0.04, segments=32, axis='Y', mat_index=0)
    clock_obj = create_mesh_object("Seiko_Classroom_Clock", col, bm_clock)
    clock_obj.data.materials.append(mats["M_Clock"])
    
    uv_layer = clock_obj.data.uv_layers.new(name="UVMap")
    for poly in clock_obj.data.polygons:
        for loop_idx in poly.loop_indices:
            v_idx = clock_obj.data.loops[loop_idx].vertex_index
            vx, vy, vz = clock_obj.data.vertices[v_idx].co
            u = (vx - (0.80 - 0.17)) / 0.34
            v = (vz - (2.50 - 0.17)) / 0.34
            uv_layer.data[loop_idx].uv = (u, v)

    # PA Speaker Box (Above chalkboard at X = +0.10m, Y = +4.20m, Z = 2.55m)
    bm_speaker = bmesh.new()
    add_box(bm_speaker, (0.10, 4.20, 2.55), (0.28, 0.14, 0.20), mat_index=0)
    speaker_obj = create_mesh_object("Wall_PA_Speaker", col, bm_speaker)
    speaker_obj.data.materials.append(mats["M_Wainscot_Wood"])

    # Front Wall Pinned Notices & Framed Signs with Exact UV Mapping
    bm_front_notices = bmesh.new()
    uv_face_data = []
    
    # 1. Sign: "文化祭まで 7日" (X = +1.60, Z = 2.50, Size: 0.55m x 0.38m)
    f1, uvs1 = add_poster_plane(bm_front_notices, (1.60, 4.23, 2.50), (0.55, 0.38), (0.244, 0.561, 0.513, 0.951))
    uv_face_data.append((f1, uvs1))
    
    # 2. Sign: "笑顔" Calligraphy (X = +2.25, Z = 2.50, Size: 0.35m x 0.38m)
    f2, uvs2 = add_poster_plane(bm_front_notices, (2.25, 4.23, 2.50), (0.35, 0.38), (0.024, 0.073, 0.220, 0.951))
    uv_face_data.append((f2, uvs2))
    
    # 3. Watercolor Autumn Landscape (X = -2.60, Z = 2.45, Size: 0.48m x 0.38m)
    f3, uvs3 = add_poster_plane(bm_front_notices, (-2.60, 4.23, 2.45), (0.48, 0.38), (0.537, 0.561, 0.781, 0.951))
    uv_face_data.append((f3, uvs3))
    
    # 4. Cleaning Duty Chart (X = -2.60, Z = 1.70, Size: 0.45m x 0.45m)
    f4, uvs4 = add_poster_plane(bm_front_notices, (-2.60, 4.23, 1.70), (0.45, 0.45), (0.537, 0.073, 0.781, 0.512))
    uv_face_data.append((f4, uvs4))
    
    # 5. Sunflower Still Life (X = 2.60, Z = 1.70, Size: 0.42m x 0.45m)
    f5, uvs5 = add_poster_plane(bm_front_notices, (2.60, 4.23, 1.70), (0.42, 0.45), (0.806, 0.561, 0.977, 0.951))
    uv_face_data.append((f5, uvs5))
    
    # 6. Lower Notice Left (X = -1.20, Z = 0.60, Size: 0.40m x 0.35m)
    f6, uvs6 = add_poster_plane(bm_front_notices, (-1.20, 4.23, 0.60), (0.40, 0.35), (0.244, 0.073, 0.513, 0.512))
    uv_face_data.append((f6, uvs6))
    
    # 7. Lower Notice Right (X = 1.20, Z = 0.60, Size: 0.40m x 0.35m)
    f7, uvs7 = add_poster_plane(bm_front_notices, (1.20, 4.23, 0.60), (0.40, 0.35), (0.537, 0.073, 0.781, 0.512))
    uv_face_data.append((f7, uvs7))
    
    front_notices_obj = create_mesh_object("Front_Wall_Notices", col, bm_front_notices)
    front_notices_obj.data.materials.append(mats["M_Posters"])
    
    uv_layer = front_notices_obj.data.uv_layers.new(name="UVMap")
    for poly_idx, poly in enumerate(front_notices_obj.data.polygons):
        if poly_idx < len(uv_face_data):
            _, uvs = uv_face_data[poly_idx]
            for loop_i, loop_idx in enumerate(poly.loop_indices):
                uv_layer.data[loop_idx].uv = uvs[loop_i % 4]


# ==============================================================================
# 3. RIGHT WALL STORAGE & CORK NOTICE BOARD (East Wall at X = +3.60m)
# ==============================================================================
def build_right_wall_storage(col, mats):
    bm_rw = bmesh.new()
    add_box(bm_rw, (3.58, 0, 0.50), (0.04, 8.50, 1.00), mat_index=0)
    add_box(bm_rw, (3.56, 0, 1.00), (0.06, 8.50, 0.04), mat_index=0)
    rw_obj = create_mesh_object("Right_Wall_Wainscot", col, bm_rw)
    rw_obj.data.materials.append(mats["M_Wainscot_Wood"])

    bm_rw_plaster = bmesh.new()
    add_box(bm_rw_plaster, (3.58, 0, 2.05), (0.04, 8.50, 2.10), mat_index=0)
    rw_plaster_obj = create_mesh_object("Right_Wall_Plaster", col, bm_rw_plaster)
    rw_plaster_obj.data.materials.append(mats["M_Wall_Plaster"])

    # Double-Bay Cedar Bookshelves prominently framed on the right side
    bm_bookshelves = bmesh.new()
    bm_boxes = bmesh.new()
    
    book_mat_keys = [
        "M_Book_Spines", "M_Book_Red", "M_Book_Blue", "M_Book_Green",
        "M_Book_Gold", "M_Book_White_Binder", "M_Book_Navy"
    ]
    books_bmeshes = {k: bmesh.new() for k in book_mat_keys}
    
    for by_start in [-0.20, 1.20]:
        by_mid = by_start + 0.60
        add_box(bm_bookshelves, (3.38, by_start, 1.15), (0.38, 0.03, 2.30), mat_index=0)
        add_box(bm_bookshelves, (3.38, by_start + 1.20, 1.15), (0.38, 0.03, 2.30), mat_index=0)
        add_box(bm_bookshelves, (3.55, by_mid, 1.15), (0.02, 1.20, 2.30), mat_index=0)
        
        shelf_zs = [0.05, 0.45, 0.85, 1.25, 1.65, 2.05, 2.30]
        for sz in shelf_zs:
            add_box(bm_bookshelves, (3.38, by_mid, sz), (0.38, 1.20, 0.03), mat_index=0)
            
        np.random.seed(int(abs(by_start) * 100) + 1)
        for si in range(5):
            sz_base = shelf_zs[si] + 0.015
            shelf_h = shelf_zs[si + 1] - shelf_zs[si] - 0.03
            book_h = min(0.32, shelf_h - 0.03)
            curr_y = by_start + 0.04
            b_idx = 0
            while curr_y < by_start + 1.12:
                bw = np.random.uniform(0.04, 0.11)
                if curr_y + bw > by_start + 1.14:
                    break
                bh = book_h * np.random.uniform(0.85, 1.0)
                
                if si == 0:
                    mat_k = "M_Book_White_Binder" if (b_idx % 2 == 0) else "M_Book_Navy"
                elif si == 1:
                    mat_k = "M_Book_Spines"
                else:
                    mat_k = book_mat_keys[(si * 3 + b_idx) % len(book_mat_keys)]
                    
                add_box(books_bmeshes[mat_k], (3.38, curr_y + bw / 2.0, sz_base + bh / 2.0), (0.26, bw - 0.005, bh), mat_index=0)
                curr_y += bw
                b_idx += 1
                
        # Cardboard archive storage boxes on top
        add_box(bm_boxes, (3.38, by_start + 0.30, 2.44), (0.32, 0.42, 0.25), mat_index=0)
        add_box(bm_boxes, (3.38, by_start + 0.85, 2.44), (0.32, 0.45, 0.25), mat_index=0)
        add_cylinder(bm_boxes, (3.38, by_start + 0.58, 2.36), 0.04, 0.75, segments=12, axis='Y', mat_index=0)
        
    bs_obj = create_mesh_object("Cedar_Bookshelves", col, bm_bookshelves)
    bs_obj.data.materials.append(mats["M_Wainscot_Wood"])
    
    for k, bm_k in books_bmeshes.items():
        if len(bm_k.verts) > 0:
            b_obj = create_mesh_object(f"Books_{k}", col, bm_k)
            b_obj.data.materials.append(mats[k])
    
    boxes_obj = create_mesh_object("Archive_Boxes", col, bm_boxes)
    boxes_obj.data.materials.append(mats["M_Desk_Wood"])

    # Cork Bulletin Notice Board
    bm_cork = bmesh.new()
    bm_posters = bmesh.new()
    bm_pins = bmesh.new()
    
    add_box(bm_cork, (3.58, -2.00, 1.65), (0.03, 2.00, 1.10), mat_index=0)
    
    poster_configs = [
        (-1.40, 1.80, 0.45, 0.40),
        (-1.90, 1.80, 0.40, 0.65),
        (-2.40, 1.85, 0.45, 0.42),
    ]
    for py, pz, sy, sz in poster_configs:
        add_box(bm_posters, (3.56, py, pz), (0.01, sy, sz), mat_index=0)
        for dy in [-sy / 2.0 + 0.02, sy / 2.0 - 0.02]:
            add_cylinder(bm_pins, (3.55, py + dy, pz + sz / 2.0 - 0.02), 0.008, 0.015, segments=8, axis='X', mat_index=0)
            
    cork_obj = create_mesh_object("Cork_Bulletin_Board", col, bm_cork)
    cork_obj.data.materials.append(mats["M_Cork_Board"])
    
    posters_obj = create_mesh_object("Pinned_Posters", col, bm_posters)
    posters_obj.data.materials.append(mats["M_Posters"])
    
    pins_obj = create_mesh_object("Pushpins", col, bm_pins)
    pins_obj.data.materials.append(mats["M_Posca_Red"])


# ==============================================================================
# 4. REAR WALL & CUBBY STORAGE (South Wall at Y = -4.25m)
# ==============================================================================
def build_rear_wall(col, mats):
    bm_rw = bmesh.new()
    add_box(bm_rw, (0, -4.24, 0.50), (7.20, 0.04, 1.00), mat_index=0)
    add_box(bm_rw, (0, -4.25, 2.05), (7.20, 0.04, 2.10), mat_index=0)
    rear_wall_obj = create_mesh_object("Rear_Wall", col, bm_rw)
    rear_wall_obj.data.materials.append(mats["M_Wall_Plaster"])

    # Student Cubbies along rear wall
    bm_rear = bmesh.new()
    add_box(bm_rear, (-0.70, -4.05, 0.55), (4.80, 0.35, 1.10), mat_index=0)
    rear_obj = create_mesh_object("Rear_Cubbies", col, bm_rear)
    rear_obj.data.materials.append(mats["M_Wainscot_Wood"])


# ==============================================================================
# 5. STUDENT DESKS, CHAIRS & HERO PROP CLUSTERS
# ==============================================================================
def build_desk_mesh():
    bm = bmesh.new()
    add_box(bm, (0, 0, 0.73), (0.65, 0.45, 0.02), mat_index=0)
    
    leg_x = 0.28
    leg_y = 0.18
    for lx in [-leg_x, leg_x]:
        for ly in [-leg_y, leg_y]:
            add_cylinder(bm, (lx, ly, 0.36), 0.011, 0.72, segments=12, axis='Z', mat_index=1)
            add_cylinder(bm, (lx, ly, 0.01), 0.014, 0.02, segments=12, axis='Z', mat_index=1)
            
    for lx in [-leg_x, leg_x]:
        add_cylinder(bm, (lx, 0, 0.15), 0.009, 0.36, segments=8, axis='Y', mat_index=1)
        add_cylinder(bm, (lx, 0, 0.68), 0.009, 0.36, segments=8, axis='Y', mat_index=1)
    add_cylinder(bm, (0, -leg_y, 0.15), 0.009, 0.56, segments=8, axis='X', mat_index=1)
    
    add_box(bm, (0, 0, 0.63), (0.54, 0.34, 0.09), mat_index=1)
    add_cylinder(bm, (-leg_x - 0.015, -0.05, 0.65), 0.005, 0.04, segments=8, axis='X', mat_index=1)
    
    return bm

def build_chair_mesh():
    bm = bmesh.new()
    add_box(bm, (0, 0, 0.43), (0.38, 0.40, 0.015), mat_index=0)
    add_box(bm, (0, -0.18, 0.72), (0.38, 0.015, 0.16), mat_index=0)
    
    lx = 0.16
    ly = 0.16
    add_cylinder(bm, (-lx,  ly, 0.215), 0.010, 0.43, segments=10, axis='Z', mat_index=1)
    add_cylinder(bm, ( lx,  ly, 0.215), 0.010, 0.43, segments=10, axis='Z', mat_index=1)
    add_cylinder(bm, (-lx, -ly, 0.375), 0.010, 0.75, segments=10, axis='Z', mat_index=1)
    add_cylinder(bm, ( lx, -ly, 0.375), 0.010, 0.75, segments=10, axis='Z', mat_index=1)
    
    add_cylinder(bm, (0, -ly, 0.12), 0.008, 0.32, segments=8, axis='X', mat_index=1)
    add_cylinder(bm, (0,  ly, 0.12), 0.008, 0.32, segments=8, axis='X', mat_index=1)
    add_cylinder(bm, (-lx, 0, 0.12), 0.008, 0.32, segments=8, axis='Y', mat_index=1)
    add_cylinder(bm, ( lx, 0, 0.12), 0.008, 0.32, segments=8, axis='Y', mat_index=1)
    
    return bm

def build_student_desks_and_chairs(col, mats):
    bm_desk = build_desk_mesh()
    desk_mesh = bpy.data.meshes.new("Master_Desk_Mesh")
    bm_desk.to_mesh(desk_mesh)
    bm_desk.free()
    desk_mesh.materials.append(mats["M_Desk_Wood"])
    desk_mesh.materials.append(mats["M_Steel_Grey"])
    
    bm_chair = build_chair_mesh()
    chair_mesh = bpy.data.meshes.new("Master_Chair_Mesh")
    bm_chair.to_mesh(chair_mesh)
    bm_chair.free()
    chair_mesh.materials.append(mats["M_Chair_Wood"])
    chair_mesh.materials.append(mats["M_Steel_Grey"])
    
    # 5 Columns (X = -2.20 to +2.20) x 6 Rows (Y = -2.40 to +2.60)
    col_xs = [-2.20, -1.10, 0.00, 1.10, 2.20]
    row_ys = [-2.40, -1.40, -0.40, 0.60, 1.60, 2.60]
    
    for ci, cx in enumerate(col_xs):
        for ri, ry in enumerate(row_ys):
            is_crafting = (ri in [3, 4] and ci in [1, 2])
            is_hero_right = (ri == 0 and ci == 3) # Foreground Right Desk (Desk 1-4)
            is_hero_center = (ri == 0 and ci == 2) # Foreground Center Desk (Desk 1-3)
            is_hero_left = (ri == 0 and ci == 0) # Foreground Left Desk (Desk 1-1)
            
            if is_crafting:
                dx = -0.87 if ci == 1 else -0.23
                dy = 0.85 if ri == 3 else 1.35
                rot_z = 0.0
            else:
                np.random.seed(ci * 10 + ri + 5)
                dx = cx + np.random.uniform(-0.02, 0.02)
                dy = ry + np.random.uniform(-0.02, 0.02)
                rot_z = np.random.uniform(-0.02, 0.02)
                
            d_obj = bpy.data.objects.new(f"Desk_{ri+1}_{ci+1}", desk_mesh)
            d_obj.location = (dx, dy, 0)
            d_obj.rotation_euler = (0, 0, rot_z)
            col.objects.link(d_obj)
            
            chair_y_dist = -0.46 - (0.10 if (is_hero_right or np.random.rand() > 0.6) else 0.02)
            c_obj = bpy.data.objects.new(f"Chair_{ri+1}_{ci+1}", chair_mesh)
            c_obj.location = (dx + np.random.uniform(-0.01, 0.01), dy + chair_y_dist, 0)
            c_obj.rotation_euler = (0, 0, rot_z + np.random.uniform(-0.025, 0.025))
            col.objects.link(c_obj)
            
            if (ri + ci) % 2 == 0 or is_hero_right or is_hero_left:
                bm_bag = bmesh.new()
                add_box(bm_bag, (dx - 0.32, dy, 0.38), (0.10, 0.38, 0.28), mat_index=0)
                add_cylinder(bm_bag, (dx - 0.30, dy, 0.54), 0.008, 0.22, segments=8, axis='Z', mat_index=0)
                bag_obj = create_mesh_object(f"School_Bag_{ri+1}_{ci+1}", col, bm_bag)
                bag_obj.data.materials.append(mats["M_Bag_Navy"])

    # -------------------------------------------------------------------------
    # HERO DESK 1: Foreground Right (Desk 1-4, X = +1.10, Y = -2.40)
    # -------------------------------------------------------------------------
    h1_x, h1_y = 1.10, -2.40
    
    # Open B5 Math/Doodle Notebook
    bm_nb1 = bmesh.new()
    add_box(bm_nb1, (h1_x - 0.08, h1_y + 0.02, 0.743), (0.28, 0.21, 0.006), mat_index=0)
    nb1_obj = create_mesh_object("Hero_Notebook_1", col, bm_nb1)
    nb1_obj.data.materials.append(mats["M_Notebook"])
    nb1_obj.rotation_euler = (0, 0, math.radians(-6.0))

    # Polka Dot Canvas Pencil Pouch with Strawberry Mascot Charm
    bm_pc1 = bmesh.new()
    add_box(bm_pc1, (h1_x + 0.16, h1_y + 0.12, 0.755), (0.19, 0.07, 0.04), mat_index=0)
    add_cylinder(bm_pc1, (h1_x + 0.25, h1_y + 0.12, 0.755), 0.015, 0.03, segments=8, axis='X', mat_index=0)
    add_cylinder(bm_pc1, (h1_x + 0.27, h1_y + 0.10, 0.748), 0.012, 0.012, segments=8, axis='Z', mat_index=1)
    pc1_obj = create_mesh_object("Hero_Pencil_Case_1", col, bm_pc1)
    pc1_obj.data.materials.append(mats["M_Pencil_Case"])
    pc1_obj.data.materials.append(mats["M_Posca_Red"])
    pc1_obj.rotation_euler = (0, 0, math.radians(12.0))

    # Stationery (Mechanical Pencil & Eraser)
    bm_stat1 = bmesh.new()
    add_cylinder(bm_stat1, (h1_x + 0.08, h1_y - 0.10, 0.744), 0.005, 0.14, segments=8, axis='Y', mat_index=0)
    add_box(bm_stat1, (h1_x + 0.18, h1_y - 0.04, 0.746), (0.045, 0.022, 0.014), mat_index=1)
    stat1_obj = create_mesh_object("Hero_Stationery_1", col, bm_stat1)
    stat1_obj.data.materials.append(mats["M_Posca_Blue"])
    stat1_obj.data.materials.append(mats["M_Posca_White"])

    # Sage Green Thermos Flask
    bm_therm1 = bmesh.new()
    add_cylinder(bm_therm1, (h1_x + 0.22, h1_y - 0.10, 0.835), 0.035, 0.19, segments=16, axis='Z', mat_index=0)
    add_cylinder(bm_therm1, (h1_x + 0.22, h1_y - 0.10, 0.935), 0.036, 0.02, segments=16, axis='Z', mat_index=1)
    therm1_obj = create_mesh_object("Hero_Thermos_1", col, bm_therm1)
    therm1_obj.data.materials.append(mats["M_Thermos"])
    therm1_obj.data.materials.append(mats["M_Steel_Grey"])

    # -------------------------------------------------------------------------
    # HERO DESK 2: Foreground Center (Desk 1-3, X = 0.00, Y = -2.40)
    # -------------------------------------------------------------------------
    h2_x, h2_y = 0.00, -2.40
    bm_nb2 = bmesh.new()
    add_box(bm_nb2, (h2_x + 0.02, h2_y + 0.02, 0.743), (0.28, 0.21, 0.006), mat_index=0)
    nb2_obj = create_mesh_object("Hero_Notebook_2", col, bm_nb2)
    nb2_obj.data.materials.append(mats["M_Notebook"])
    nb2_obj.rotation_euler = (0, 0, math.radians(4.0))

    bm_pc2 = bmesh.new()
    add_box(bm_pc2, (h2_x - 0.18, h2_y + 0.08, 0.755), (0.18, 0.06, 0.04), mat_index=0)
    pc2_obj = create_mesh_object("Hero_Pencil_Case_2", col, bm_pc2)
    pc2_obj.data.materials.append(mats["M_Posca_Pink"])

    # -------------------------------------------------------------------------
    # HERO DESK 3: Foreground Left (Desk 1-1, X = -2.20, Y = -2.40)
    # -------------------------------------------------------------------------
    h3_x, h3_y = -2.20, -2.40
    bm_nb3 = bmesh.new()
    add_box(bm_nb3, (h3_x + 0.04, h3_y + 0.02, 0.743), (0.28, 0.21, 0.006), mat_index=0)
    nb3_obj = create_mesh_object("Hero_Notebook_3", col, bm_nb3)
    nb3_obj.data.materials.append(mats["M_Notebook"])
    nb3_obj.rotation_euler = (0, 0, math.radians(-3.0))

    bm_pc3 = bmesh.new()
    add_box(bm_pc3, (h3_x + 0.16, h3_y + 0.10, 0.755), (0.18, 0.06, 0.04), mat_index=0)
    pc3_obj = create_mesh_object("Hero_Pencil_Case_3", col, bm_pc3)
    pc3_obj.data.materials.append(mats["M_Posca_Blue"])

    # -------------------------------------------------------------------------
    # COLLABORATIVE CRAFTING ISLAND (Crafting Cluster Workbench)
    # -------------------------------------------------------------------------
    cw_x, cw_y = -0.55, 1.10
    
    # A2 Green Grid Cutting Mat
    bm_cmat = bmesh.new()
    add_box(bm_cmat, (cw_x - 0.05, cw_y - 0.05, 0.744), (0.60, 0.45, 0.005), mat_index=0)
    cmat_obj = create_mesh_object("Crafting_Cutting_Mat", col, bm_cmat)
    cmat_obj.data.materials.append(mats["M_Cutting_Mat"])

    # Cardboard Mascot Standee (Tanuki Chef)
    bm_standee = bmesh.new()
    add_box(bm_standee, (cw_x + 0.15, cw_y + 0.10, 0.965), (0.35, 0.015, 0.45), mat_index=0)
    add_box(bm_standee, (cw_x + 0.15, cw_y + 0.16, 0.815), (0.20, 0.12, 0.15), mat_index=0)
    standee_obj = create_mesh_object("Crafting_Mascot_Standee", col, bm_standee)
    standee_obj.data.materials.append(mats["M_Mascot_Standee"])
    standee_obj.rotation_euler = (0, 0, math.radians(-15.0))

    # Posca Marker Pens Scatter
    posca_list = [
        ("M_Posca_Red",    cw_x - 0.18, cw_y + 0.12,  18.0),
        ("M_Posca_Yellow", cw_x - 0.24, cw_y + 0.08, -12.0),
        ("M_Posca_Blue",   cw_x - 0.15, cw_y - 0.16,  45.0),
        ("M_Posca_Green",  cw_x - 0.02, cw_y - 0.20, -30.0),
        ("M_Posca_Pink",   cw_x + 0.22, cw_y - 0.15,  15.0),
        ("M_Posca_White",  cw_x + 0.28, cw_y - 0.08, -75.0),
    ]
    for pmat_name, px, py, prot in posca_list:
        bm_pen = bmesh.new()
        add_cylinder(bm_pen, (px, py, 0.748), 0.007, 0.13, segments=8, axis='X', mat_index=0)
        add_cylinder(bm_pen, (px + 0.06, py, 0.748), 0.008, 0.035, segments=8, axis='X', mat_index=0)
        pen_obj = create_mesh_object(f"Posca_{pmat_name}", col, bm_pen)
        pen_obj.data.materials.append(mats[pmat_name])
        pen_obj.rotation_euler = (0, 0, math.radians(prot))

    # Glico Pocky Chocolate Box
    bm_pocky = bmesh.new()
    add_box(bm_pocky, (cw_x - 0.25, cw_y - 0.05, 0.752), (0.09, 0.15, 0.025), mat_index=0)
    pocky_obj = create_mesh_object("Crafting_Pocky_Box", col, bm_pocky)
    pocky_obj.data.materials.append(mats["M_Pocky"])
    pocky_obj.rotation_euler = (0, 0, math.radians(22.0))

    # Steel Ruler & Utility Knife
    bm_tools = bmesh.new()
    add_box(bm_tools, (cw_x + 0.05, cw_y + 0.14, 0.743), (0.32, 0.03, 0.002), mat_index=0)
    add_box(bm_tools, (cw_x - 0.08, cw_y + 0.18, 0.747), (0.14, 0.025, 0.012), mat_index=1)
    tools_obj = create_mesh_object("Crafting_Tools", col, bm_tools)
    tools_obj.data.materials.append(mats["M_Steel_Grey"])
    tools_obj.data.materials.append(mats["M_Posca_Yellow"])


# ==============================================================================
# 6. EXTERIOR COURTYARD, FOLIAGE & OPPOSING SCHOOL BUILDING VISTA
# ==============================================================================
def build_exterior_environment(col, mats):
    # Courtyard Ground Terrain (at Z = -8.20m)
    bm_ground = bmesh.new()
    add_box(bm_ground, (-25.0, 0, -8.25), (45.0, 65.0, 0.10), mat_index=0)
    add_box(bm_ground, (-16.0, 0, -8.15), (16.0, 50.0, 0.10), mat_index=1)
    ground_obj = create_mesh_object("Exterior_Courtyard_Ground", col, bm_ground)
    ground_obj.data.materials.append(mats["M_Ext_Concrete"])
    ground_obj.data.materials.append(mats["M_Ext_Building_Wall"])

    # Autumn Courtyard Trees (Zelkova & Ginkgo)
    # Set back at X = -20m to -26m, height 9m to 10.5m
    tree_configs = [
        (-20.5,  4.5, -8.20,  9.5, 3.5, "M_Foliage_Autumn"),
        (-22.0, -1.5, -8.20, 10.0, 3.8, "M_Foliage_Autumn"),
        (-21.0, -6.5, -8.20,  9.0, 3.2, "M_Foliage_Ginkgo"),
        (-25.5,  9.0, -8.20, 10.5, 4.0, "M_Foliage_Autumn"),
        (-26.0, -9.5, -8.20, 10.0, 3.8, "M_Foliage_Ginkgo"),
    ]
    for ti, (tx, ty, tz, th, cr, leaf_mat_name) in enumerate(tree_configs):
        bm_trunk = bmesh.new()
        add_cylinder(bm_trunk, (tx, ty, tz + th / 2.0), 0.28, th, segments=10, axis='Z', mat_index=0)
        trunk_obj = create_mesh_object(f"Tree_Trunk_{ti+1}", col, bm_trunk)
        trunk_obj.data.materials.append(mats["M_Tree_Bark"])

        bm_leaves = bmesh.new()
        canopy_z = tz + th - cr * 0.35
        np.random.seed(ti * 47 + 11)
        for _ in range(14):
            ox = np.random.uniform(-cr * 0.60, cr * 0.60)
            oy = np.random.uniform(-cr * 0.60, cr * 0.60)
            oz = np.random.uniform(-cr * 0.40, cr * 0.50)
            cluster_r = np.random.uniform(cr * 0.35, cr * 0.65)
            add_cylinder(bm_leaves, (tx + ox, ty + oy, canopy_z + oz), cluster_r, cluster_r * 1.3, segments=8, axis='Z', mat_index=0)
            add_cylinder(bm_leaves, (tx + ox, ty + oy, canopy_z + oz), cluster_r, cluster_r * 1.3, segments=8, axis='X', mat_index=0)

        leaf_obj = create_mesh_object(f"Tree_Leaves_{ti+1}", col, bm_leaves)
        leaf_obj.data.materials.append(mats[leaf_mat_name])

    # Opposing School Wing Building Facade (Setback at X = -34.0m)
    bm_opp_bldg = bmesh.new()
    add_box(bm_opp_bldg, (-34.0, 0, -1.20), (8.0, 60.0, 14.0), mat_index=0)
    for fl in range(3):
        fz = -6.0 + fl * 4.5
        for wy in range(-24, 25, 4):
            add_box(bm_opp_bldg, (-29.8, wy, fz + 1.2), (0.5, 2.8, 1.8), mat_index=1)
            add_box(bm_opp_bldg, (-29.4, wy, fz), (1.4, 3.2, 0.2), mat_index=0)
            
    opp_bldg_obj = create_mesh_object("Opposing_School_Wing", col, bm_opp_bldg)
    opp_bldg_obj.data.materials.append(mats["M_Ext_Building_Wall"])
    opp_bldg_obj.data.materials.append(mats["M_Window_Frame"])
    opp_bldg_obj.visible_shadow = False

    # Sky Backdrop Billboard (Camera-ray-only emission shader)
    mat_sky_billboard = bpy.data.materials.new("M_Sky_Backdrop")
    mat_sky_billboard.use_nodes = True
    sb_nodes = mat_sky_billboard.node_tree.nodes
    sb_links = mat_sky_billboard.node_tree.links
    sb_nodes.clear()
    sb_out = sb_nodes.new("ShaderNodeOutputMaterial")
    sb_lp = sb_nodes.new("ShaderNodeLightPath")
    sb_trans = sb_nodes.new("ShaderNodeBsdfTransparent")
    sb_emit = sb_nodes.new("ShaderNodeEmission")
    sb_emit.inputs["Strength"].default_value = 1.6
    sb_tex = classroom_materials.load_image_texture(sb_nodes, "exterior_sky.png")
    sb_links.new(sb_tex.outputs["Color"], sb_emit.inputs["Color"])
    
    sb_mix = sb_nodes.new("ShaderNodeMixShader")
    sb_links.new(sb_lp.outputs["Is Camera Ray"], sb_mix.inputs["Factor"])
    sb_links.new(sb_trans.outputs["BSDF"], sb_mix.inputs[1])
    sb_links.new(sb_emit.outputs["Emission"], sb_mix.inputs[2])
    sb_links.new(sb_mix.outputs["Shader"], sb_out.inputs["Surface"])
    
    bm_sky_plane = bmesh.new()
    add_box(bm_sky_plane, (-37.5, 0, 4.0), (0.2, 70.0, 30.0), mat_index=0)
    sky_plane_obj = create_mesh_object("Sky_Backdrop_Plane", col, bm_sky_plane)
    sky_plane_obj.data.materials.append(mat_sky_billboard)
    sky_plane_obj.visible_shadow = False


# ==============================================================================
# 7. GOLDEN HOUR LIGHTING, VOLUMETRIC ATMOSPHERE & CAMERA
# ==============================================================================
def build_lighting_and_atmosphere(col, mats):
    # 1. Multi-Scattering Nishita Physical Sky Environment
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("World")
        bpy.context.scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()
    
    w_out = wnodes.new("ShaderNodeOutputWorld")
    sky_node = wnodes.new("ShaderNodeTexSky")
    sky_node.sky_type = 'MULTIPLE_SCATTERING'
    sky_node.sun_elevation = math.radians(16.0)
    sky_node.sun_rotation = math.radians(220.0)
    sky_node.air_density = 1.0
    sky_node.aerosol_density = 2.0
    sky_node.ozone_density = 1.2
    sky_node.sun_intensity = 1.0
    
    w_bg = wnodes.new("ShaderNodeBackground")
    w_bg.inputs["Strength"].default_value = 1.0
    wlinks.new(sky_node.outputs["Color"], w_bg.inputs["Color"])
    wlinks.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # 2. Primary Directional Sun Lamp (Golden Amber 3150K)
    sun_data = bpy.data.lights.new(name="Sun_Golden_Hour", type='SUN')
    sun_data.energy = 38.0
    sun_data.color = (1.0, 0.68, 0.32) # 3150K Golden Amber
    sun_data.angle = math.radians(0.85)
    
    sun_obj = bpy.data.objects.new(name="Sun_Golden_Hour", object_data=sun_data)
    sun_ray_dir = Vector((0.88, 0.35, -0.32)).normalized()
    sun_rot_quat = sun_ray_dir.to_track_quat('-Z', 'Y')
    sun_obj.rotation_euler = sun_rot_quat.to_euler()
    sun_obj.location = (-15.0, -5.0, 8.0)
    col.objects.link(sun_obj)

    # 3. Soft Cool Sky Fill Area Light through window opening
    sky_fill_data = bpy.data.lights.new(name="Sky_Blue_Fill", type='AREA')
    sky_fill_data.energy = 30.0
    sky_fill_data.color = (0.50, 0.70, 0.95)
    sky_fill_data.size = 8.5
    sky_fill_data.size_y = 2.2
    
    sky_fill_obj = bpy.data.objects.new(name="Sky_Blue_Fill", object_data=sky_fill_data)
    sky_fill_obj.location = (-3.70, 0.0, 1.85)
    sky_fill_obj.rotation_euler = (0, math.radians(90.0), 0)
    col.objects.link(sky_fill_obj)

    # 4. Interior Volumetric Atmosphere Box (Tyndall Godrays)
    mat_vol = bpy.data.materials.new("M_Volumetric_Godrays")
    mat_vol.use_nodes = True
    mat_vol.node_tree.nodes.clear()
    v_nodes = mat_vol.node_tree.nodes
    v_links = mat_vol.node_tree.links
    v_out = v_nodes.new("ShaderNodeOutputMaterial")
    v_vol = v_nodes.new("ShaderNodeVolumePrincipled")
    v_vol.inputs["Density"].default_value = 0.0003
    v_vol.inputs["Anisotropy"].default_value = 0.75
    v_vol.inputs["Color"].default_value = (1.0, 0.88, 0.65, 1.0)
    v_links.new(v_vol.outputs["Volume"], v_out.inputs["Volume"])
    
    bm_vol = bmesh.new()
    add_box(bm_vol, (0, 0, 1.55), (7.30, 8.60, 3.10), mat_index=0)
    vol_obj = create_mesh_object("Volumetric_Atmosphere_Box", col, bm_vol)
    vol_obj.data.materials.append(mat_vol)

    # 5. Cinematic Camera (Framing Window, Blackboard, Hero Desks & Right Bookshelf)
    cam_data = bpy.data.cameras.new(name="Cinematic_Camera")
    cam_data.lens = 28.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 2.85
    cam_data.dof.aperture_fstop = 2.8
    
    cam_obj = bpy.data.objects.new(name="Cinematic_Camera", object_data=cam_data)
    cam_loc = Vector((2.40, -3.70, 1.35))
    target_loc = Vector((-0.30, 2.60, 1.20))
    direction = target_loc - cam_loc
    rot_quat = direction.to_track_quat('-Z', 'Y')
    
    cam_obj.location = cam_loc
    cam_obj.rotation_euler = rot_quat.to_euler()
    col.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
