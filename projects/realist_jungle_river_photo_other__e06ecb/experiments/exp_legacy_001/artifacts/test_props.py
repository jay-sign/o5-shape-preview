import bpy
from mathutils import Vector
import props_builder as pb

def test_props():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    col = bpy.context.scene.collection
    pb.build_drift_snag(col)
    pb.build_tapir_tracks(col, [Vector((-4.0, -11.0, 0.2)), Vector((-3.8, -10.5, 0.18))])
    pb.build_damselflies(col, [Vector((-2.0, -9.0, 0.35)), Vector((-1.8, -8.5, 0.38))])
    pb.build_heliconia_clump(col)
    pb.build_peach_palm(col)
    pb.build_river_mist_volume(col)
    pb.scatter_river_pebbles(col, [Vector((5.0, -10.0, 0.05)), Vector((5.5, -9.5, 0.08))])
    print("All props generated successfully:", [o.name for o in col.objects])

if __name__ == "__main__":
    test_props()
