import shape_tools as st
import bpy

def check():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    t = st.make('tree_albero', preset='Tree_01', height=20.0)
    b = st.bake(t, kind='mesh')
    print("Baked tree:", b.name, b.type, len(b.data.vertices), "verts")
    for m in b.data.materials:
        if m:
            print("Material:", m.name)

if __name__ == "__main__":
    check()
