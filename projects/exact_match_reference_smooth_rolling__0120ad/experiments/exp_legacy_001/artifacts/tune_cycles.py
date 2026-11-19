import bpy
import time

print("Testing render speed with optimized settings...")
t0 = time.time()

# Let's inspect test_fast_scene with 400 density and 16 samples
scene = bpy.context.scene
scene.render.engine = 'CYCLES'
scene.cycles.samples = 16
scene.cycles.max_bounces = 4
scene.cycles.diffuse_bounces = 3
scene.cycles.glossy_bounces = 3
scene.cycles.transparent_max_bounces = 3
scene.cycles.transmission_bounces = 3

print("Cycles settings tuned.")
