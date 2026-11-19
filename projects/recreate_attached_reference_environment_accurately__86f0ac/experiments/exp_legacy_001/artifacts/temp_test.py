
import bpy
scene = bpy.context.scene
scene.render.engine = 'BLENDER_EEVEE'
scene.render.resolution_x = 960
scene.render.resolution_y = 640
scene.render.resolution_percentage = 100
scene.eevee.taa_render_samples = 4
scene.eevee.shadow_ray_count = 1
scene.eevee.shadow_step_count = 2
scene.eevee.volumetric_samples = 8
scene.eevee.volumetric_shadow_samples = 2
scene.eevee.gi_diffuse_bounces = 1
scene.render.filepath = r'C:/Users/91907/Desktop/o5 Shape/experiments/o5-shape-preview/projects/recreate_attached_reference_environment_accurately__86f0ac/test_eevee_fast.png'
bpy.ops.render.render(write_still=True)
