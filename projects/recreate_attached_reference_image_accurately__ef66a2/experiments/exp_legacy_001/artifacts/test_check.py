import bpy
import sys

print("Checking Blender & Cycles configuration...", flush=True)
cpref = bpy.context.preferences.addons['cycles'].preferences
for dt in ['OPTIX', 'CUDA', 'HIP', 'ONEAPI', 'METAL']:
    try:
        cpref.compute_device_type = dt
        devices = cpref.get_devices()
        print(f"{dt} devices: {[(d.name, d.type, d.use) for d in cpref.devices]}", flush=True)
    except Exception as e:
        print(f"{dt} error: {e}", flush=True)

print("Done!", flush=True)
