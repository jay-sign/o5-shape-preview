
import bpy
import math
import random
import time
import os

print("--- BUILDING MASTER PING PONG BLAST SIMULATION ---")
bpy.ops.wm.open_mainfile(filepath="scene.blend")

# 1. CAMERA FRAMING: Single fixed viewpoint outside framing all 3 tunnels and foreground
cam = bpy.data.objects.get("CAM_Main_Viewpoint")
cam.location = (0.05, -5.35, 1.25)
cam.rotation_euler = (math.radians(85.8), 0.0, math.radians(0.8))
cam.data.lens = 23.5

# 2. TUNNEL LIGHTING: Warm golden illumination in left tunnel so packed balls pop vibrantly
ldata = bpy.data.lights.new("LGT_LeftTunnel_BallsGlow", 'POINT')
ldata.color = (1.0, 0.92, 0.84)
ldata.energy = 160.0
ldata.shadow_soft_size = 0.8
lobj = bpy.data.objects.new("LGT_LeftTunnel_BallsGlow", ldata)
lobj.location = (-2.6, 0.8, 1.4)
bpy.context.scene.collection.objects.link(lobj)

ldata_back = bpy.data.lights.new("LGT_LeftTunnel_BackGlow", 'POINT')
ldata_back.color = (1.0, 0.75, 0.45)
ldata_back.energy = 120.0
ldata_back.shadow_soft_size = 0.8
lobj_back = bpy.data.objects.new("LGT_LeftTunnel_BackGlow", ldata_back)
lobj_back.location = (-2.5, 2.5, 0.8)
bpy.context.scene.collection.objects.link(lobj_back)

# 3. VIBRANT MULTI-COLOR MATERIALS FOR PING PONG BALLS
colors = [
    ("Mat_HotPink", (1.0, 0.06, 0.52, 1.0)),      # Neon Hot Pink
    ("Mat_Magenta", (0.95, 0.04, 0.88, 1.0)),     # Vivid Magenta
    ("Mat_Coral", (1.0, 0.35, 0.45, 1.0)),        # Coral Pink
    ("Mat_PeachPink", (1.0, 0.48, 0.62, 1.0)),    # Peach / Candy Pink
    ("Mat_Cyan", (0.05, 0.85, 1.0, 1.0)),         # Electric Cyan
    ("Mat_GoldenYellow", (1.0, 0.88, 0.05, 1.0)), # Bright Golden Yellow
    ("Mat_NeonLime", (0.35, 1.0, 0.12, 1.0)),     # Neon Lime
    ("Mat_White", (0.96, 0.96, 0.96, 1.0)),       # Clean Ping Pong White
    ("Mat_Orange", (1.0, 0.45, 0.02, 1.0)),       # Neon Orange
    ("Mat_Violet", (0.65, 0.12, 0.95, 1.0)),      # Electric Violet
]

materials = []
for mname, rgba in colors:
    mat = bpy.data.materials.new(name=mname)
    mat.use_nodes = True
    bsdf = mat.node_tree.nodes.get("Principled BSDF")
    if bsdf:
        bsdf.inputs['Base Color'].default_value = rgba
        bsdf.inputs['Roughness'].default_value = 0.22
        bsdf.inputs['Specular IOR Level'].default_value = 0.65
    materials.append(mat)

col_balls = bpy.data.collections.new("PingPongBalls")
bpy.context.scene.collection.children.link(col_balls)

# 4. BASE SPHERE WITH SMOOTH SHADING
r = 0.075
spacing = 0.165
bpy.ops.mesh.primitive_uv_sphere_add(radius=r, segments=14, ring_count=10, location=(0,0,-10))
base_sp = bpy.context.active_object
base_sp.name = "BaseSphere"
base_sp.hide_render = True
for poly in base_sp.data.polygons:
    poly.use_smooth = True

# 5. PACK BALLS INTO THE LEFT TUNNEL ARCHWAY
random.seed(1337)
ball_positions = []
# Arch bounds: center at -2.68, half-width 0.85, floor at -0.38
for iz in range(9):
    z = -0.26 + iz * (spacing * 0.85)
    for ix in range(9):
        offset_x = (iz % 2) * 0.04
        x = -3.45 + ix * (spacing * 0.95) + offset_x
        dx = (x - (-2.65)) / 0.85
        arch_max_z = -0.30 + 1.72 * max(0.0, 1.0 - (dx**2))
        if z > arch_max_z:
            continue
            
        for iy in range(6):
            offset_y = (iz % 2) * 0.03 + (ix % 2) * 0.03
            y = -0.05 + iy * (spacing * 1.05) + offset_y
            
            # Avoid millstone collision at front-right
            dist_mill = math.sqrt((x - (-0.95))**2 + (y - (-0.45))**2)
            if dist_mill < 0.72 and z < 0.75:
                continue
                
            ball_positions.append((x, y, z))

print(f"Total packed balls in left archway: {len(ball_positions)}")

# 6. DISCRETE 3D BALLISTIC PHYSICS SIMULATION
total_frames = 96
fps = 24.0
dt = 1.0 / fps
g = -9.81
floor_z = -0.38 + r

# Keyframe points
key_frames = [1, 10, 14, 15, 16, 17, 19, 21, 24, 27, 31, 36, 42, 49, 57, 66, 76, 86, 96]

spheres = []
t0 = time.time()
for idx, start_pos in enumerate(ball_positions):
    sp = base_sp.copy()
    sp.data = base_sp.data.copy()
    sp.name = f"PingPong_{idx:03d}"
    sp.location = start_pos
    sp.hide_render = False
    
    mat = random.choice(materials)
    sp.data.materials.clear()
    sp.data.materials.append(mat)
    col_balls.objects.link(sp)
    spheres.append(sp)
    
    # Physics rollout
    pos = list(start_pos)
    
    # Blast onset: wave sweeps from front (frame 15) to back (frame 18)
    iy_rank = int((start_pos[1] - (-0.05)) / spacing)
    blast_frame = 15 + min(3, iy_rank // 2)
    
    # Blast velocities:
    # Forward velocity (-Y): -2.6 to -5.6 m/s
    vy = -random.uniform(2.6, 5.6)
    
    # Lateral velocity (+X spread across towards center & right tunnels):
    # Some bounce left towards -4.0, majority sweep across -1.0, 0.0, +1.5, +3.5!
    rand_choice = random.random()
    if rand_choice < 0.25:
        vx = random.uniform(-1.5, 0.2)   # left wall ricochet
    elif rand_choice < 0.65:
        vx = random.uniform(0.5, 2.4)    # central hearth flow
    else:
        vx = random.uniform(2.2, 4.2)    # right gallery surge
        
    # Upward fountain arc (+Z): +1.0 to +3.6 m/s
    vz = random.uniform(1.2, 3.5)
    vel = [vx, vy, vz]
    
    restitution = random.uniform(0.85, 0.90)
    friction = 0.90
    
    frame_coords = {}
    for f in range(1, total_frames + 1):
        if f < blast_frame:
            frame_coords[f] = tuple(pos)
        else:
            # Gravity
            vel[2] += g * dt
            pos[0] += vel[0] * dt
            pos[1] += vel[1] * dt
            pos[2] += vel[2] * dt
            
            # Floor bounce
            if pos[2] <= floor_z:
                pos[2] = floor_z
                vel[2] = -vel[2] * restitution
                vel[0] *= friction
                vel[1] *= friction
                if abs(vel[2]) < 0.15:
                    vel[2] = 0.0
                    
            # Millstone obstacle bounce (r=0.72 at x=-0.95, y=-0.45)
            dx_m = pos[0] - (-0.95)
            dy_m = pos[1] - (-0.45)
            dist_m = math.sqrt(dx_m**2 + dy_m**2)
            if dist_m < (0.72 + r) and pos[2] < 1.05:
                nx = dx_m / (dist_m + 1e-6)
                ny = dy_m / (dist_m + 1e-6)
                v_dot_n = vel[0] * nx + vel[1] * ny
                if v_dot_n < 0:
                    vel[0] -= 1.8 * v_dot_n * nx
                    vel[1] -= 1.8 * v_dot_n * ny
                    pos[0] = -0.95 + nx * (0.72 + r + 0.01)
                    pos[1] = -0.45 + ny * (0.72 + r + 0.01)
                    
            # Foreground camera boundary (at y = -4.95)
            if pos[1] <= -4.95:
                pos[1] = -4.95
                vel[1] = -vel[1] * 0.55
                vel[0] *= 0.85
                
            # Left & Right cave walls
            if pos[0] <= -4.8:
                pos[0] = -4.8
                vel[0] = -vel[0] * 0.55
            if pos[0] >= 4.5:
                pos[0] = 4.5
                vel[0] = -vel[0] * 0.55
                
            frame_coords[f] = tuple(pos)
            
    # Apply keyframes
    for kf in key_frames:
        sp.location = frame_coords[kf]
        sp.keyframe_insert(data_path="location", frame=kf)

print(f"Keyframed {len(spheres)} balls in {time.time() - t0:.2f}s!")

# 7. RENDER SETTINGS: Clean EEVEE at 800x533
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 800
scene.render.resolution_y = 533
scene.eevee.taa_render_samples = 6
scene.frame_start = 1
scene.frame_end = total_frames

bpy.ops.wm.save_as_mainfile(filepath=os.path.abspath("master_simulation.blend"))
print("Saved master_simulation.blend successfully!")
