import bpy
import os
import time

def render_hypogeum_view():
    bpy.ops.wm.open_mainfile(filepath=os.path.abspath("scene.blend"))
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'
    scene.cycles.samples = 32
    scene.cycles.preview_samples = 16
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1280
    scene.render.resolution_percentage = 100
    
    out_path = os.path.abspath("hypogeum_v2_view.png")
    scene.render.filepath = out_path
    
    t0 = time.time()
    bpy.ops.render.render(write_still=True)
    t1 = time.time()
    print(f"Render completed in {t1 - t0:.2f}s -> {out_path}")

if __name__ == "__main__":
    render_hypogeum_view()
