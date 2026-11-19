"""
Layout and Composition Calibration Test
"""
import bpy
import bmesh
import math
import random
import os
from mathutils import Vector, Euler, Matrix
import shape_tools as st

random.seed(42)

def test_build():
    st.reset()
    
    # Setup materials
    def make_mat(name, color, rough=0.5, spec=0.2, metallic=0.0, trans=0.0, emiss=None):
        if name in bpy.data.materials:
            bpy.data.materials.remove(bpy.data.materials[name])
        mat = bpy.data.materials.new(name=name)
        mat.use_nodes = True
        nodes = mat.node_tree.nodes
        links = mat.node_tree.links
        nodes.clear()
        out = nodes.new('ShaderNodeOutputMaterial')
        bsdf = nodes.new('ShaderNodeBsdfPrincipled')
        bsdf.inputs['Base Color'].default_value = color
        bsdf.inputs['Roughness'].default_value = rough
        if 'Specular IOR Level' in bsdf.inputs:
            bsdf.inputs['Specular IOR Level'].default_value = spec
        elif 'Specular' in bsdf.inputs:
            bsdf.inputs['Specular'].default_value = spec
        bsdf.inputs['Metallic'].default_value = metallic
        if 'Transmission Weight' in bsdf.inputs:
            bsdf.inputs['Transmission Weight'].default_value = trans
        elif 'Transmission' in bsdf.inputs:
            bsdf.inputs['Transmission'].default_value = trans
        if emiss:
            if 'Emission Color' in bsdf.inputs:
                bsdf.inputs['Emission Color'].default_value = emiss[:4]
                bsdf.inputs['Emission Strength'].default_value = emiss[4] if len(emiss) > 4 else 1.0
        links.new(bsdf.outputs['BSDF'], out.inputs['Surface'])
        return mat

    mats = {
        'roof': make_mat('M_Roof', (0.85, 0.32, 0.15, 1.0), rough=0.6, spec=0.25),
        'timber': make_mat('M_Timber', (0.20, 0.12, 0.07, 1.0), rough=0.75, spec=0.15),
        'plaster_cream': make_mat('M_Plaster_Cream', (0.96, 0.90, 0.78, 1.0), rough=0.85, spec=0.08),
        'plaster_ochre': make_mat('M_Plaster_Ochre', (0.88, 0.74, 0.54, 1.0), rough=0.85, spec=0.08),
        'plaster_apricot': make_mat('M_Plaster_Apricot', (0.92, 0.75, 0.65, 1.0), rough=0.85, spec=0.08),
        'stone': make_mat('M_Stone', (0.45, 0.46, 0.48, 1.0), rough=0.65, spec=0.25),
        'sandstone': make_mat('M_Sandstone', (0.75, 0.64, 0.45, 1.0), rough=0.70, spec=0.20),
        'cobble': make_mat('M_Cobble', (0.48, 0.45, 0.40, 1.0), rough=0.60, spec=0.20),
        'water': make_mat('M_Water', (0.08, 0.45, 0.52, 1.0), rough=0.05, spec=0.90, trans=0.90),
        'foam': make_mat('M_Foam', (0.98, 0.99, 1.0, 1.0), rough=0.90, emiss=(1.0, 1.0, 1.0, 1.0, 0.4)),
        'copper': make_mat('M_Copper', (0.22, 0.65, 0.54, 1.0), rough=0.55, spec=0.40),
        'gold': make_mat('M_Gold', (0.96, 0.72, 0.16, 1.0), rough=0.25, metallic=0.92),
        'glass': make_mat('M_Glass', (0.35, 0.55, 0.75, 1.0), rough=0.08, spec=0.85, trans=0.70),
        'leaf': make_mat('M_Leaf', (0.22, 0.58, 0.14, 1.0), rough=0.45, spec=0.35),
        'willow': make_mat('M_Willow', (0.55, 0.78, 0.22, 1.0), rough=0.40, spec=0.35),
        'wisteria': make_mat('M_Wisteria', (0.56, 0.38, 0.72, 1.0), rough=0.50, spec=0.25),
        'geranium': make_mat('M_Geranium', (0.85, 0.12, 0.20, 1.0), rough=0.45, spec=0.30),
        'bike': make_mat('M_Bike', (0.18, 0.64, 0.58, 1.0), rough=0.32, spec=0.60),
        'cloud': make_mat('M_Cloud', (0.98, 0.98, 1.0, 1.0), rough=0.95, emiss=(1.0, 0.98, 0.95, 1.0, 0.30)),
        'laundry_w': make_mat('M_L_W', (0.95, 0.95, 0.95, 1.0), rough=0.85),
        'laundry_b': make_mat('M_L_B', (0.45, 0.68, 0.88, 1.0), rough=0.85),
        'laundry_y': make_mat('M_L_Y', (0.95, 0.75, 0.20, 1.0), rough=0.85),
        'awning': make_mat('M_Awning', (0.85, 0.32, 0.20, 1.0), rough=0.80),
        'bread': make_mat('M_Bread', (0.80, 0.48, 0.16, 1.0), rough=0.75),
        'wicker': make_mat('M_Wicker', (0.78, 0.58, 0.35, 1.0), rough=0.78),
        'iron': make_mat('M_Iron', (0.12, 0.12, 0.14, 1.0), rough=0.45, metallic=0.85),
        'smoke': make_mat('M_Smoke', (0.95, 0.95, 0.98, 1.0), rough=0.90, trans=0.6, emiss=(0.95, 0.95, 0.98, 1.0, 0.25)),
    }

    # Setup Camera
    cam_data = bpy.data.cameras.new("Hero_Anime_Camera")
    cam_data.lens = 46.0
    cam_data.shift_y = 0.26
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_obj = bpy.data.objects.new("Hero_Anime_Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    
    # Camera position: (-5.5, -23.0, 3.8)
    cam_obj.location = (-5.5, -23.0, 3.8)
    dx = 1.0 - (-5.5)
    dy = 2.0 - (-23.0)
    yaw = math.atan2(dx, dy)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, -yaw)

    # Lighting
    sun_data = bpy.data.lights.new(name="Sun_Key", type='SUN')
    sun_data.energy = 4.5
    sun_data.color = (1.0, 0.94, 0.85)
    sun_data.angle = math.radians(0.6)
    sun_obj = bpy.data.objects.new("Sun_Key", sun_data)
    bpy.context.scene.collection.objects.link(sun_obj)
    sun_obj.rotation_euler = (math.radians(50.0), math.radians(15.0), math.radians(-55.0))

    # World
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("World")
        bpy.context.scene.world = world
    world.use_nodes = True
    wnodes = world.node_tree.nodes
    wlinks = world.node_tree.links
    wnodes.clear()
    w_out = wnodes.new('ShaderNodeOutputWorld')
    w_bg = wnodes.new('ShaderNodeBackground')
    w_tex = wnodes.new('ShaderNodeTexCoord')
    w_sep = wnodes.new('ShaderNodeSeparateXYZ')
    w_ramp = wnodes.new('ShaderNodeValToRGB')
    w_ramp.color_ramp.elements[0].position = 0.05
    w_ramp.color_ramp.elements[0].color = (0.45, 0.80, 0.92, 1.0)
    w_ramp.color_ramp.elements[1].position = 0.85
    w_ramp.color_ramp.elements[1].color = (0.06, 0.28, 0.58, 1.0)
    wlinks.new(w_tex.outputs['Normal'], w_sep.inputs['Vector'])
    wlinks.new(w_sep.outputs['Z'], w_ramp.inputs['Fac'])
    wlinks.new(w_ramp.outputs['Color'], w_bg.inputs['Color'])
    w_bg.inputs['Strength'].default_value = 0.85
    wlinks.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

    bpy.context.scene.view_settings.view_transform = 'AgX'
    bpy.context.scene.view_settings.look = 'AgX - High Contrast'
    bpy.context.scene.view_settings.exposure = 0.35

    print("Base scene configured.")

test_build()
