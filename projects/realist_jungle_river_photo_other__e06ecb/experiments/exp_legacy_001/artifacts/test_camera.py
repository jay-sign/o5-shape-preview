import bpy
import math
from mathutils import Vector, Euler, Matrix

def setup_test_camera():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    cam_data = bpy.data.cameras.new("Cam_Cinematic_ShoreLevel")
    cam_data.lens = 32.0 # 32mm focal length
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 7.80
    cam_data.dof.aperture_fstop = 4.5
    
    cam_obj = bpy.data.objects.new("Cam_Cinematic_ShoreLevel", cam_data)
    cam_obj.location = Vector((-4.20, -11.50, 1.15))
    
    # In Euler XYZ:
    # Camera default points down -Z, with +Y up, +X right.
    # To point horizontally along +Y (azimuth 0): Euler = (radians(90), 0, 0)
    # Yaw +24 deg (looking towards +X / right across river): rotation around world Z by -24 deg.
    # Pitch +4.5 deg (tilting up): rotation around local X by +4.5 deg (meaning pitch = 90 - 4.5 = 85.5 deg).
    pitch_rad = math.radians(85.5)
    yaw_rad = math.radians(-24.0)
    roll_rad = math.radians(-0.5)
    cam_obj.rotation_euler = Euler((pitch_rad, roll_rad, yaw_rad), 'XYZ')
    
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    bpy.context.view_layer.update()
    
    rot_mat = cam_obj.matrix_world.to_3x3()
    forward = rot_mat @ Vector((0, 0, -1)) # camera looks down local -Z
    print("Camera Forward Vector:", forward)
    print("Looking towards midground target at distance 15m:", cam_obj.location + forward * 15.0)

if __name__ == "__main__":
    setup_test_camera()
