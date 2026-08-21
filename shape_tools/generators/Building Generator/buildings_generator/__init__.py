bl_info = {
    "name" : "Buildings Generator",
    "author" : "CGBlender", 
    "description" : "Create Building Easly",
    "blender" : (3, 0, 0),
    "version" : (1, 0, 0),
    "location" : "",
    "waring" : "",
    "doc_url": "", 
    "tracker_url": "", 
    "category" : "3D View" 
}


import bpy
import bpy.utils.previews

import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os
import os


def string_to_int(value):
    if value.isdigit():
        return int(value)
    return 0

def string_to_icon(value):
    if value in bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items.keys():
        return bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items[value].value
    return string_to_int(value)
    
def icon_to_string(value):
    for icon in bpy.types.UILayout.bl_rna.functions["prop"].parameters["icon"].enum_items:
        if icon.value == value:
            return icon.name
    return "NONE"
    
def enum_set_to_string(value):
    if type(value) == set:
        if len(value) > 0:
            return "[" + (", ").join(list(value)) + "]"
        return "[]"
    return value
    
def string_to_type(value, to_type, default):
    try:
        value = to_type(value)
    except:
        value = default
    return value

addon_keymaps = {}
_icons = None
buildings_generator = {}


def sna_update_sna_buildings_generator_8A609(self, context):
    sna_updated_prop = self.sna_buildings_generator
    bpy.ops.wm.append(directory=os.path.join(os.path.dirname(__file__), 'assets', 'Buildings Generator.blend') + r'\Object', filename=sna_updated_prop, link=False)
    for i_95C67 in range(len(bpy.context.view_layer.objects.selected)):
        if bpy.context.view_layer.objects.selected[i_95C67].select_get():
            bpy.context.view_layer.objects.active = bpy.context.view_layer.objects.selected[i_95C67]
        else:
            pass
_item_map = dict()
def make_enum_item(_id, name, descr, preview_id, uid):
    lookup = str(_id)+"\0"+str(name)+"\0"+str(descr)+"\0"+str(preview_id)+"\0"+str(uid)
    if not lookup in _item_map:
        _item_map[lookup] = (_id, name, descr, preview_id, uid)
    return _item_map[lookup]
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id
def load_preview_icon(path):
    global _icons
    if not path in _icons:
        if os.path.exists(path):
            _icons.load(path, path, "IMAGE")
        else:
            return 0
    return _icons[path].icon_id

def sna_buildings_generator_enum_items(self, context):
    enum_items = [['Building 1', 'Building 1', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b1.png'))], ['Building 2', 'Building 2', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b2.png'))], ['Building 3', 'Building 3', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b3.png'))], ['Building 4', 'Building 4', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b4.png'))], ['Building 5', 'Building 5', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b5.png'))], ['Building 6', 'Building 6', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b6.png'))], ['Building 7', 'Building 7', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b7.png'))], ['Building 8', 'Building 8', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b8.png'))], ['Building 9', 'Building 9', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b9.png'))], ['Building 10', 'Building 10', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b10.png'))], ['Building 11', 'Building 11', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b11.png'))], ['Building 12', 'Building 12', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b12.png'))], ['Building 13', 'Building 13', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b13.png'))], ['Building 14', 'Building 14', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b14.png'))], ['Building 15', 'Building 15', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b15.png'))], ['Building 16', 'Building 16', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b16.png'))], ['Building 17', 'Building 17', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b17.png'))], ['Building 18', 'Building 18', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b18.png'))], ['Building 19', 'Building 19', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b19.png'))], ['Building 20', 'Building 20', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b20.png'))], ['Building 21', 'Building 21', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b21.png'))], ['Building 22', 'Building 22', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b22.png'))], ['Building 23', 'Building 23', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b23.png'))], ['Building 24', 'Building 24', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b24.png'))], ['Building 25', 'Building 25', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b25.png'))], ['Building 26', 'Building 26', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b26.png'))], ['Building 27', 'Building 27', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b27.png'))], ['Building 28', 'Building 28', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b28.png'))], ['Building 29', 'Building 29', '', load_preview_icon(os.path.join(os.path.dirname(__file__), 'assets', 'b29.png'))]]
    return [make_enum_item(item[0], item[1], item[2], item[3], i) for i, item in enumerate(enum_items)]
class SNA_PT_BUILDINGS_GENERATOR_C0E60(bpy.types.Panel):
    bl_label = 'Buildings Generator'
    bl_idname = 'SNA_PT_BUILDINGS_GENERATOR_C0E60'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_context = ''
    bl_category = 'BG'
    bl_order = 0
    
    
    @classmethod
    def poll(cls, context):
        return not (False)
    
    def draw_header(self, context):
        layout = self.layout
        
    def draw(self, context):
        layout = self.layout
        layout.template_icon_view(bpy.context.scene, 'sna_buildings_generator', show_labels=False, scale=5.0, scale_popup=5.0)
        col_C4E60 = layout.column(heading='', align=False)
        col_C4E60.alert = False
        col_C4E60.enabled = True
        col_C4E60.use_property_split = False
        col_C4E60.use_property_decorate = False
        col_C4E60.scale_x = 1.0
        col_C4E60.scale_y = 1.0
        col_C4E60.alignment = 'Expand'.upper()
        col_C4E60.prop(bpy.context.active_object.modifiers.active.node_group.nodes['Mesh Line'].inputs[0], 'default_value', text='building floor', icon_value=0, emboss=True)
        




def register():
    
    global _icons
    _icons = bpy.utils.previews.new()
    bpy.types.Scene.sna_buildings_generator = bpy.props.EnumProperty(name='Buildings Generator', description='', items=sna_buildings_generator_enum_items, update=sna_update_sna_buildings_generator_8A609)
    
    
    bpy.utils.register_class(SNA_PT_BUILDINGS_GENERATOR_C0E60)

def unregister():
    
    global _icons
    bpy.utils.previews.remove(_icons)
    
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon
    for km, kmi in addon_keymaps.values():
        km.keymap_items.remove(kmi)
    addon_keymaps.clear()
    del bpy.types.Scene.sna_buildings_generator
    
    
    bpy.utils.unregister_class(SNA_PT_BUILDINGS_GENERATOR_C0E60)

