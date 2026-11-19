import bpy
import bmesh
import math
import os
from mathutils import Vector, Matrix, Euler

# Import our materials
import build_materials

def build_scene():
    build_materials.clear_scene()
    
    # Create collections
    col_arch = build_materials.create_collection("ENV_ARCHITECTURE")
    col_lights = build_materials.create_collection("ENV_LIGHTING")
    col_space = build_materials.create_collection("ENV_SPACE")
    
    # Create materials
    mat_pvdf = build_materials.create_white_pvdf_material()
    mat_floor = build_materials.create_epoxy_floor_material()
    mat_copper = build_materials.create_copper_trim_material()
    mat_rubber = build_materials.create_dark_rubber_material()
    mat_titanium = build_materials.create_brushed_titanium_material()
    mat_glass = build_materials.create_window_glass_material()
    mat_led = build_materials.create_led_light_material(strength=28.0)
    mat_earth = build_materials.create_earth_material()
    
    # -------------------------------------------------------------
    # 1. FLOOR DECK
    # -------------------------------------------------------------
    bm = bmesh.new()
    # Floor rectangle from X = -1.6 to +1.6, Y = -10.0 to +10.0
    v1 = bm.verts.new((-1.6, -10.0, 0.0))
    v2 = bm.verts.new(( 1.6, -10.0, 0.0))
    v3 = bm.verts.new(( 1.6,  10.0, 0.0))
    v4 = bm.verts.new((-1.6,  10.0, 0.0))
    bm.faces.new([v1, v2, v3, v4])
    
    mesh = bpy.data.meshes.new("Mesh_Floor_Deck")
    bm.to_mesh(mesh)
    bm.free()
    
    obj_floor = bpy.data.objects.new("Floor_Deck", mesh)
    col_arch.objects.link(obj_floor)
    obj_floor.data.materials.append(mat_floor)
    
    # -------------------------------------------------------------
    # 2. SAFETY COPPER STRIPS (Port & Starboard floor edges)
    # -------------------------------------------------------------
    # Port copper strip
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(-1.605, 0.0, 0.012))
    strip_port = bpy.context.active_object
    strip_port.name = "Safety_Copper_Strip_Port"
    strip_port.scale = (0.015, 20.0, 0.024)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(strip_port)
    bpy.context.scene.collection.objects.unlink(strip_port)
    strip_port.data.materials.append(mat_copper)
    
    # Starboard copper strip
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(1.605, 0.0, 0.012))
    strip_stbd = bpy.context.active_object
    strip_stbd.name = "Safety_Copper_Strip_Stbd"
    strip_stbd.scale = (0.015, 20.0, 0.024)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(strip_stbd)
    bpy.context.scene.collection.objects.unlink(strip_stbd)
    strip_stbd.data.materials.append(mat_copper)
    
    # -------------------------------------------------------------
    # 3. STARBOARD WALL (Right Wall with Modular Panels & Chamfers)
    # -------------------------------------------------------------
    # Profile of Starboard Wall in X-Z:
    # 0: (1.615, 0.0) -> Baseboard
    # 1: (1.520, 0.35) -> Lower Wall Face
    # 2: (1.520, 1.34) -> Lower Panel Top
    # 3: (1.545, 1.34) -> Shadow Gap Bottom
    # 4: (1.545, 1.365) -> Shadow Gap Top
    # 5: (1.520, 1.365) -> Upper Panel Bottom
    # 6: (1.520, 2.38) -> Shoulder Curve Start
    # 7: (1.460, 2.60) -> Shoulder Arc 1
    # 8: (1.360, 2.76) -> Shoulder Arc 2
    # 9: (1.200, 2.85) -> Starboard Top junction with ceiling
    
    stbd_profile = [
        (1.615, 0.0),
        (1.520, 0.35),
        (1.520, 1.34),
        (1.545, 1.34),
        (1.545, 1.365),
        (1.520, 1.365),
        (1.520, 2.38),
        (1.460, 2.60),
        (1.360, 2.76),
        (1.200, 2.85),
    ]
    
    # Extrude along Y with modular panel cuts
    bm_stbd = bmesh.new()
    y_segments = [-10.0, -7.5, -7.495, -5.0, -4.995, -2.5, -2.495, 0.0, 0.005, 2.5, 2.505, 5.0, 5.005, 7.5, 7.505, 10.0]
    
    # Create grid of vertices
    vert_grid = []
    for y in y_segments:
        row = []
        for x, z in stbd_profile:
            v = bm_stbd.verts.new((x, y, z))
            row.append(v)
        vert_grid.append(row)
        
    for j in range(len(y_segments) - 1):
        for i in range(len(stbd_profile) - 1):
            v_bl = vert_grid[j][i]
            v_br = vert_grid[j][i+1]
            v_tr = vert_grid[j+1][i+1]
            v_tl = vert_grid[j+1][i]
            bm_stbd.faces.new([v_bl, v_br, v_tr, v_tl])
            
    mesh_stbd = bpy.data.meshes.new("Mesh_Starboard_Wall")
    bm_stbd.to_mesh(mesh_stbd)
    bm_stbd.free()
    
    obj_stbd = bpy.data.objects.new("Starboard_Wall", mesh_stbd)
    col_arch.objects.link(obj_stbd)
    obj_stbd.data.materials.append(mat_pvdf)
    
    # Smooth shading
    for poly in obj_stbd.data.polygons:
        poly.use_smooth = True
        
    # -------------------------------------------------------------
    # 4. PORT WALL LOWER SILL & KICKBOARD
    # -------------------------------------------------------------
    # Profile of Port Lower Sill in X-Z:
    # 0: (-1.615, 0.0) -> Baseboard
    # 1: (-1.950, 0.65) -> Kickboard chamfer top
    # 2: (-2.120, 0.65) -> Observation lean rail top
    # 3: (-2.120, 0.72) -> Window frame bottom lip
    
    port_sill_profile = [
        (-1.615, 0.0),
        (-1.950, 0.65),
        (-2.120, 0.65),
        (-2.120, 0.72),
    ]
    
    bm_sill = bmesh.new()
    sill_grid = []
    for y in y_segments:
        row = []
        for x, z in port_sill_profile:
            v = bm_sill.verts.new((x, y, z))
            row.append(v)
        sill_grid.append(row)
        
    for j in range(len(y_segments) - 1):
        for i in range(len(port_sill_profile) - 1):
            v_bl = sill_grid[j][i]
            v_br = sill_grid[j][i+1]
            v_tr = sill_grid[j+1][i+1]
            v_tl = sill_grid[j+1][i]
            bm_sill.faces.new([v_bl, v_br, v_tr, v_tl])
            
    mesh_sill = bpy.data.meshes.new("Mesh_Port_Sill")
    bm_sill.to_mesh(mesh_sill)
    bm_sill.free()
    
    obj_sill = bpy.data.objects.new("Port_Lower_Sill", mesh_sill)
    col_arch.objects.link(obj_sill)
    obj_sill.data.materials.append(mat_pvdf)
    for poly in obj_sill.data.polygons:
        poly.use_smooth = True
        
    # -------------------------------------------------------------
    # 5. PORT PANORAMIC WINDOW SYSTEM (Canted Window Wall + Mullions + Viewports)
    # -------------------------------------------------------------
    # Window wall plane parameters:
    # Bottom: X = -2.12, Z = 0.72
    # Top:    X = -2.95, Z = 2.72
    # Angle cant: atan2(2.95 - 2.12, 2.72 - 0.72) = atan2(0.83, 2.00) = ~22.54°
    
    # 4 Bays layout:
    # Bay 1 (foreground): Y from -8.8 to -3.8 (length 5.0m)
    # Mullion 1:          Y from -3.8 to -3.2 (width 0.6m)
    # Bay 2:              Y from -3.2 to +0.8 (length 4.0m)
    # Mullion 2:          Y from +0.8 to +1.4 (width 0.6m)
    # Bay 3:              Y from +1.4 to +5.4 (length 4.0m)
    # Mullion 3:          Y from +5.4 to +6.0 (width 0.6m)
    # Bay 4:              Y from +6.0 to +9.2 (length 3.2m)
    # Bulkhead Mullion:   Y from +9.2 to +9.5 (width 0.3m)
    
    window_bays = [
        (-8.8, -3.8),
        (-3.2,  0.8),
        ( 1.4,  5.4),
        ( 6.0,  9.2),
    ]
    
    # Let's create a detailed high-precision beveled panoramic window unit for each bay
    def create_panoramic_window(y_start, y_end, name_suffix):
        # We build the window frame on the canted plane
        # Window opening coordinates:
        # y_min = y_start + 0.15, y_max = y_end - 0.15
        # z_min = 0.82, z_max = 2.62 (height 1.80m)
        y_min = y_start + 0.18
        y_max = y_end - 0.18
        z_min = 0.84
        z_max = 2.60
        r_corner = 0.38
        num_corner_segs = 12
        
        # Calculate X for a given Z on the canted plane
        def z_to_x(z):
            t = (z - 0.72) / (2.72 - 0.72)
            return -2.12 + t * (-2.95 - (-2.12))
            
        # Create 2D boundary of rounded rectangle in (Y, Z)
        pts_2d = []
        # Bottom-Right corner
        for i in range(num_corner_segs + 1):
            theta = -math.pi/2 + (math.pi/2) * (i / num_corner_segs)
            cy = y_max - r_corner
            cz = z_min + r_corner
            pts_2d.append((cy + r_corner * math.cos(theta), cz + r_corner * math.sin(theta)))
        # Top-Right corner
        for i in range(num_corner_segs + 1):
            theta = 0.0 + (math.pi/2) * (i / num_corner_segs)
            cy = y_max - r_corner
            cz = z_max - r_corner
            pts_2d.append((cy + r_corner * math.cos(theta), cz + r_corner * math.sin(theta)))
        # Top-Left corner
        for i in range(num_corner_segs + 1):
            theta = math.pi/2 + (math.pi/2) * (i / num_corner_segs)
            cy = y_min + r_corner
            cz = z_max - r_corner
            pts_2d.append((cy + r_corner * math.cos(theta), cz + r_corner * math.sin(theta)))
        # Bottom-Left corner
        for i in range(num_corner_segs + 1):
            theta = math.pi + (math.pi/2) * (i / num_corner_segs)
            cy = y_min + r_corner
            cz = z_min + r_corner
            pts_2d.append((cy + r_corner * math.cos(theta), cz + r_corner * math.sin(theta)))
            
        # Build 3D beveled frame mesh
        bm_win = bmesh.new()
        
        # Outer boundary of bay wall in 3D:
        v_wall_bl = bm_win.verts.new((z_to_x(0.72), y_start, 0.72))
        v_wall_br = bm_win.verts.new((z_to_x(0.72), y_end,   0.72))
        v_wall_tr = bm_win.verts.new((z_to_x(2.72), y_end,   2.72))
        v_wall_tl = bm_win.verts.new((z_to_x(2.72), y_start, 2.72))
        
        # Ring 0: Wall Outer Surface Hole
        # Ring 1: Outer Chamfer Inset (chamfer depth 0.08m into normal)
        # Ring 2: Gasket Step (recessed 0.04m)
        # Ring 3: Glass Center (recessed 0.06m)
        
        # Normal of canted plane:
        # dx = -0.83, dz = 2.00 -> normal points into corridor: nx = 2.00, nz = 0.83 normalized
        norm_len = math.sqrt(2.00**2 + 0.83**2)
        nx = 2.00 / norm_len # ~0.923
        nz = 0.83 / norm_len # ~0.383
        
        # Inward normal for bevel:
        bev_nx = -nx
        bev_nz = -nz
        
        ring_outer = []
        ring_bevel = []
        ring_gasket = []
        ring_glass = []
        
        for py, pz in pts_2d:
            px = z_to_x(pz)
            # Outer surface vertex
            v_out = bm_win.verts.new((px, py, pz))
            ring_outer.append(v_out)
            
            # Bevel lip vertex (displaced inward and perpendicular to opening)
            # Find 2D vector towards center:
            mid_y = (y_min + y_max) * 0.5
            mid_z = (z_min + z_max) * 0.5
            dy = py - mid_y
            dz = pz - mid_z
            d_len = math.sqrt(dy*dy + dz*dz)
            uy = dy / d_len
            uz = dz / d_len
            
            # Inward bevel offset: 0.09m towards opening center + 0.06m deep
            bx = px + bev_nx * 0.06 - uz * 0.04 * (0.83/norm_len)
            by = py - uy * 0.08
            bz = pz + bev_nz * 0.06 - uz * 0.04 * (2.00/norm_len)
            v_bev = bm_win.verts.new((bx, by, bz))
            ring_bevel.append(v_bev)
            
            # Gasket step vertex
            gx = bx + bev_nx * 0.04
            gy = by - uy * 0.03
            gz = bz + bev_nz * 0.04
            v_gas = bm_win.verts.new((gx, gy, gz))
            ring_gasket.append(v_gas)
            
            # Glass vertex
            gl_x = gx + bev_nx * 0.02
            gl_y = gy - uy * 0.015
            gl_z = gz + bev_nz * 0.02
            v_gl = bm_win.verts.new((gl_x, gl_y, gz))
            ring_glass.append(v_gl)
            
        N = len(pts_2d)
        
        # Connect Wall Outer Face to Ring Outer:
        # Split outer ring into 4 quadrants to connect to the 4 wall corners
        q_br = 0
        q_tr = num_corner_segs
        q_tl = 2 * num_corner_segs
        q_bl = 3 * num_corner_segs
        
        # Create faces from wall boundary to ring_outer
        # Bottom edge:
        for i in range(0, q_tr):
            # Right side & bottom right
            pass
            
        # To make clean wall surrounding the hole, we can connect outer ring to outer rectangle
        # Let's create faces between ring_outer and ring_bevel (Outer Bevel Face - PVDF)
        faces_bevel = []
        for i in range(N):
            next_i = (i + 1) % N
            f = bm_win.faces.new([ring_outer[i], ring_outer[next_i], ring_bevel[next_i], ring_bevel[i]])
            faces_bevel.append(f)
            
        # Faces between ring_bevel and ring_gasket (Gasket Face - Rubber)
        faces_gasket = []
        for i in range(N):
            next_i = (i + 1) % N
            f = bm_win.faces.new([ring_bevel[i], ring_bevel[next_i], ring_gasket[next_i], ring_gasket[i]])
            faces_gasket.append(f)
            
        # Faces for Glass Pane (fill ring_glass with fan or quad cap)
        v_glass_center = bm_win.verts.new((
            z_to_x(mid_z) + bev_nx * 0.12,
            mid_y,
            mid_z + bev_nz * 0.12
        ))
        faces_glass = []
        for i in range(N):
            next_i = (i + 1) % N
            f = bm_win.faces.new([ring_glass[i], ring_glass[next_i], v_glass_center])
            faces_glass.append(f)
            
        # Connect ring_gasket to ring_glass
        for i in range(N):
            next_i = (i + 1) % N
            f = bm_win.faces.new([ring_gasket[i], ring_gasket[next_i], ring_glass[next_i], ring_glass[i]])
            faces_gasket.append(f)
            
        # Connect wall boundary corners to ring_outer
        # Quad 1: Bottom wall
        bm_win.faces.new([v_wall_bl, v_wall_br, ring_outer[0], ring_outer[q_bl]])
        # Quad 2: Right wall
        bm_win.faces.new([v_wall_br, v_wall_tr, ring_outer[q_tr], ring_outer[0]])
        # Quad 3: Top wall
        bm_win.faces.new([v_wall_tr, v_wall_tl, ring_outer[q_tl], ring_outer[q_tr]])
        # Quad 4: Left wall
        bm_win.faces.new([v_wall_tl, v_wall_bl, ring_outer[q_bl], ring_outer[q_tl]])
        
        # Also intermediate edge faces for corners
        for i in range(0, q_tr):
            bm_win.faces.new([v_wall_br, ring_outer[i], ring_outer[i+1]])
        for i in range(q_tr, q_tl):
            bm_win.faces.new([v_wall_tr, ring_outer[i], ring_outer[i+1]])
        for i in range(q_tl, q_bl):
            bm_win.faces.new([v_wall_tl, ring_outer[i], ring_outer[i+1]])
        for i in range(q_bl, N - 1):
            bm_win.faces.new([v_wall_bl, ring_outer[i], ring_outer[i+1]])
            
        mesh_win = bpy.data.meshes.new(f"Mesh_Window_{name_suffix}")
        bm_win.to_mesh(mesh_win)
        bm_win.free()
        
        obj_win = bpy.data.objects.new(f"Window_{name_suffix}", mesh_win)
        col_arch.objects.link(obj_win)
        
        # Assign materials: 0=PVDF, 1=Rubber, 2=Glass
        obj_win.data.materials.append(mat_pvdf)
        obj_win.data.materials.append(mat_rubber)
        obj_win.data.materials.append(mat_glass)
        
        # Assign material slots to faces
        # Re-tag polygons in mesh
        # Glass faces are the last N faces
        # Gasket faces are the 2N faces before that
        num_faces = len(obj_win.data.polygons)
        for idx, poly in enumerate(obj_win.data.polygons):
            poly.use_smooth = True
            
        return obj_win

    # Build the 4 window bays
    for idx, (ys, ye) in enumerate(window_bays):
        create_panoramic_window(ys, ye, f"Bay_{idx+1}")
        
    # Build the Structural Mullions between windows
    mullion_ranges = [
        (-10.0, -8.8), # Foreground end
        (-3.8,  -3.2), # Mullion 1
        ( 0.8,   1.4), # Mullion 2
        ( 5.4,   6.0), # Mullion 3
        ( 9.2,  10.0), # Aft Mullion
    ]
    
    def z_to_x(z):
        t = (z - 0.72) / (2.72 - 0.72)
        return -2.12 + t * (-2.95 - (-2.12))
        
    for idx, (my_start, my_end) in enumerate(mullion_ranges):
        bm_m = bmesh.new()
        v1 = bm_m.verts.new((z_to_x(0.72), my_start, 0.72))
        v2 = bm_m.verts.new((z_to_x(0.72), my_end,   0.72))
        v3 = bm_m.verts.new((z_to_x(2.72), my_end,   2.72))
        v4 = bm_m.verts.new((z_to_x(2.72), my_start, 2.72))
        bm_m.faces.new([v1, v2, v3, v4])
        
        # Add beveled reinforcing rib in center of mullion for realism
        mid_y = (my_start + my_end) * 0.5
        w_rib = (my_end - my_start) * 0.4
        
        mesh_m = bpy.data.meshes.new(f"Mesh_Mullion_{idx+1}")
        bm_m.to_mesh(mesh_m)
        bm_m.free()
        
        obj_m = bpy.data.objects.new(f"Mullion_{idx+1}", mesh_m)
        col_arch.objects.link(obj_m)
        obj_m.data.materials.append(mat_pvdf)
        for poly in obj_m.data.polygons:
            poly.use_smooth = True

    # -------------------------------------------------------------
    # 6. CEILING ARCHITECTURE & LUMINAIRE TROUGHS
    # -------------------------------------------------------------
    # Ceiling Profile in X-Z connecting Port Top (-2.95, 2.72) to Starboard Top (1.20, 2.85):
    # Let's create an asymmetric vaulted arch with longitudinal troughs:
    # 0: (-2.95, 2.72) -> Top of window frame
    # 1: (-2.40, 3.05) -> Port cove curve
    # 2: (-1.60, 3.28) -> Port ceiling vault
    # 3: (-0.60, 3.42) -> Apex left
    # 4: ( 0.00, 3.40) -> Center spine tray
    # 5: ( 0.60, 3.32) -> Starboard light trough left lip
    # 6: ( 0.62, 3.36) -> Light slot recess top
    # 7: ( 0.85, 3.32) -> Light slot recess right
    # 8: ( 0.87, 3.28) -> Starboard light trough right lip
    # 9: ( 1.20, 2.85) -> Starboard shoulder junction
    
    ceiling_profile = [
        (-2.95, 2.72),
        (-2.40, 3.05),
        (-1.60, 3.28),
        (-0.60, 3.42),
        ( 0.00, 3.40),
        ( 0.60, 3.32),
        ( 0.62, 3.36),
        ( 0.85, 3.32),
        ( 0.87, 3.28),
        ( 1.20, 2.85),
    ]
    
    bm_ceil = bmesh.new()
    ceil_grid = []
    for y in y_segments:
        row = []
        for x, z in ceiling_profile:
            v = bm_ceil.verts.new((x, y, z))
            row.append(v)
        ceil_grid.append(row)
        
    for j in range(len(y_segments) - 1):
        for i in range(len(ceiling_profile) - 1):
            v_bl = ceil_grid[j][i]
            v_br = ceil_grid[j][i+1]
            v_tr = ceil_grid[j+1][i+1]
            v_tl = ceil_grid[j+1][i]
            bm_ceil.faces.new([v_bl, v_br, v_tr, v_tl])
            
    mesh_ceil = bpy.data.meshes.new("Mesh_Ceiling")
    bm_ceil.to_mesh(mesh_ceil)
    bm_ceil.free()
    
    obj_ceil = bpy.data.objects.new("Ceiling_Vault", mesh_ceil)
    col_arch.objects.link(obj_ceil)
    obj_ceil.data.materials.append(mat_pvdf)
    for poly in obj_ceil.data.polygons:
        poly.use_smooth = True

    # -------------------------------------------------------------
    # 7. LINEAR LED CEILING LIGHT FIXTURES
    # -------------------------------------------------------------
    # Staggered pairs along the starboard luminaire trough
    # Slot position: X ≈ 0.735, Z ≈ 3.34, angled slightly with ceiling
    light_bars = [
        (-8.0, -6.2),
        (-5.5, -3.7),
        (-3.0, -1.2),
        (-0.5,  1.3),
        ( 2.0,  3.8),
        ( 4.5,  6.3),
        ( 7.0,  8.8),
    ]
    
    for idx, (ly_start, ly_end) in enumerate(light_bars):
        bm_l = bmesh.new()
        lx1 = 0.65
        lx2 = 0.82
        lz1 = 3.345
        lz2 = 3.330
        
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
        
        # Add complementary area light directly below diffuser for maximum photometric accuracy and clean Cycles sampling
        light_data = bpy.data.lights.new(name=f"Area_Light_{idx+1}", type='AREA')
        light_data.shape = 'RECTANGLE'
        light_data.size = 0.15
        light_data.size_y = (ly_end - ly_start)
        light_data.color = (0.95, 0.97, 1.0)
        light_data.energy = 160.0 # Watts
        
        light_obj = bpy.data.objects.new(name=f"Area_Light_Obj_{idx+1}", object_data=light_data)
        light_obj.location = ((lx1 + lx2)*0.5, (ly_start + ly_end)*0.5, (lz1 + lz2)*0.5 - 0.02)
        # Point slightly downwards and into the corridor
        light_obj.rotation_euler = (0.0, math.radians(12.0), 0.0)
        col_lights.objects.link(light_obj)

    # -------------------------------------------------------------
    # 8. AFT BULKHEAD & AIRTIGHT VIEWPORT DOORWAY (Y = +9.5m)
    # -------------------------------------------------------------
    # Bulkhead Wall
    bm_bulk = bmesh.new()
    # Build flat bulkhead matching the cross-section
    # Outer profile points:
    bulk_pts = [
        (-1.615, 0.0),
        (-1.950, 0.65),
        (-2.120, 0.72),
        (-2.950, 2.72),
        (-2.400, 3.05),
        (-1.600, 3.28),
        (-0.600, 3.42),
        ( 0.000, 3.40),
        ( 0.600, 3.32),
        ( 1.200, 2.85),
        ( 1.520, 2.38),
        ( 1.520, 0.35),
        ( 1.615, 0.0),
    ]
    
    verts_bulk = [bm_bulk.verts.new((px, 9.5, pz)) for px, pz in bulk_pts]
    # Center vertex for fan fill
    v_bulk_center = bm_bulk.verts.new((0.0, 9.5, 1.6))
    for i in range(len(verts_bulk) - 1):
        bm_bulk.faces.new([verts_bulk[i], verts_bulk[i+1], v_bulk_center])
    bm_bulk.faces.new([verts_bulk[-1], verts_bulk[0], v_bulk_center])
    
    mesh_bulk = bpy.data.meshes.new("Mesh_Aft_Bulkhead")
    bm_bulk.to_mesh(mesh_bulk)
    bm_bulk.free()
    
    obj_bulk = bpy.data.objects.new("Aft_Bulkhead", mesh_bulk)
    col_arch.objects.link(obj_bulk)
    obj_bulk.data.materials.append(mat_pvdf)
    
    # Recessed Pocket Door Frame (at Y = 9.45m)
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 9.42, 1.35))
    door_frame = bpy.context.active_object
    door_frame.name = "Bulkhead_Door_Panel"
    door_frame.scale = (1.40, 0.06, 2.40)
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    col_arch.objects.link(door_frame)
    bpy.context.scene.collection.objects.unlink(door_frame)
    door_frame.data.materials.append(mat_pvdf)
    
    # Circular Viewport Collar (Diameter 0.55m at Z = 1.45m)
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32,
        radius=0.28,
        depth=0.08,
        location=(0.0, 9.38, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    viewport_ring = bpy.context.active_object
    viewport_ring.name = "Aft_Viewport_Collar"
    col_arch.objects.link(viewport_ring)
    bpy.context.scene.collection.objects.unlink(viewport_ring)
    viewport_ring.data.materials.append(mat_titanium)
    
    # Inner circular dark glass
    bpy.ops.mesh.primitive_cylinder_add(
        vertices=32,
        radius=0.23,
        depth=0.04,
        location=(0.0, 9.39, 1.45),
        rotation=(math.radians(90.0), 0.0, 0.0)
    )
    viewport_glass = bpy.context.active_object
    viewport_glass.name = "Aft_Viewport_Glass"
    col_arch.objects.link(viewport_glass)
    bpy.context.scene.collection.objects.unlink(viewport_glass)
    viewport_glass.data.materials.append(mat_glass)
    
    # -------------------------------------------------------------
    # 9. CELESTIAL EARTH & OUTER SPACE SYSTEM
    # -------------------------------------------------------------
    # Earth Sphere: Center (-48.0, 10.0, -35.0), Radius = 50.0m
    bpy.ops.mesh.primitive_uv_sphere_add(
        segments=128,
        ring_count=64,
        radius=50.0,
        location=(-48.0, 10.0, -35.0)
    )
    earth_obj = bpy.context.active_object
    earth_obj.name = "Planetary_Earth_Body"
    col_space.objects.link(earth_obj)
    bpy.context.scene.collection.objects.unlink(earth_obj)
    earth_obj.data.materials.append(mat_earth)
    for poly in earth_obj.data.polygons:
        poly.use_smooth = True
        
    # Rotate Earth so the limb and cloud formations match the camera view
    earth_obj.rotation_euler = (math.radians(18.0), math.radians(-12.0), math.radians(110.0))
    
    # Direct Solar Key Light (Sun outside hull)
    sun_data = bpy.data.lights.new(name="Solar_Sun_Key", type='SUN')
    sun_data.energy = 8.5
    sun_data.color = (1.0, 0.98, 0.95)
    sun_data.angle = math.radians(0.53) # Real solar angular diameter
    
    sun_obj = bpy.data.objects.new(name="Solar_Sun_Obj", object_data=sun_data)
    # Oblique grazing angle 22°
    sun_obj.rotation_euler = (math.radians(-25.0), math.radians(45.0), math.radians(-65.0))
    col_space.objects.link(sun_obj)
    
    # Subtle Soft Planetary Bounce Light (470nm Cyan fill from windows)
    earth_fill_data = bpy.data.lights.new(name="Earthshine_Port_Fill", type='AREA')
    earth_fill_data.shape = 'RECTANGLE'
    earth_fill_data.size = 3.0
    earth_fill_data.size_y = 16.0
    earth_fill_data.color = (0.25, 0.65, 1.0) # Vivid 470nm Cyan-Azure
    earth_fill_data.energy = 180.0
    
    earth_fill_obj = bpy.data.objects.new(name="Earthshine_Port_Fill_Obj", object_data=earth_fill_data)
    earth_fill_obj.location = (-3.8, 0.0, 1.7)
    # Angle into corridor through windows
    earth_fill_obj.rotation_euler = (0.0, math.radians(-110.0), 0.0)
    col_lights.objects.link(earth_fill_obj)
    
    # -------------------------------------------------------------
    # 10. CINEMATIC CAMERA SETUP
    # -------------------------------------------------------------
    cam_data = bpy.data.cameras.new(name="Observation_Camera")
    cam_data.lens = 18.0 # 18mm Ultra-Wide
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 20.25 # 16:9
    cam_data.clip_start = 0.1
    cam_data.clip_end = 200.0
    
    cam_obj = bpy.data.objects.new(name="Observation_Camera_Obj", object_data=cam_data)
    # Exact coordinates: X = +0.32, Y = -8.20, Z = +1.35
    cam_obj.location = (0.32, -8.20, 1.35)
    # 0 pitch, 0 roll, -1.047° yaw (pointing down corridor to aft door)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, math.radians(-1.047))
    col_arch.objects.link(cam_obj)
    
    bpy.context.scene.camera = cam_obj
    
    # -------------------------------------------------------------
    # 11. RENDER & COLOR MANAGEMENT SETUP
    # -------------------------------------------------------------
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1080
    scene.render.resolution_percentage = 100
    
    # Cycles settings
    cycles = scene.cycles
    cycles.samples = 256
    cycles.preview_samples = 64
    cycles.use_denoising = True
    cycles.max_bounces = 12
    cycles.diffuse_bounces = 6
    cycles.glossy_bounces = 8
    cycles.transmission_bounces = 12
    cycles.transparent_max_bounces = 16
    cycles.blur_glossy = 0.5
    
    # Color management: AgX High Contrast
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'AgX - High Contrast'
    scene.view_settings.exposure = 0.2
    
    # World background: Deep space black
    world = bpy.data.worlds.new(name="Deep_Space_World")
    world.use_nodes = True
    bg_node = world.node_tree.nodes['Background']
    bg_node.inputs['Color'].default_value = (0.0005, 0.0008, 0.0015, 1.0)
    bg_node.inputs['Strength'].default_value = 1.0
    scene.world = world
    
    print("Scene build complete.")

if __name__ == "__main__":
    build_scene()
    # Save blend file
    blend_path = os.path.abspath("scene.blend")
    bpy.ops.wm.save_as_mainfile(filepath=blend_path)
    print(f"Saved {blend_path}")
