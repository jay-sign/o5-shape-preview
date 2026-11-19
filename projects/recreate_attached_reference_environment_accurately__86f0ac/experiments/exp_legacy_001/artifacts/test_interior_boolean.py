import bpy
import bmesh
import math
import os
from mathutils import Vector, Euler

def test_interior():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'BLENDER_WORKBENCH'
    scene.display.shading.light = 'MATCAP'
    scene.display.shading.studio_light = 'clay_warm.exr'
    scene.display.shading.show_cavity = True
    scene.display.shading.cavity_type = 'BOTH'
    scene.render.resolution_x = 1280
    scene.render.resolution_y = 853

    # Camera setup: 28mm lens at (0.0, -3.2, 1.2), looking slightly up at portals
    cam_data = bpy.data.cameras.new("CAM_Test")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_obj = bpy.data.objects.new("CAM_Test", cam_data)
    cam_obj.location = Vector((0.0, -3.2, 1.18))
    cam_obj.rotation_euler = Euler((math.radians(86.5), math.radians(0.0), math.radians(0.0)), 'XYZ')
    bpy.context.scene.collection.objects.link(cam_obj)
    scene.camera = cam_obj

    # Create solid rock mass
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(0.0, 1.5, 1.5))
    rock_mass = bpy.context.active_object
    rock_mass.name = "Rock_Mass"
    rock_mass.scale = (16.0, 16.0, 6.0)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    # Function to create properly winded convex/arched cutters
    def make_arch_box(name, width, height, y_start, y_end, center_x_start, center_x_end,
                      floor_z=-0.4, wall_ratio=0.55, segments=16, steps=8, top_extra_w=0.0):
        bm = bmesh.new()
        hw = width / 2.0
        h_wall = height * wall_ratio
        h_arch = height - h_wall
        
        # CCW profile: bottom-right -> top-right -> arch -> top-left -> bottom-left
        profile = [Vector((hw, 0, floor_z)), Vector((hw, 0, h_wall))]
        for i in range(segments + 1):
            ang = (i / segments) * math.pi
            px = (hw + top_extra_w) * math.cos(ang)
            pz = h_wall + h_arch * math.sin(ang)
            profile.append(Vector((px, 0, pz)))
        profile.append(Vector((-hw, 0, h_wall)))
        profile.append(Vector((-hw, 0, floor_z)))
        
        ring_verts = []
        for s in range(steps + 1):
            t = s / steps
            y = y_start + t * (y_end - y_start)
            cx = center_x_start + t * (center_x_end - center_x_start)
            verts = [bm.verts.new((p.x + cx, y, p.z)) for p in profile]
            ring_verts.append(verts)
            
        for s in range(steps):
            r1 = ring_verts[s]
            r2 = ring_verts[s + 1]
            n = len(profile)
            for i in range(n - 1):
                bm.faces.new((r1[i], r2[i], r2[i+1], r1[i+1]))
            bm.faces.new((r1[-1], r2[-1], r2[0], r1[0]))
            
        bm.faces.new(ring_verts[0])
        bm.faces.new(list(reversed(ring_verts[-1])))
        
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        obj = bpy.data.objects.new(name, mesh)
        bpy.context.scene.collection.objects.link(obj)
        return obj

    # Main Hall: from Y = -5.5 to Y = 0.0!
    hall = make_arch_box("Hall", 7.8, 3.3, -5.5, 0.0, 0.0, 0.0)
    
    # Portal A (Left): starts at Y = -0.1 (overlapping hall slightly to punch through!), goes to Y = 4.0
    portal_a = make_arch_box("Portal_A", 1.25, 2.25, -0.1, 4.0, -2.15, -2.45)
    portal_a_inner = make_arch_box("Portal_A_Inner", 1.15, 2.15, 3.8, 7.5, -2.45, -2.85)

    # Portal B (Center): starts at Y = -0.1, goes to Y = 2.8
    portal_b = make_arch_box("Portal_B", 1.38, 2.45, -0.1, 2.8, 0.15, 0.15)
    portal_b_inner = make_arch_box("Portal_B_Inner", 2.10, 2.55, 2.6, 6.5, 0.18, 0.20)

    # Portal C (Right): starts at Y = -0.1, goes to Y = 2.8
    portal_c1 = make_arch_box("Portal_C1", 1.58, 2.55, -0.1, 2.8, 2.45, 2.75)
    portal_c2 = make_arch_box("Portal_C2", 1.42, 2.40, 2.6, 5.0, 2.75, 3.35)
    portal_c3 = make_arch_box("Portal_C3", 1.45, 2.30, 4.8, 8.5, 3.35, 4.20)

    # Wall Niches & Foreground Right Stepped Cutouts
    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.15, 1.8, 1.15))
    niche_c = bpy.context.active_object
    niche_c.scale = (0.45, 0.55, 0.45)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    bpy.ops.mesh.primitive_cube_add(size=1.0, location=(3.6, -1.0, 1.4))
    right_alcove = bpy.context.active_object
    right_alcove.scale = (2.0, 2.8, 2.6)
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)

    cutters = [hall, portal_a, portal_a_inner, portal_b, portal_b_inner, portal_c1, portal_c2, portal_c3, niche_c, right_alcove]

    for i, (sz, sx, sy) in enumerate([(0.22, 2.95, -0.8), (0.44, 3.25, -0.8), (0.66, 3.55, -0.8)]):
        bpy.ops.mesh.primitive_cube_add(size=1.0, location=(sx, sy, sz))
        step_cutter = bpy.context.active_object
        step_cutter.scale = (0.7, 1.2, 0.3)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        cutters.append(step_cutter)

    # Boolean difference
    bpy.context.view_layer.objects.active = rock_mass
    for c in cutters:
        mod = rock_mass.modifiers.new("Bool", 'BOOLEAN')
        mod.operation = 'DIFFERENCE'
        mod.object = c
        mod.solver = 'EXACT'
        bpy.ops.object.modifier_apply(modifier="Bool")
        bpy.data.objects.remove(c)

    # Voxel remesh + Smooth
    mod_remesh = rock_mass.modifiers.new("Remesh", 'REMESH')
    mod_remesh.mode = 'VOXEL'
    mod_remesh.voxel_size = 0.05
    mod_remesh.adaptivity = 0.0
    bpy.ops.object.modifier_apply(modifier="Remesh")

    mod_smooth = rock_mass.modifiers.new("Smooth", 'SMOOTH')
    mod_smooth.factor = 0.6
    mod_smooth.iterations = 3
    bpy.ops.object.modifier_apply(modifier="Smooth")

    rock_mass.data.polygons.foreach_set("use_smooth", [True] * len(rock_mass.data.polygons))
    rock_mass.data.update()

    # Tirhaz Millstone
    bm_stone = bmesh.new()
    segments = 36
    r_outer = 0.68
    r_inner = 0.13
    half_th = 0.17
    front_outer, front_inner, back_outer, back_inner = [], [], [], []
    for i in range(segments):
        ang = (i / segments) * 2.0 * math.pi
        ca, sa = math.cos(ang), math.sin(ang)
        jit = 0.012 * math.sin(ang * 6.0) + 0.006 * math.cos(ang * 11.0)
        ro = r_outer + jit
        ri = r_inner + 0.010 * (math.cos(ang * 4.0))
        front_outer.append(bm_stone.verts.new((ro * ca, ro * sa, half_th)))
        front_inner.append(bm_stone.verts.new((ri * ca, ri * sa, half_th)))
        back_outer.append(bm_stone.verts.new((ro * ca, ro * sa, -half_th)))
        back_inner.append(bm_stone.verts.new((ri * ca, ri * sa, -half_th)))
    for i in range(segments):
        i_next = (i + 1) % segments
        bm_stone.faces.new((front_outer[i], front_outer[i_next], front_inner[i_next], front_inner[i]))
        bm_stone.faces.new((back_inner[i], back_inner[i_next], back_outer[i_next], back_outer[i]))
        bm_stone.faces.new((front_outer[i], back_outer[i], back_outer[i_next], front_outer[i_next]))
        bm_stone.faces.new((front_inner[i], front_inner[i_next], back_inner[i_next], back_inner[i]))
    bmesh.ops.recalc_face_normals(bm_stone, faces=bm_stone.faces)
    mesh_stone = bpy.data.meshes.new("GEO_Tirhaz_Millstone")
    bm_stone.to_mesh(mesh_stone)
    bm_stone.free()
    millstone = bpy.data.objects.new("GEO_Tirhaz_Millstone", mesh_stone)
    bpy.context.scene.collection.objects.link(millstone)
    millstone.location = Vector((-1.35, -0.4, 0.68))
    millstone.rotation_euler = Euler((math.radians(85.5), math.radians(-3.5), math.radians(24.0)), 'XYZ')

    render_path = os.path.abspath("workbench_interior.png")
    scene.render.filepath = render_path
    bpy.ops.render.render(write_still=True)
    print(f"Workbench interior render saved to {render_path}")

if __name__ == "__main__":
    test_interior()
