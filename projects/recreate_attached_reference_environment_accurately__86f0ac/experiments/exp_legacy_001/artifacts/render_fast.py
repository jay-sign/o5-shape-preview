import bpy
import os
import time

def render_optimized(out_name="preview_fast.png", res_x=1280, res_y=853, samples=16):
    blend_path = os.path.abspath("scene.blend")
    bpy.ops.wm.open_mainfile(filepath=blend_path)
    
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = samples
    scene.cycles.preview_samples = 8
    scene.cycles.use_adaptive_sampling = True
    scene.cycles.adaptive_threshold = 0.04
    scene.cycles.use_denoising = True
    scene.cycles.denoiser = 'OPENIMAGEDENOISE'
    scene.cycles.max_bounces = 3
    scene.cycles.diffuse_bounces = 2
    scene.cycles.glossy_bounces = 1
    scene.cycles.volume_bounces = 0
    scene.cycles.transparent_max_bounces = 3
    
    scene.render.resolution_x = res_x
    scene.render.resolution_y = res_y
    scene.render.resolution_percentage = 100
    
    out_path = os.path.abspath(out_name)
    scene.render.filepath = out_path
    
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    t1 = time.time()
    print(f"Render completed in {t1 - t0:.2f}s -> {out_path}")

if __name__ == "__main__":
    render_optimized()
