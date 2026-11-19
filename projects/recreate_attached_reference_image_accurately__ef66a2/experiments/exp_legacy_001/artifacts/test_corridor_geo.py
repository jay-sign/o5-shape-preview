import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

import build_materials

def create_corridor_mesh():
    build_materials.clear_scene()
    
    col_arch = build_materials.create_collection("ENV_ARCHITECTURE")
    col_lights = build_materials.create_collection("ENV_LIGHTING")
    col_space = build_materials.create_collection("ENV_SPACE")
    
    mat_pvdf = build_materials.create_white_pvdf_material()
    mat_floor = build_materials.create_epoxy_floor_material()
    mat_copper = build_materials.create_copper_trim_material()
    mat_rubber = build_materials.create_dark_rubber_material()
    mat_titanium = build_materials.create_brushed_titanium_material()
    mat_glass = build_materials.create_window_glass_material()
    mat_led = build_materials.create_led_light_material(strength=12.0)
    mat_earth = build_materials.create_earth_material()
    
    # -------------------------------------------------------------
    # 1. MAIN FLOOR
    # -------------------------------------------------------------
    bm = bmesh.new()
    v1 = bm.verts.new((-1.80, -10.0, 0.0))
    v2 = bm.verts.new(( 1.60, -10.0, 0.0))
    v3 = bm.verts.new(( 1.60,  10.0, 0.0))
    v4 = bm.verts.new((-1.80,  10.0, 0.0))
    bm.faces.new([v1, v2, v3, v4])
    
    mesh = bpy.data.meshes.new("Mesh_Floor")
    bm.to_mesh(mesh)
    bm.free()
    
    floor_obj = bpy.data.objects.new("Corridor_Floor", mesh)
    col_arch.objects.link(floor_obj)
    floor_obj.data.materials.append(mat_floor)
    
    # -------------------------------------------------------------
    # 2. COPPER / ORANGE SAFETY STRIPS
    # -------------------------------------------------------------
    # Port strip
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.805, 0.0, 0.012))
    p_strip = bpy.context.active_object
    p_strip.name = "Safety_Strip_Port"
    p_strip.scale = (0.015, 20.0, 0.024)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(p_strip)
    bpy.context.scene.collection.objects.unlink(p_strip)
    p_strip.data.materials.append(mat_copper)
    
    # Starboard strip
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.605, 0.0, 0.012))
    s_strip = bpy.context.active_object
    s_strip.name = "Safety_Strip_Stbd"
    s_strip.scale = (0.015, 20.0, 0.024)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(s_strip)
    bpy.context.scene.collection.objects.unlink(s_strip)
    s_strip.data.materials.append(mat_copper)
    
    # -------------------------------------------------------------
    # 3. RIGHT (STARBOARD) WALL & CEILING & PORT COVE
    # -------------------------------------------------------------
    # Continuous corridor profile from Starboard floor to Port top of window
    # Profile points in (X, Z):
    # Stbd Base:
    # 0: (1.61, 0.0)
    # 1: (1.55, 0.35)
    # 2: (1.55, 1.34)
    # 3: (1.58, 1.34) (Shadow gap)
    # 4: (1.58, 1.365)
    # 5: (1.55, 1.365)
    # 6: (1.55, 2.30)
    # 7: (1.48, 2.65) (Shoulder)
    # 8: (1.20, 2.95)
    # 9: (0.88, 3.25) (Light trough right)
    # 10: (0.85, 3.32) (Light trough recess)
    # 11: (0.65, 3.36)
    # 12: (0.62, 3.30) (Light trough left)
    # 13: (0.00, 3.42) (Ceiling apex)
    # 14: (-0.80, 3.40)
    # 15: (-1.60, 3.28)
    # 16: (-2.40, 3.05) (Port Cove)
    # 17: (-3.20, 2.75) (Port Window Top)
    
    main_profile = [
        ( 1.61, 0.00),
        ( 1.55, 0.35),
        ( 1.55, 1.34),
        ( 1.58, 1.34),
        ( 1.58, 1.365),
        ( 1.55, 1.365),
        ( 1.55, 2.30),
        ( 1.48, 2.65),
        ( 1.20, 2.95),
        ( 0.88, 3.25),
        ( 0.85, 3.32),
        ( 0.65, 3.36),
        ( 0.62, 3.30),
        ( 0.00, 3.42),
        (-0.80, 3.40),
        (-1.60, 3.28),
        (-2.40, 3.05),
        (-3.20, 2.75),
    ]
    
    bm_main = bmesh.new()
    y_cuts = [-10.0, -7.5, -5.0, -2.5, 0.0, 2.5, 5.0, 7.5, 10.0]
    
    grid = []
    for y in y_cuts:
        row = []
        for x, z in main_profile:
            v = bm_main.verts.new((x, y, z))
            row.append(v)
        grid.append(row)
        
    for j in range(len(y_cuts) - 1):
        for i in range(len(main_profile) - 1):
            v1 = grid[j][i]
            v2 = grid[j][i+1]
            v3 = grid[j+1][i+1]
            v4 = grid[j+1][i]
            bm_main.faces.new([v1, v2, v3, v4])
            
    mesh_main = bpy.data.meshes.new("Mesh_Corridor_Ceiling_Wall")
    bm_main.to_mesh(mesh_main)
    bm_main.free()
    
    obj_main = bpy.data.objects.new("Corridor_Ceiling_Starboard", mesh_main)
    col_arch.objects.link(obj_main)
    obj_main.data.materials.append(mat_pvdf)
    for poly in obj_main.data.polygons:
        poly.use_smooth = True
        
    # -------------------------------------------------------------
    # 4. PORT LOWER SILL & KICKBOARD
    # -------------------------------------------------------------
    # Profile:
    # 0: (-1.81, 0.00) (Base)
    # 1: (-2.30, 0.65) (Slanted kickboard)
    # 2: (-2.45, 0.65) (Lean ledge)
    # 3: (-2.45, 0.72) (Window frame bottom lip)
    
    port_sill_profile = [
        (-1.81, 0.00),
        (-2.30, 0.65),
        (-2.45, 0.65),
        (-2.45, 0.72),
    ]
    
    bm_sill = bmesh.new()
    sill_grid = []
    for y in y_cuts:
        row = []
        for x, z in port_sill_profile:
            v = bm_sill.verts.new((x, y, z))
            row.append(v)
        sill_grid.append(row)
        
    for j in range(len(y_cuts) - 1):
        for i in range(len(port_sill_profile) - 1):
            v1 = sill_grid[j][i]
            v2 = sill_grid[j][i+1]
            v3 = sill_grid[j+1][i+1]
            v4 = sill_grid[j+1][i]
            bm_sill.faces.new([v1, v2, v3, v4])
            
    mesh_sill = bpy.data.meshes.new("Mesh_Port_Sill")
    bm_sill.to_mesh(mesh_sill)
    bm_sill.free()
    
    obj_sill = bpy.data.objects.new("Port_Lower_Sill", mesh_sill)
    col_arch.objects.link(obj_sill)
    obj_sill.data.materials.append(mat_pvdf)
    for poly in obj_sill.data.polygons:
        poly.use_smooth = True

    # -------------------------------------------------------------
    # 5. PORT WINDOW WALL & MULLIONS & FRAMES
    # -------------------------------------------------------------
    # Canted Plane: Bottom (-2.45, 0.72) -> Top (-3.20, 2.75)
    # Width in Z: 2.03m, dx = -0.75m -> Angle = 20.3°
    # Normal points inward to corridor:
    # dx = -0.75, dz = 2.03 -> normal (nx, nz) = (2.03, 0.75) normalized -> (0.938, 0.347)
    
    window_bays = [
        (-8.8, -3.8), # Bay 1
        (-3.0,  1.0), # Bay 2
        ( 1.8,  5.8), # Bay 3
        ( 6.6,  9.4), # Bay 4
    ]
    
    mullions = [
        (-10.0, -8.8),
        (-3.8,  -3.0),
        ( 1.0,   1.8),
        ( 5.8,   6.6),
        ( 9.4,  10.0),
    ]
    
    def z_to_x(z):
        t = (z - 0.72) / (2.75 - 0.72)
        return -2.45 + t * (-3.20 - (-2.45))
        
    # Build Solid Mullions
    for idx, (my1, my2) in enumerate(mullions):
        bm_m = bmesh.new()
        v1 = bm_m.verts.new((z_to_x(0.72), my1, 0.72))
        v2 = bm_m.verts.new((z_to_x(0.72), my2, 0.72))
        v3 = bm_m.verts.new((z_to_x(2.75), my2, 2.75))
        v4 = bm_m.verts.new((z_to_x(2.75), my1, 2.75))
        bm_m.faces.new([v1, v2, v3, v4])
        
        mesh_m = bpy.data.meshes.new(f"Mesh_Mullion_{idx+1}")
        bm_m.to_mesh(mesh_m)
        bm_m.free()
        
        obj_m = bpy.data.objects.new(f"Mullion_{idx+1}", mesh_m)
        col_arch.objects.link(obj_m)
        obj_m.data.materials.append(mat_pvdf)
        for poly in obj_m.data.polygons:
            poly.use_smooth = True
            
    # Build Window Frames with Apertures
    for idx, (wy1, wy2) in enumerate(window_bays):
        # Window cutout:
        pad_y = 0.15
        pad_z = 0.12
        y_min = wy1 + pad_y
        y_max = wy2 - pad_y
        z_min = 0.72 + pad_z
        z_max = 2.75 - pad_z
        r_corner = 0.36
        num_corner = 8
        
        # 2D contour in (Y, Z)
        pts_2d = []
        # BR
        for i in range(num_corner + 1):
            th = -math.pi/2 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_max - r_corner + r_corner*math.cos(th), z_min + r_corner + r_corner*math.sin(th)))
        # TR
        for i in range(num_corner + 1):
            th = 0 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_max - r_corner + r_corner*math.cos(th), z_max - r_corner + r_corner*math.sin(th)))
        # TL
        for i in range(num_corner + 1):
            th = math.pi/2 + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_min + r_corner + r_corner*math.cos(th), z_max - r_corner + r_corner*math.sin(th)))
        # BL
        for i in range(num_corner + 1):
            th = math.pi + (math.pi/2)*(i/num_corner)
            pts_2d.append((y_min + r_corner + r_corner*math.cos(th), z_min + r_corner + r_corner*math.sin(th)))
            
        N = len(pts_2d)
        bm_w = bmesh.new()
        
        # 4 Outer boundary vertices of bay
        v_b_bl = bm_w.verts.new((z_to_x(0.72), wy1, 0.72))
        v_b_br = bm_w.verts.new((z_to_x(0.72), wy2, 0.72))
        v_b_tr = bm_w.verts.new((z_to_x(2.75), wy2, 2.75))
        v_b_tl = bm_w.verts.new((z_to_x(2.75), wy1, 2.75))
        
        # Ring 0: Opening on wall
        ring0 = [bm_w.verts.new((z_to_x(pz), py, pz)) for py, pz in pts_2d]
        
        # Inward Bevel: displace 0.08m into opening and -0.06m along normal (outward/depth)
        # Normal pointing into corridor is (0.938, 0, 0.347), so depth offset is (-0.06 * 0.938, 0, -0.06 * 0.347)
        mid_y = (y_min + y_max) * 0.5
        mid_z = (z_min + z_max) * 0.5
        
        ring1 = [] # Bevel lip
        ring2 = [] # Gasket
        ring3 = [] # Glass
        
        for py, pz in pts_2d:
            px = z_to_x(pz)
            dy = py - mid_y
            dz = pz - mid_z
            dlen = math.sqrt(dy*dy + dz*dz)
            uy = dy / dlen
            uz = dz / dlen
            
            # Bevel lip
            b_x = px - 0.06 * 0.938
            b_y = py - uy * 0.06
            b_z = pz - 0.06 * 0.347
            ring1.append(bm_w.verts.new((b_x, b_y, b_z)))
            
            # Gasket
            g_x = b_x - 0.03 * 0.938
            g_y = b_y - uy * 0.02
            g_z = b_z - 0.03 * 0.347
            ring2.append(bm_w.verts.new((g_x, g_y, g_z)))
            
            # Glass
            gl_x = g_x - 0.02 * 0.938
            gl_y = g_y - uy * 0.01
            gl_z = g_z - 0.02 * 0.347
            ring3.append(bm_w.verts.new((gl_x, gl_y, gl_z)))
            
        # Connect Bevel Quads (ring0 to ring1) -> PVDF
        for i in range(N):
            ni = (i + 1) % N
            bm_w.faces.new([ring0[i], ring0[ni], ring1[ni], ring1[i]])
            
        # Connect Gasket Quads (ring1 to ring2) -> Rubber
        faces_gasket = []
        for i in range(N):
            ni = (i + 1) % N
            f = bm_w.faces.new([ring1[i], ring1[ni], ring2[ni], ring2[i]])
            faces_gasket.append(f)
            
        # Connect Gasket to Glass (ring2 to ring3) -> Rubber
        for i in range(N):
            ni = (i + 1) % N
            f = bm_w.faces.new([ring2[i], ring2[ni], ring3[ni], ring3[i]])
            faces_gasket.append(f)
            
        # Glass Pane (ring3 to center vertex) -> Glass
        v_gl_center = bm_w.verts.new((
            z_to_x(mid_z) - 0.11 * 0.938,
            mid_y,
            mid_z - 0.11 * 0.347
        ))
        faces_glass = []
        for i in range(N):
            ni = (i + 1) % N
            f = bm_w.faces.new([ring3[i], ring3[ni], v_gl_center])
            faces_glass.append(f)
            
        # Outer bay wall faces surrounding opening:
        # Quad corners indices:
        i_br = 0
        i_tr = num_corner
        i_tl = 2 * num_corner
        i_bl = 3 * num_corner
        
        # Connect outer boundary to ring0
        for i in range(0, i_tr):
            bm_w.faces.new([v_b_br, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_br, v_b_tr, ring0[i_tr]])
        
        for i in range(i_tr, i_tl):
            bm_w.faces.new([v_b_tr, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_tr, v_b_tl, ring0[i_tl]])
        
        for i in range(i_tl, i_bl):
            bm_w.faces.new([v_b_tl, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_tl, v_b_bl, ring0[i_bl]])
        
        for i in range(i_bl, N - 1):
            bm_w.faces.new([v_b_bl, ring0[i], ring0[i+1]])
        bm_w.faces.new([v_b_bl, ring0[N-1], ring0[0]])
        bm_w.faces.new([v_b_bl, v_b_br, ring0[0]])
        
        mesh_w = bpy.data.meshes.new(f"Mesh_Window_Bay_{idx+1}")
        bm_w.to_mesh(mesh_w)
        bm_w.free()
        
        obj_w = bpy.data.objects.new(f"Window_Bay_{idx+1}", mesh_w)
        col_arch.objects.link(obj_w)
        obj_w.data.materials.append(mat_pvdf) # Mat index 0
        obj_w.data.materials.append(mat_rubber) # Mat index 1
        obj_w.data.materials.append(mat_glass) # Mat index 2
        
        # Assign material indices to polygons
        # In bmesh creation:
        # 1. Bevel faces (0 to N-1) -> mat 0 (PVDF)
        # 2. Gasket faces (N to 3N-1) -> mat 1 (Rubber)
        # 3. Glass faces (3N to 4N-1) -> mat 2 (Glass)
        # 4. Outer surrounding faces (4N to end) -> mat 0 (PVDF)
        for p_idx, poly in enumerate(obj_w.data.polygons):
            poly.use_smooth = True
            if N <= p_idx < 3 * N:
                poly.material_index = 1
            elif 3 * N <= p_idx < 4 * N:
                poly.material_index = 2
            else:
                poly.material_index = 0

    # -------------------------------------------------------------
    # 6. LINEAR LED CEILING LIGHT FIXTURES
    # -------------------------------------------------------------
    light_bars = [
        (-8.2, -6.5),
        (-5.8, -4.1),
        (-3.4, -1.7),
        (-1.0,  0.7),
        ( 1.4,  3.1),
        ( 3.8,  5.5),
        ( 6.2,  7.9),
        ( 8.2,  9.5),
    ]
    
    for idx, (ly_start, ly_end) in enumerate(light_bars):
        bm_l = bmesh.new()
        lx1 = 0.67
        lx2 = 0.83
        lz1 = 3.34
        lz2 = 3.32
        
        v1 = bm_l.verts.new((lx1, ly_start, lz1))
        v2 = bm_l.verts.new((lx2, ly_start, lz2))
        v3 = bm_l.verts.new((lx2, ly_end,   lz2))
        v4 = bm_l.verts.new((lx1, ly_end,   lz1))
        bm_l.faces.new([v1, v2, v3, v4])
        
        mesh_l = bpy.data.meshes.new(f"Mesh_LED_Strip_{idx+1}")
        bm_l.to_mesh(mesh_l)
        bm_l.free()
        
        obj_l = bpy.data.objects.new(f"LED_Strip_{idx+1}", mesh_l)
        col_lights.objects.link(obj_l)
        obj_l.data.materials.append(mat_led)
        
        # Soft point/area fill
        area_light = bpy.data.lights.new(name=f"Area_LED_{idx+1}", type='AREA')
        area_light.shape = 'RECTANGLE'
        area_light.size = 0.16
        area_light.size_y = (ly_end - ly_start)
        area_light.energy = 35.0 # realistic calibrated lux
        area_light.color = (0.96, 0.98, 1.0)
        
        obj_al = bpy.data.objects.new(name=f"Area_Light_Obj_{idx+1}", object_data=area_light)
        obj_al.location = ((lx1+lx2)*0.5, (ly_start+ly_end)*0.5, (lz1+lz2)*0.5 - 0.03)
        obj_al.rotation_euler = (0.0, math.radians(15.0), 0.0)
        col_lights.objects.link(obj_al)

    # -------------------------------------------------------------
    # 7. AFT BULKHEAD & DOORWAY
    # -------------------------------------------------------------
    bm_bulk = bmesh.new()
    bulk_pts = [
        (-1.81, 0.00),
        (-2.30, 0.65),
        (-2.45, 0.65),
        (-3.20, 2.75),
        (-2.40, 3.05),
        (-1.60, 3.28),
        (-0.80, 3.40),
        ( 0.00, 3.42),
        ( 0.62, 3.30),
        ( 0.88, 3.25),
        ( 1.20, 2.95),
        ( 1.48, 2.65),
        ( 1.55, 2.30),
        ( 1.55, 0.35),
        ( 1.61, 0.00),
    ]
    verts_bulk = [bm_bulk.verts.new((px, 9.8, pz)) for px, pz in bulk_pts]
    v_c = bm_bulk.verts.new((0.0, 9.8, 1.6))
    for i in range(len(verts_bulk) - 1):
        bm_bulk.faces.new([verts_bulk[i], verts_bulk[i+1], v_c])
    bm_bulk.faces.new([verts_bulk[-1], verts_bulk[0], v_c])
    
    mesh_bulk = bpy.data.meshes.new("Mesh_Aft_Bulkhead")
    bm_bulk.to_mesh(mesh_bulk)
    bm_bulk.free()
    
    obj_bulk = bpy.data.objects.new("Aft_Bulkhead", mesh_bulk)
    col_arch.objects.link(obj_bulk)
    obj_bulk.data.materials.append(mat_pvdf)
    
    # Door panel at Y = 9.75m
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 9.74, 1.35))
    door = bpy.context.active_object
    door.name = "Bulkhead_Door"
    door.scale = (1.40, 0.05, 2.30)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(door)
    bpy.context.scene.collection.objects.unlink(door)
    door.data.materials.append(mat_pvdf)
    
    # Viewport Collar
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32,
        radius=0.28,
        depth=0.06,
        location=(0.0, 9.70, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    vp_ring = bpy.context.active_object
    vp_ring.name = "Viewport_Rim"
    col_arch.objects.link(vp_ring)
    bpy.context.scene.collection.objects.unlink(vp_ring)
    vp_ring.data.materials.append(mat_titanium)
    
    # Viewport Glass
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32,
        radius=0.23,
        depth=0.03,
        location=(0.0, 9.71, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    vp_glass = bpy.context.active_object
    vp_glass.name = "Viewport_Glass"
    col_arch.objects.link(vp_glass)
    bpy.context.scene.collection.objects.unlink(vp_glass)
    vp_glass.data.materials.append(mat_glass)

    # -------------------------------------------------------------
    # 8. PLANET EARTH & CELESTIAL ENVIRONMENT
    # -------------------------------------------------------------
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=128,
        ring_count=64,
        radius=50.0,
        location=(-46.0, 11.0, -38.0)
    )
    earth = bpy.context.active_object
    earth.name = "Planet_Earth"
    col_space.objects.link(earth)
    bpy.context.scene.collection.objects.unlink(earth)
    earth.data.materials.append(mat_earth)
    for poly in earth.data.polygons:
        poly.use_smooth = True
        
    earth.rotation_euler = (math.radians(16.0), math.radians(-10.0), math.radians(125.0))
    
    # Direct Sun Key Light
    sun_data = bpy.data.lights.new(name="Sun_Key", type='SUN')
    sun_data.energy = 5.0
    sun_data.color = (1.0, 0.98, 0.95)
    sun_data.angle = math.radians(0.53)
    
    sun_obj = bpy.data.objects.new(name="Sun_Key_Obj", object_data=sun_data)
    sun_obj.rotation_euler = (math.radians(-22.0), math.radians(40.0), math.radians(-60.0))
    col_space.objects.link(sun_obj)
    
    # Soft 470nm Cyan Planetary Fill into windows
    fill_data = bpy.data.lights.new(name="Earthshine_Fill", type='AREA')
    fill_data.shape = 'RECTANGLE'
    fill_data.size = 2.5
    fill_data.size_y = 16.0
    fill_data.color = (0.28, 0.68, 1.0)
    fill_data.energy = 45.0
    
    fill_obj = bpy.data.objects.new(name="Earthshine_Fill_Obj", object_data=fill_data)
    fill_obj.location = (-4.0, 0.0, 1.7)
    fill_obj.rotation_euler = (0.0, math.radians(-110.0), 0.0)
    col_lights.objects.link(fill_obj)

    # -------------------------------------------------------------
    # 9. CAMERA SETUP
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new(name="Observation_Camera")
    cam_data.lens = 18.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 20.25
    cam_data.clip_start = 0.1
    cam_data.clip_end = 300.0
    
    cam_obj = bpy.data.objects.new(name="Camera_Concourse", object_data=cam_data)
    # Position: X = +0.32, Y = -8.20, Z = +1.35
    cam_obj.location = (0.32, -8.20, 1.35)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, math.radians(-1.047))
    col_arch.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 10. RENDER & COLOR MANAGEMENT
    # -------------------------------------------------------------
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.render.threads_mode = 'AUTO'
    scene.cycles.samples = 24
    scene.cycles.preview_samples = 12
    scene.cycles.max_bounces = 6
    scene.cycles.diffuse_bounces = 3
    scene.cycles.glossy_bounces = 4
    scene.cycles.transmission_bounces = 4
    scene.cycles.transparent_max_bounces = 6
    scene.cycles.blur_glossy = 0.5
    scene.cycles.use_light_tree = False
    
    scene.render.resolution_x = 960
    scene.render.resolution_y = 540
    scene.render.resolution_percentage = 100
    
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.0
    
    world = bpy.data.worlds.new(name="Space_World")
    world.use_nodes = True
    bg = world.node_tree.nodes['Background']
    bg.inputs['Color'].default_value = (0.0002, 0.0004, 0.001, 1.0)
    bg.inputs['Strength'].default_value = 1.0
    scene.world = world
    
    # Save blend file
    blend_path = os.path.abspath("scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved {blend_path}")

if __name__ == "__main__":
    create_corridor_mesh()
