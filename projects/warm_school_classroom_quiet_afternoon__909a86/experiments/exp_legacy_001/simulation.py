"""
Main Scene Orchestrator: Japanese High School Classroom (Golden Hour)
Project: SCENE_HOKAGO_GOLDEN_HOUR
Target: Blender 5.0 / Cycles & EEVEE
"""

import sys
import os
import math
import bpy
import shape_tools as st

# Import local modules
import make_textures
import classroom_materials
import classroom_geometry

def main():
    print("=== Generating Procedural Textures ===")
    make_textures.main()

    print("=== Initializing Blender Scene ===")
    st.reset()

    # Remove any default stray objects
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)

    scene = bpy.context.scene
    
    # Configure Color Management for Makoto Shinkai / KyoAni Cinematic Warmth
    scene.display_settings.display_device = 'sRGB'
    try:
        scene.view_settings.view_transform = 'AgX'
        scene.view_settings.look = 'AgX - Punchy'
    except Exception:
        scene.view_settings.view_transform = 'Standard'
    scene.view_settings.exposure = 0.10

    # Collections
    col_shell = st.ensure_collection("ENV_CLASSROOM_SHELL")
    col_front = st.ensure_collection("ENV_CHALKBOARD_FRONT")
    col_storage = st.ensure_collection("ENV_STORAGE_RIGHT")
    col_desks = st.ensure_collection("ENV_STUDENT_DESKS")
    col_rear = st.ensure_collection("ENV_REAR_STORAGE")
    col_exterior = st.ensure_collection("ENV_EXTERIOR")
    col_lighting = st.ensure_collection("ENV_LIGHTING_ATMOSPHERE")

    print("=== Setting Up Materials ===")
    mats = classroom_materials.setup_all_materials()

    print("=== Building Classroom Architecture Shell ===")
    classroom_geometry.build_classroom_shell(col_shell, mats)

    print("=== Building Front Stage & Chalkboard Assets ===")
    classroom_geometry.build_front_stage_and_chalkboard(col_front, mats)

    print("=== Building Right Wall Storage & Cork Notice Boards ===")
    classroom_geometry.build_right_wall_storage(col_storage, mats)

    print("=== Building Rear Wall & Cubby Storage ===")
    classroom_geometry.build_rear_wall(col_rear, mats)

    print("=== Building Student Furniture, Hero Desk & Crafting Island ===")
    classroom_geometry.build_student_desks_and_chairs(col_desks, mats)

    print("=== Building Exterior Courtyard & Vista ===")
    classroom_geometry.build_exterior_environment(col_exterior, mats)

    print("=== Setting Up Golden Hour Lighting, Godrays & Camera ===")
    classroom_geometry.build_lighting_and_atmosphere(col_lighting, mats)

    # Pack all external image textures cleanly into the blend file
    print("=== Packing Textures and Assets ===")
    try:
        bpy.ops.file.pack_all()
    except Exception as e:
        print(f"Pack warning: {e}")

    # Export lossless .blend project file
    print("=== Exporting scene.blend ===")
    st.export_blend("scene.blend")
    print("=== Scene Generation Complete! ===")

if __name__ == "__main__":
    main()
