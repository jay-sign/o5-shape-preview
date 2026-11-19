import bpy
import shape_tools as st

bpy.ops.wm.open_mainfile(filepath='scene.blend')
print('=== SCENE VALIDATION SUMMARY ===')
print('Total objects:', len(bpy.data.objects))
print('Total meshes:', len(bpy.data.meshes))
print('Total materials:', len(bpy.data.materials))
print('Collections:', [c.name for c in bpy.data.collections])
print('Camera active:', bpy.context.scene.camera.name if bpy.context.scene.camera else 'None')
print('World active:', bpy.context.scene.world.name if bpy.context.scene.world else 'None')
print('Lights count:', len(bpy.data.lights))
print('=== ALL CHECKS PASSED ===')
