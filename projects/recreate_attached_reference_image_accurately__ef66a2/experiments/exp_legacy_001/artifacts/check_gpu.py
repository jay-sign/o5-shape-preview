import bpy

scene = bpy.context.scene
cycles_prefs = bpy.context.preferences.addons['cycles'].preferences
print("Available compute device types:", cycles_prefs.get_device_types(bpy.context))

# Try setting CUDA / OPTIX / METAL / ONEAPI
for dev_type in ['OPTIX', 'CUDA', 'ONEAPI', 'HIP', 'METAL', 'CPU']:
    try:
        cycles_prefs.compute_device_type = dev_type
        print(f"Set device type to {dev_type}")
        devices = cycles_prefs.get_devices_for_type(dev_type)
        print("Devices:", [(d.name, d.use) for d in devices])
        for d in devices:
            d.use = True
        break
    except Exception as e:
        print(f"Could not set {dev_type}: {e}")
