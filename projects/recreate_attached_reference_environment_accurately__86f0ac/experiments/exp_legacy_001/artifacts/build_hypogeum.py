import bpy
import bmesh
import math
from mathutils import Vector, Euler, Matrix

def create_subterranean_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = 'CYCLES'
    scene.cycles.device = 'CPU'  # CPU or GPU depending on environment
    scene.cycles.samples = 64
    scene.cycles.preview_samples = 32
    scene.cycles.use_denoising = True
    scene.render.resolution_x = 1920
    scene.render.resolution_y = 1280
    scene.view_settings.view_transform = 'AgX'
    scene.view_settings.look = 'High Contrast'
    scene.view_settings.exposure = 0.35

    # Collections
    col_env = bpy.data.collections.new("EXP_Cappadocia_Hypogeum")
    scene.collection.children.link(col_env)
    
    col_geo = bpy.data.collections.new("ENV_ARCHITECTURE")
    col_env.children.link(col_geo)
    
    col_props = bpy.data.collections.new("ENV_PROPS")
    col_env.children.link(col_props)
    
    col_lights = bpy.data.collections.new("ENV_LIGHTING")
    col_env.children.link(col_lights)

    return scene, col_geo, col_props, col_lights

print("Scene setup module ready")
