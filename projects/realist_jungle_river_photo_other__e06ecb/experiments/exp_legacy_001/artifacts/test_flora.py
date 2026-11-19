import bpy
import vegetation_builder as vb

def test_flora():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    col = bpy.context.scene.collection
    o1 = vb.build_alocasia_clump(col)
    o2 = vb.build_hero_nurse_log(col)
    o3 = vb.build_ceiba_tree(col)
    o4 = vb.build_ficus_tree(col)
    o5 = vb.build_tree_fern(col)
    o6 = vb.build_tallgrass_tussock(col)
    o7 = vb.build_acacia_tree(col)
    print("All flora created successfully:", [o.name for o in col.objects])

if __name__ == "__main__":
    test_flora()
