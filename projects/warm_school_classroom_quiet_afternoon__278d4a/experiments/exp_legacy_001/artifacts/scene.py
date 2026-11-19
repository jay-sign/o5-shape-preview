"""
Master Scene Builder: Golden Hour Japanese Classroom (夕暮れの教室 - Class 3-B)
Faithfully constructs the entire environment according to design.md and reference art.
Targets Blender 5.0 using bpy, bmesh, mathutils, and shape_tools.
Exports final deliverable: scene.blend
"""

import os
import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import shape_tools as st

# Ensure deterministic generation
random.seed(42)

TEXTURES_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "textures")


# ---------------------------------------------------------------------------
# Helper Utilities & Mesh Builders
# ---------------------------------------------------------------------------

def clear_scene():
    """Reset scene cleanly."""
    st.reset()
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    for mat in list(bpy.data.materials):
        bpy.data.materials.remove(mat, do_unlink=True)


def create_cube_mesh(name, size=(1, 1, 1), location=(0, 0, 0), rotation=(0, 0, 0), material=None, collection=None, shadow_caster=True):
    """Create a box mesh with exact dimensions."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cube(bm, size=1.0)
    bmesh.ops.scale(bm, vec=Vector(size), verts=bm.verts)
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation)
    if not shadow_caster:
        obj.visible_shadow = False
    if collection:
        collection.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    return obj


def create_textured_vertical_panel(name, width=1.0, height=1.0, location=(0, 0, 0), rotation=(0, 0, 0), material=None, collection=None, shadow_caster=True):
    """Create a planar quad facing -Y (into the room) with non-mirrored (0,0) to (1,1) UV mapping."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    
    hw = width / 2.0
    hh = height / 2.0
    
    v1 = bm.verts.new((-hw, 0, -hh))
    v2 = bm.verts.new(( hw, 0, -hh))
    v3 = bm.verts.new(( hw, 0,  hh))
    v4 = bm.verts.new((-hw, 0,  hh))
    
    face = bm.faces.new([v1, v2, v3, v4])
    
    uv_layer = bm.loops.layers.uv.new()
    face.loops[0][uv_layer].uv = (0.0, 0.0)
    face.loops[1][uv_layer].uv = (1.0, 0.0)
    face.loops[2][uv_layer].uv = (1.0, 1.0)
    face.loops[3][uv_layer].uv = (0.0, 1.0)
    
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation)
    if not shadow_caster:
        obj.visible_shadow = False
    if collection:
        collection.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    return obj


def create_textured_horizontal_panel(name, width=1.0, length=1.0, location=(0, 0, 0), rotation=(0, 0, 0), material=None, collection=None):
    """Create a planar quad on XY plane facing +Z with exact (0,0) to (1,1) UV mapping."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    
    hw = width / 2.0
    hl = length / 2.0
    
    v1 = bm.verts.new((-hw, -hl, 0))
    v2 = bm.verts.new(( hw, -hl, 0))
    v3 = bm.verts.new(( hw,  hl, 0))
    v4 = bm.verts.new((-hw,  hl, 0))
    
    face = bm.faces.new([v1, v2, v3, v4])
    
    uv_layer = bm.loops.layers.uv.new()
    face.loops[0][uv_layer].uv = (0.0, 0.0)
    face.loops[1][uv_layer].uv = (1.0, 0.0)
    face.loops[2][uv_layer].uv = (1.0, 1.0)
    face.loops[3][uv_layer].uv = (0.0, 1.0)
    
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation)
    if collection:
        collection.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    return obj


def create_cylinder_mesh(name, radius=0.1, depth=1.0, vertices=16, location=(0, 0, 0), rotation=(0, 0, 0), material=None, collection=None, shadow_caster=True):
    """Create a cylinder mesh."""
    mesh = bpy.data.meshes.new(name + "_mesh")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, cap_tris=False, segments=vertices, radius1=radius, radius2=radius, depth=depth)
    bm.to_mesh(mesh)
    bm.free()
    
    obj = bpy.data.objects.new(name, mesh)
    obj.location = Vector(location)
    obj.rotation_euler = Euler(rotation)
    if not shadow_caster:
        obj.visible_shadow = False
    if collection:
        collection.objects.link(obj)
    else:
        bpy.context.scene.collection.objects.link(obj)
    if material:
        obj.data.materials.append(material)
    return obj


# ---------------------------------------------------------------------------
# Shader & Material Generation
# ---------------------------------------------------------------------------

def make_pbr_material(name, base_color=(0.8, 0.8, 0.8, 1.0), roughness=0.5, metallic=0.0, specular=0.5, coat=0.0, emission=None, emission_strength=1.0):
    """Helper to create standard Principled BSDF material."""
    mat = bpy.data.materials.new(name=name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (400, 0)
    
    principled = nodes.new(type='ShaderNodeBsdfPrincipled')
    principled.location = (0, 0)
    principled.inputs['Base Color'].default_value = base_color
    principled.inputs['Roughness'].default_value = roughness
    principled.inputs['Metallic'].default_value = metallic
    principled.inputs['Specular IOR Level'].default_value = specular
    
    if coat > 0:
        principled.inputs['Coat Weight'].default_value = coat
        principled.inputs['Coat Roughness'].default_value = 0.1
        
    if emission:
        principled.inputs['Emission Color'].default_value = emission
        principled.inputs['Emission Strength'].default_value = emission_strength
        
    links.new(principled.outputs['BSDF'], output.inputs['Surface'])
    return mat


def make_glass_material(name):
    """Create Cycles-optimized glass material with transparent shadow rays to allow sunlight inside."""
    mat = bpy.data.materials.new(name=name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (500, 0)
    
    mix_shadow = nodes.new(type='ShaderNodeMixShader')
    mix_shadow.location = (300, 0)
    
    light_path = nodes.new(type='ShaderNodeLightPath')
    light_path.location = (50, 200)
    
    glass_bsdf = nodes.new(type='ShaderNodeBsdfGlass')
    glass_bsdf.location = (50, 0)
    glass_bsdf.inputs['Roughness'].default_value = 0.01
    glass_bsdf.inputs['IOR'].default_value = 1.52
    glass_bsdf.inputs['Color'].default_value = (0.98, 0.99, 1.0, 1.0)
    
    transp_bsdf = nodes.new(type='ShaderNodeBsdfTransparent')
    transp_bsdf.location = (50, -150)
    transp_bsdf.inputs['Color'].default_value = (1.0, 1.0, 1.0, 1.0)
    
    links.new(light_path.outputs['Is Shadow Ray'], mix_shadow.inputs['Fac'])
    links.new(glass_bsdf.outputs['BSDF'], mix_shadow.inputs[1])
    links.new(transp_bsdf.outputs['BSDF'], mix_shadow.inputs[2])
    links.new(mix_shadow.outputs['Shader'], output.inputs['Surface'])
    return mat


def make_image_material(name, image_path, roughness=0.4, metallic=0.0, bump_strength=0.0):
    """Create a material using an image texture."""
    mat = bpy.data.materials.new(name=name)
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    output.location = (500, 0)
    
    principled = nodes.new(type='ShaderNodeBsdfPrincipled')
    principled.location = (200, 0)
    principled.inputs['Roughness'].default_value = roughness
    principled.inputs['Metallic'].default_value = metallic
    
    if os.path.exists(image_path):
        img = bpy.data.images.load(image_path)
        tex_node = nodes.new(type='ShaderNodeTexImage')
        tex_node.image = img
        tex_node.location = (-200, 100)
        links.new(tex_node.outputs['Color'], principled.inputs['Base Color'])
        
        if bump_strength > 0:
            bump = nodes.new(type='ShaderNodeBump')
            bump.inputs['Strength'].default_value = bump_strength
            bump.inputs['Distance'].default_value = 0.05
            bump.location = (0, -150)
            links.new(tex_node.outputs['Color'], bump.inputs['Height'])
            links.new(bump.outputs['Normal'], principled.inputs['Normal'])
    else:
        principled.inputs['Base Color'].default_value = (0.8, 0.75, 0.7, 1.0)
        
    links.new(principled.outputs['BSDF'], output.inputs['Surface'])
    return mat


def setup_all_materials():
    """Build all custom materials for architecture, chalkboard, desks, curtains, etc."""
    mats = {}
    
    # 1. Parquet Birch Floor (Rich Honey Birch Parquet with gloss sheen)
    parquet_img = os.path.join(TEXTURES_DIR, "parquet_birch.png")
    if os.path.exists(parquet_img):
        mat_parquet = bpy.data.materials.new(name="Mat_Parquet_Birch")
        nodes = mat_parquet.node_tree.nodes
        links = mat_parquet.node_tree.links
        nodes.clear()
        
        output = nodes.new(type='ShaderNodeOutputMaterial')
        output.location = (600, 0)
        
        principled = nodes.new(type='ShaderNodeBsdfPrincipled')
        principled.location = (300, 0)
        principled.inputs['Roughness'].default_value = 0.18
        principled.inputs['Specular IOR Level'].default_value = 0.85
        principled.inputs['Coat Weight'].default_value = 0.55
        principled.inputs['Coat Roughness'].default_value = 0.08
        
        img = bpy.data.images.load(parquet_img)
        tex_node = nodes.new(type='ShaderNodeTexImage')
        tex_node.image = img
        tex_node.location = (-100, 100)
        
        tex_coord = nodes.new(type='ShaderNodeTexCoord')
        tex_coord.location = (-500, 100)
        mapping = nodes.new(type='ShaderNodeMapping')
        mapping.inputs['Scale'].default_value = (4.0, 4.0, 1.0)
        mapping.location = (-300, 100)
        
        links.new(tex_coord.outputs['UV'], mapping.inputs['Vector'])
        links.new(mapping.outputs['Vector'], tex_node.inputs['Vector'])
        links.new(tex_node.outputs['Color'], principled.inputs['Base Color'])
        
        bump = nodes.new(type='ShaderNodeBump')
        bump.inputs['Strength'].default_value = 0.06
        bump.inputs['Distance'].default_value = 0.01
        bump.location = (100, -100)
        links.new(tex_node.outputs['Color'], bump.inputs['Height'])
        links.new(bump.outputs['Normal'], principled.inputs['Normal'])
        
        links.new(principled.outputs['BSDF'], output.inputs['Surface'])
        mats['parquet'] = mat_parquet
    else:
        mats['parquet'] = make_pbr_material("Mat_Parquet_Birch", (0.84, 0.54, 0.24, 1.0), roughness=0.18, coat=0.55)

    # 2. Chalkboard Material
    chalk_img = os.path.join(TEXTURES_DIR, "chalkboard.png")
    if os.path.exists(chalk_img):
        mats['chalkboard'] = make_image_material("Mat_Chalkboard", chalk_img, roughness=0.48, bump_strength=0.03)
    else:
        mats['chalkboard'] = make_pbr_material("Mat_Chalkboard", (0.08, 0.17, 0.12, 1.0), roughness=0.48)
        
    # 3. Wall Wainscoting (Rich Cedar Vertical Wood)
    mats['wainscot'] = make_pbr_material("Mat_Wainscot_Cedar", (0.42, 0.22, 0.10, 1.0), roughness=0.35, coat=0.25)
    
    # 4. Upper Plaster Wall (Warm Ivory Cream)
    mats['plaster'] = make_pbr_material("Mat_Plaster_Ivory", (0.90, 0.86, 0.78, 1.0), roughness=0.70)
    
    # 5. Acoustic Ceiling
    mats['ceiling'] = make_pbr_material("Mat_Ceiling_Acoustic", (0.88, 0.85, 0.78, 1.0), roughness=0.80)
    
    # 6. Wood Window Frames & Mullions (Warm Amber Wood)
    mats['window_wood'] = make_pbr_material("Mat_Window_Wood", (0.48, 0.28, 0.14, 1.0), roughness=0.32, coat=0.25)
    
    # 7. Window Glass (Clean transmissive with transparent shadow bypass)
    mats['window_glass'] = make_glass_material("Mat_Window_Glass")
    
    # 8. Sheer Linen Curtains (Warm cream with subsurface/translucency)
    mat_curtain = bpy.data.materials.new(name="Mat_Linen_Curtain")
    c_nodes = mat_curtain.node_tree.nodes
    c_links = mat_curtain.node_tree.links
    c_nodes.clear()
    c_out = c_nodes.new(type='ShaderNodeOutputMaterial')
    c_out.location = (400, 0)
    c_prin = c_nodes.new(type='ShaderNodeBsdfPrincipled')
    c_prin.location = (100, 0)
    c_prin.inputs['Base Color'].default_value = (0.98, 0.95, 0.88, 1.0)
    c_prin.inputs['Roughness'].default_value = 0.75
    c_prin.inputs['Subsurface Weight'].default_value = 0.50
    c_prin.inputs['Subsurface Radius'].default_value = (0.98, 0.85, 0.65)
    c_prin.inputs['Sheen Weight'].default_value = 0.80
    c_prin.inputs['Sheen Tint'].default_value = (1.0, 0.95, 0.85, 1.0)
    c_links.new(c_prin.outputs['BSDF'], c_out.inputs['Surface'])
    mats['curtain'] = mat_curtain

    # 9. Desk Maple Plywood Desktop (Warm Honey Maple with rich amber tone)
    mat_maple = bpy.data.materials.new(name="Mat_Desk_Maple")
    m_nodes = mat_maple.node_tree.nodes
    m_links = mat_maple.node_tree.links
    m_nodes.clear()
    m_out = m_nodes.new(type='ShaderNodeOutputMaterial')
    m_out.location = (400, 0)
    m_prin = m_nodes.new(type='ShaderNodeBsdfPrincipled')
    m_prin.location = (100, 0)
    m_prin.inputs['Base Color'].default_value = (0.72, 0.42, 0.16, 1.0)
    m_prin.inputs['Roughness'].default_value = 0.24
    m_prin.inputs['Specular IOR Level'].default_value = 0.75
    m_prin.inputs['Coat Weight'].default_value = 0.45
    m_links.new(m_prin.outputs['BSDF'], m_out.inputs['Surface'])
    mats['desk_maple'] = mat_maple
    
    # 10. Tubular Desk Steel (Dark warm grey industrial enamel)
    mats['desk_steel'] = make_pbr_material("Mat_Desk_Steel", (0.28, 0.27, 0.25, 1.0), roughness=0.42, metallic=0.75)
    
    # 11. Chair Beech Plywood
    mats['chair_plywood'] = make_pbr_material("Mat_Chair_Beech", (0.68, 0.38, 0.14, 1.0), roughness=0.26, coat=0.35)
    
    # 12. Chair Black Nylon Glides / Caps
    mats['black_nylon'] = make_pbr_material("Mat_Black_Nylon", (0.06, 0.06, 0.06, 1.0), roughness=0.6)
    
    # 13. Metal Locker (Warm grey baked enamel)
    mats['locker'] = make_pbr_material("Mat_Utility_Locker", (0.64, 0.62, 0.58, 1.0), roughness=0.40, metallic=0.60)
    
    # 14. Aluminum Bezel / Trims
    mats['aluminum'] = make_pbr_material("Mat_Brushed_Aluminum", (0.86, 0.87, 0.89, 1.0), roughness=0.28, metallic=0.92)
    
    # 15. Wall Clock
    clock_img = os.path.join(TEXTURES_DIR, "clock_face.png")
    if os.path.exists(clock_img):
        mats['clock_face'] = make_image_material("Mat_Clock_Face", clock_img, roughness=0.2)
    else:
        mats['clock_face'] = make_pbr_material("Mat_Clock_Face", (0.95, 0.95, 0.95, 1.0), roughness=0.3)
        
    # 16. Wall Posters & Artworks
    posters = [
        ("poster_egao", "poster_egao.png"),
        ("poster_countdown", "poster_countdown.png"),
        ("poster_duty", "poster_duty.png"),
        ("art_watercolor_1", "art_watercolor_1.png"),
        ("art_watercolor_2", "art_watercolor_2.png"),
    ]
    for key, fn in posters:
        p_path = os.path.join(TEXTURES_DIR, fn)
        if os.path.exists(p_path):
            mats[key] = make_image_material(f"Mat_{key}", p_path, roughness=0.65)
        else:
            mats[key] = make_pbr_material(f"Mat_{key}", (0.9, 0.9, 0.85, 1.0), roughness=0.6)

    # 17. Open Hero Notebook & Stationery
    hero_nb_path = os.path.join(TEXTURES_DIR, "hero_notebook.png")
    if os.path.exists(hero_nb_path):
        mats['hero_notebook'] = make_image_material("Mat_Hero_Notebook", hero_nb_path, roughness=0.65)
    else:
        mats['hero_notebook'] = make_pbr_material("Mat_Hero_Notebook", (0.95, 0.93, 0.88, 1.0), roughness=0.7)
        
    cutting_mat_path = os.path.join(TEXTURES_DIR, "cutting_mat.png")
    if os.path.exists(cutting_mat_path):
        mats['cutting_mat'] = make_image_material("Mat_Cutting_Mat", cutting_mat_path, roughness=0.45)
    else:
        mats['cutting_mat'] = make_pbr_material("Mat_Cutting_Mat", (0.12, 0.35, 0.24, 1.0), roughness=0.45)
        
    # Bookshelf Book Palettes
    mats['book_navy'] = make_pbr_material("Mat_Book_Navy", (0.10, 0.24, 0.48, 1.0), roughness=0.35)
    mats['book_red'] = make_pbr_material("Mat_Book_Red", (0.78, 0.18, 0.14, 1.0), roughness=0.35)
    mats['book_green'] = make_pbr_material("Mat_Book_Green", (0.15, 0.52, 0.26, 1.0), roughness=0.35)
    mats['book_gold'] = make_pbr_material("Mat_Book_Gold", (0.88, 0.62, 0.18, 1.0), roughness=0.35)
    mats['book_purple'] = make_pbr_material("Mat_Book_Purple", (0.52, 0.22, 0.60, 1.0), roughness=0.35)
    mats['book_cream'] = make_pbr_material("Mat_Book_Cream", (0.94, 0.90, 0.82, 1.0), roughness=0.40)
    mats['book_cyan'] = make_pbr_material("Mat_Book_Cyan", (0.20, 0.58, 0.75, 1.0), roughness=0.35)
    mats['book_orange'] = make_pbr_material("Mat_Book_Orange", (0.86, 0.42, 0.12, 1.0), roughness=0.35)

    # Notebook cover materials
    for col_name, col_rgba in [("blue", (0.14, 0.32, 0.60, 1.0)), ("green", (0.14, 0.48, 0.26, 1.0)), ("orange", (0.82, 0.38, 0.12, 1.0)), ("pink", (0.82, 0.25, 0.38, 1.0))]:
        nb_p = os.path.join(TEXTURES_DIR, f"notebook_{col_name}.png")
        if os.path.exists(nb_p):
            mats[f'notebook_{col_name}'] = make_image_material(f"Mat_Notebook_{col_name}", nb_p, roughness=0.55)
        else:
            mats[f'notebook_{col_name}'] = make_pbr_material(f"Mat_Notebook_{col_name}", col_rgba, roughness=0.55)

    # Sky backdrop plane material
    sky_p = os.path.join(TEXTURES_DIR, "exterior_sky_backdrop.png")
    if os.path.exists(sky_p):
        mats['sky_backdrop'] = make_image_material("Mat_Sky_Backdrop", sky_p, roughness=0.9)
    else:
        mats['sky_backdrop'] = make_pbr_material("Mat_Sky_Backdrop", (0.6, 0.75, 0.9, 1.0), roughness=0.9)

    # 18. Additional Props Materials
    mats['plant_leaf'] = make_pbr_material("Mat_Plant_Leaf", (0.12, 0.48, 0.16, 1.0), roughness=0.30, coat=0.3)
    mats['terracotta'] = make_pbr_material("Mat_Terracotta", (0.76, 0.38, 0.24, 1.0), roughness=0.7)
    mats['navy_leather'] = make_pbr_material("Mat_Navy_Leather", (0.05, 0.08, 0.16, 1.0), roughness=0.40)
    mats['mint_green'] = make_pbr_material("Mat_Mint_Green", (0.46, 0.78, 0.66, 1.0), roughness=0.45)
    mats['brass_gold'] = make_pbr_material("Mat_Brass_Gold", (0.92, 0.75, 0.35, 1.0), roughness=0.25, metallic=0.95)
    mats['white_plastic'] = make_pbr_material("Mat_White_Plastic", (0.92, 0.92, 0.92, 1.0), roughness=0.3)
    mats['cardboard'] = make_pbr_material("Mat_Cardboard", (0.84, 0.76, 0.64, 1.0), roughness=0.8)
    mats['fluorescent_tube'] = make_pbr_material("Mat_Fluorescent_Tube", (0.95, 0.96, 0.97, 1.0), roughness=0.3, emission=(1.0, 0.97, 0.92, 1.0), emission_strength=0.8)
    mats['fluorescent_housing'] = make_pbr_material("Mat_Fluorescent_Housing", (0.85, 0.84, 0.82, 1.0), roughness=0.40, metallic=0.2)
    mats['chalk_dust'] = make_pbr_material("Mat_Chalk_Dust", (0.96, 0.95, 0.90, 1.0), roughness=0.95)
    mats['chalk_yellow'] = make_pbr_material("Mat_Chalk_Yellow", (0.98, 0.88, 0.40, 1.0), roughness=0.95)
    mats['chalk_red'] = make_pbr_material("Mat_Chalk_Red", (0.92, 0.35, 0.32, 1.0), roughness=0.95)

    # Courtyard Exterior Materials
    mats['ext_concrete'] = make_pbr_material("Mat_Ext_Concrete", (0.84, 0.82, 0.78, 1.0), roughness=0.75)
    mats['ext_pavement'] = make_pbr_material("Mat_Ext_Pavement", (0.74, 0.72, 0.68, 1.0), roughness=0.70)
    mats['ext_grass'] = make_pbr_material("Mat_Ext_Grass", (0.28, 0.52, 0.20, 1.0), roughness=0.65)
    mats['ext_ginkgo_leaf'] = make_pbr_material("Mat_Ext_Ginkgo_Leaf", (0.98, 0.78, 0.16, 1.0), roughness=0.45)
    mats['ext_maple_leaf'] = make_pbr_material("Mat_Ext_Maple_Leaf", (0.85, 0.22, 0.12, 1.0), roughness=0.45)

    return mats


# ---------------------------------------------------------------------------
# Classroom Architectural Shell Construction
# ---------------------------------------------------------------------------

def build_classroom_architecture(col_arch, mats):
    """
    Constructs the 9.0m x 7.2m x 3.2m classroom room shell:
    - Birch Parquet Floor
    - Wainscoted lower walls & Ivory upper plaster walls
    - Acoustic ceiling with 6 Fluorescent lighting fixtures
    - 4 Window bays on Left (West) wall with sashes, glass, brass cremone latches
    - Bunched Sheer Linen Curtains
    """
    # 1. Floor (9.0m x 7.2m, centered at (0, 0, 0))
    create_cube_mesh("Floor_Parquet", size=(7.2, 9.0, 0.05), location=(0, 0, -0.025), material=mats['parquet'], collection=col_arch)
    
    # 2. Ceiling (Z = 3.2m)
    create_cube_mesh("Ceiling_Acoustic", size=(7.2, 9.0, 0.05), location=(0, 0, 3.225), material=mats['ceiling'], collection=col_arch)

    # 3. Wainscoting & Plaster Walls:
    # Front Wall (North, Y = +4.5m)
    create_cube_mesh("Wall_Front_Wainscot", size=(7.2, 0.1, 0.9), location=(0, 4.55, 0.45), material=mats['wainscot'], collection=col_arch)
    create_cube_mesh("Trim_Front_Rail", size=(7.2, 0.12, 0.04), location=(0, 4.54, 0.9), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Baseboard_Front", size=(7.2, 0.12, 0.08), location=(0, 4.54, 0.04), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Wall_Front_Upper", size=(7.2, 0.1, 2.3), location=(0, 4.55, 2.05), material=mats['plaster'], collection=col_arch)

    # Back Wall (South, Y = -4.5m)
    create_cube_mesh("Wall_Back_Wainscot", size=(7.2, 0.1, 0.9), location=(0, -4.55, 0.45), material=mats['wainscot'], collection=col_arch)
    create_cube_mesh("Trim_Back_Rail", size=(7.2, 0.12, 0.04), location=(0, -4.54, 0.9), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Baseboard_Back", size=(7.2, 0.12, 0.08), location=(0, -4.54, 0.04), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Wall_Back_Upper", size=(7.2, 0.1, 2.3), location=(0, -4.55, 2.05), material=mats['plaster'], collection=col_arch)

    # Right Wall (East, X = +3.6m - Hallway wall)
    create_cube_mesh("Wall_East_Wainscot", size=(0.1, 9.0, 0.9), location=(3.65, 0, 0.45), material=mats['wainscot'], collection=col_arch)
    create_cube_mesh("Trim_East_Rail", size=(0.12, 9.0, 0.04), location=(3.64, 0, 0.9), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Baseboard_East", size=(0.12, 9.0, 0.08), location=(3.64, 0, 0.04), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Wall_East_Upper", size=(0.1, 9.0, 2.3), location=(3.65, 0, 2.05), material=mats['plaster'], collection=col_arch)

    # 4. West Wall (Window Wall, X = -3.6m)
    create_cube_mesh("Wall_West_Sill", size=(0.2, 9.0, 0.85), location=(-3.65, 0, 0.425), material=mats['wainscot'], collection=col_arch)
    create_cube_mesh("Trim_West_Sill_Top", size=(0.28, 9.0, 0.04), location=(-3.61, 0, 0.85), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Baseboard_West", size=(0.22, 9.0, 0.08), location=(-3.61, 0, 0.04), material=mats['window_wood'], collection=col_arch)
    create_cube_mesh("Wall_West_Top_Soffit", size=(0.2, 9.0, 0.15), location=(-3.65, 0, 3.125), material=mats['plaster'], collection=col_arch)

    # 4 Window Bays
    bay_centers = [-3.375, -1.125, 1.125, 3.375]
    bay_width = 2.1
    pillar_width = 0.15
    
    for px in [-4.5, -2.25, 0.0, 2.25, 4.5]:
        create_cube_mesh(f"Window_Pillar_{px}", size=(0.22, pillar_width, 2.35), location=(-3.65, px, 2.025), material=mats['window_wood'], collection=col_arch)

    for idx, by in enumerate(bay_centers):
        create_cube_mesh(f"Bay_{idx}_Transom_Beam", size=(0.14, bay_width, 0.08), location=(-3.65, by, 2.40), material=mats['window_wood'], collection=col_arch)
        
        # Upper Transom Window
        create_cube_mesh(f"Bay_{idx}_Transom_Mullion", size=(0.08, 0.06, 0.61), location=(-3.65, by, 2.745), material=mats['window_wood'], collection=col_arch)
        create_cube_mesh(f"Bay_{idx}_Transom_Glass", size=(0.02, bay_width - 0.08, 0.58), location=(-3.65, by, 2.745), material=mats['window_glass'], collection=col_arch)

        # Lower Sliding Sashes
        sash_w = bay_width * 0.51
        for s_idx, s_side in enumerate([-1, 1]):
            s_y = by + s_side * (bay_width * 0.25)
            s_x = -3.65 + s_idx * 0.03
            
            create_cube_mesh(f"Bay_{idx}_Sash_{s_idx}_Top", size=(0.04, sash_w, 0.05), location=(s_x, s_y, 2.335), material=mats['window_wood'], collection=col_arch)
            create_cube_mesh(f"Bay_{idx}_Sash_{s_idx}_Bot", size=(0.04, sash_w, 0.06), location=(s_x, s_y, 0.90), material=mats['window_wood'], collection=col_arch)
            create_cube_mesh(f"Bay_{idx}_Sash_{s_idx}_StileL", size=(0.04, 0.05, 1.45), location=(s_x, s_y - sash_w/2 + 0.025, 1.62), material=mats['window_wood'], collection=col_arch)
            create_cube_mesh(f"Bay_{idx}_Sash_{s_idx}_StileR", size=(0.04, 0.05, 1.45), location=(s_x, s_y + sash_w/2 - 0.025, 1.62), material=mats['window_wood'], collection=col_arch)
            create_cube_mesh(f"Bay_{idx}_Sash_{s_idx}_MullionH", size=(0.03, sash_w - 0.08, 0.04), location=(s_x, s_y, 1.62), material=mats['window_wood'], collection=col_arch)
            
            create_cube_mesh(f"Bay_{idx}_Sash_{s_idx}_Glass", size=(0.01, sash_w - 0.08, 1.38), location=(s_x, s_y, 1.62), material=mats['window_glass'], collection=col_arch)
            
            if s_idx == 0:
                create_cylinder_mesh(f"Bay_{idx}_Latch", radius=0.015, depth=0.06, vertices=8, location=(s_x + 0.02, s_y + sash_w/2 - 0.025, 1.62), rotation=(0, math.pi/2, 0), material=mats['brass_gold'], collection=col_arch)

    # 5. Curtain Rod & Sheer Cream Linen Curtains
    create_cylinder_mesh("Curtain_Track_Rod", radius=0.012, depth=9.0, vertices=12, location=(-3.52, 0, 3.08), rotation=(math.pi/2, 0, 0), material=mats['brass_gold'], collection=col_arch)
    
    curtain_pillar_positions = [-4.3, -2.25, 0.0, 2.25, 4.3]
    for c_idx, cy in enumerate(curtain_pillar_positions):
        c_mesh = bpy.data.meshes.new(f"Curtain_Drape_{c_idx}_mesh")
        bm = bmesh.new()
        
        segments = 14
        rings = 16
        for r in range(rings):
            rz = 3.05 - (r / (rings - 1)) * 2.2
            waist_factor = 0.45 + 0.55 * abs((rz - 1.6) / 1.45)
            r_scale = 0.13 * waist_factor
            
            for s in range(segments):
                angle = (s / segments) * 2 * math.pi
                pleat = 1.0 + 0.3 * math.sin(s * 3)
                vx = -3.52 + math.cos(angle) * r_scale * pleat * 0.65
                vy = cy + math.sin(angle) * r_scale * pleat * 1.25
                bm.verts.new((vx, vy, rz))
                
        bm.verts.ensure_lookup_table()
        for r in range(rings - 1):
            for s in range(segments):
                v1 = r * segments + s
                v2 = r * segments + ((s + 1) % segments)
                v3 = (r + 1) * segments + ((s + 1) % segments)
                v4 = (r + 1) * segments + s
                bm.faces.new([bm.verts[v1], bm.verts[v2], bm.verts[v3], bm.verts[v4]])
                
        bm.to_mesh(c_mesh)
        bm.free()
        
        c_obj = bpy.data.objects.new(f"Curtain_Drape_{c_idx}", c_mesh)
        col_arch.objects.link(c_obj)
        c_obj.data.materials.append(mats['curtain'])
        
        create_cylinder_mesh(f"Curtain_Tie_{c_idx}", radius=0.012, depth=0.26, vertices=12, location=(-3.52, cy, 1.60), rotation=(0, 0, 0), material=mats['window_wood'], collection=col_arch)

    # 6. Fluorescent Ceiling Light Fixtures
    row_x = [-1.6, +1.6]
    fixture_y = [-2.8, 0.0, +2.8]
    for rx in row_x:
        for fy in fixture_y:
            create_cube_mesh(f"Light_Fixture_Housing_{rx}_{fy}", size=(0.28, 1.4, 0.06), location=(rx, fy, 3.17), material=mats['fluorescent_housing'], collection=col_arch)
            create_cube_mesh(f"Light_Diffuser_1_{rx}_{fy}", size=(0.09, 1.32, 0.02), location=(rx - 0.06, fy, 3.13), material=mats['fluorescent_tube'], collection=col_arch)
            create_cube_mesh(f"Light_Diffuser_2_{rx}_{fy}", size=(0.09, 1.32, 0.02), location=(rx + 0.06, fy, 3.13), material=mats['fluorescent_tube'], collection=col_arch)


# ---------------------------------------------------------------------------
# Front Wall Instructional Core (Blackboard, Dais, Podium, Locker, Clock)
# ---------------------------------------------------------------------------

def build_front_wall_core(col_arch, col_props, mats):
    """
    Constructs the instructional center on the North Wall (Y = +4.5m):
    - Blackboard: 3.6m x 1.2m, 1.5 deg downward tilt, aluminum frame, bottom chalk tray
    - Raised Wooden Dais: 4.2m x 0.9m x 0.12m
    - Teacher's Standing Lectern/Podium with potted trailing pothos plant
    - Tall Utility Metal Locker with straw broom and galvanized dustpan
    - Analog Wall Clock at 4:10 PM, broadcast speaker box
    - Wall Posters: '笑顔' banner, Cultural Festival 7-day countdown, duty roster, watercolor artworks
    """
    # 1. Blackboard Assembly
    bb_center = Vector((-0.15, 4.47, 1.55))
    bb_tilt = math.radians(-1.5)
    
    # Blackboard Slate Panel
    create_textured_vertical_panel("Blackboard_Slate", width=3.6, height=1.2, location=bb_center, rotation=(bb_tilt, 0, 0), material=mats['chalkboard'], collection=col_arch)
    
    # Brushed Aluminum Perimeter Frame
    create_cube_mesh("Blackboard_Frame_Top", size=(3.66, 0.04, 0.035), location=(-0.15, 4.47 + math.sin(bb_tilt)*0.6, 1.55 + math.cos(bb_tilt)*0.6), rotation=(bb_tilt, 0, 0), material=mats['aluminum'], collection=col_arch)
    create_cube_mesh("Blackboard_Frame_Left", size=(0.035, 0.04, 1.2), location=(-1.965, 4.47, 1.55), rotation=(bb_tilt, 0, 0), material=mats['aluminum'], collection=col_arch)
    create_cube_mesh("Blackboard_Frame_Right", size=(0.035, 0.04, 1.2), location=(1.665, 4.47, 1.55), rotation=(bb_tilt, 0, 0), material=mats['aluminum'], collection=col_arch)
    
    # Extruded Aluminum Chalk Dust Tray
    create_cube_mesh("Blackboard_Chalk_Tray", size=(3.66, 0.08, 0.02), location=(-0.15, 4.43 + math.sin(bb_tilt)*(-0.6), 1.55 + math.cos(bb_tilt)*(-0.6) - 0.01), rotation=(bb_tilt, 0, 0), material=mats['aluminum'], collection=col_arch)
    create_cube_mesh("Blackboard_Chalk_Lip", size=(3.66, 0.015, 0.025), location=(-0.15, 4.39 + math.sin(bb_tilt)*(-0.6), 1.55 + math.cos(bb_tilt)*(-0.6) + 0.01), rotation=(bb_tilt, 0, 0), material=mats['aluminum'], collection=col_arch)

    # Chalk Pieces and Felt Erasers on the tray
    create_cube_mesh("Chalk_Eraser_1", size=(0.15, 0.055, 0.03), location=(-0.8, 4.42, 0.965), material=mats['mint_green'], collection=col_props)
    create_cube_mesh("Chalk_Eraser_1_Felt", size=(0.15, 0.055, 0.015), location=(-0.8, 4.42, 0.948), material=mats['chalk_dust'], collection=col_props)
    
    create_cube_mesh("Chalk_Eraser_2", size=(0.15, 0.055, 0.03), location=(0.6, 4.42, 0.965), rotation=(0, 0, math.radians(12)), material=mats['mint_green'], collection=col_props)
    create_cube_mesh("Chalk_Eraser_2_Felt", size=(0.15, 0.055, 0.015), location=(0.6, 4.42, 0.948), rotation=(0, 0, math.radians(12)), material=mats['chalk_dust'], collection=col_props)
    
    chalk_colors = [mats['chalk_dust'], mats['chalk_yellow'], mats['chalk_red'], mats['chalk_dust'], mats['chalk_yellow']]
    for c_i, c_mat in enumerate(chalk_colors):
        cx = -0.3 + c_i * 0.12
        create_cylinder_mesh(f"Chalk_Stub_{c_i}", radius=0.006, depth=0.045, vertices=8, location=(cx, 4.42, 0.955), rotation=(0, math.pi/2, math.radians(random.uniform(-20, 20))), material=c_mat, collection=col_props)

    # 2. Teacher's Dais (Raised Wooden Platform)
    create_cube_mesh("Teacher_Dais", size=(4.2, 0.9, 0.12), location=(-0.15, 4.05, 0.06), material=mats['wainscot'], collection=col_arch)
    create_cube_mesh("Teacher_Dais_Trim", size=(4.22, 0.03, 0.12), location=(-0.15, 3.60, 0.06), material=mats['window_wood'], collection=col_arch)

    # 3. Teacher's Standing Podium / Lectern
    pod_x, pod_y, pod_z = -0.15, 3.95, 0.12
    create_cube_mesh("Podium_Base", size=(0.65, 0.45, 0.04), location=(pod_x, pod_y, pod_z + 0.02), material=mats['wainscot'], collection=col_props)
    create_cube_mesh("Podium_Body", size=(0.55, 0.38, 0.95), location=(pod_x, pod_y, pod_z + 0.50), material=mats['desk_maple'], collection=col_props)
    create_cube_mesh("Podium_Top", size=(0.68, 0.48, 0.03), location=(pod_x, pod_y, pod_z + 1.02), rotation=(math.radians(-10), 0, 0), material=mats['desk_maple'], collection=col_props)
    create_cube_mesh("Podium_Top_Lip", size=(0.68, 0.02, 0.03), location=(pod_x, pod_y - 0.22, pod_z + 0.99), material=mats['wainscot'], collection=col_props)

    # Potted Plant on Podium
    create_cylinder_mesh("Podium_Plant_Pot", radius=0.08, depth=0.12, vertices=12, location=(pod_x + 0.20, pod_y + 0.08, pod_z + 1.09), material=mats['terracotta'], collection=col_props)
    for l_i in range(8):
        l_ang = (l_i / 8) * 2 * math.pi
        lx = pod_x + 0.20 + math.cos(l_ang) * 0.09
        ly = pod_y + 0.08 + math.sin(l_ang) * 0.09
        lz = pod_z + 1.15 - (0.04 if l_i % 2 == 0 else 0.0)
        create_cube_mesh(f"Pothos_Leaf_{l_i}", size=(0.08, 0.06, 0.005), location=(lx, ly, lz), rotation=(math.radians(35 * math.sin(l_ang)), math.radians(35 * math.cos(l_ang)), l_ang), material=mats['plant_leaf'], collection=col_props)

    # 4. Utility Metal Locker in Left Corner
    lock_x, lock_y = -2.85, 4.15
    create_cube_mesh("Utility_Locker", size=(0.45, 0.50, 1.75), location=(lock_x, lock_y, 0.875), material=mats['locker'], collection=col_props)
    create_cylinder_mesh("Locker_Handle", radius=0.01, depth=0.12, vertices=8, location=(lock_x + 0.18, lock_y - 0.26, 0.95), rotation=(0, 0, 0), material=mats['aluminum'], collection=col_props)
    for v_i in range(4):
        create_cube_mesh(f"Locker_Louver_{v_i}", size=(0.25, 0.01, 0.015), location=(lock_x, lock_y - 0.255, 1.55 - v_i * 0.03), material=mats['black_nylon'], collection=col_props)
        
    # Straw Broom & Metal Dustpan
    create_cylinder_mesh("Broom_Pole", radius=0.014, depth=1.35, vertices=10, location=(lock_x - 0.22, lock_y - 0.12, 0.70), rotation=(math.radians(-12), math.radians(8), 0), material=mats['wainscot'], collection=col_props)
    create_cube_mesh("Broom_Bristles", size=(0.18, 0.08, 0.25), location=(lock_x - 0.30, lock_y - 0.12, 0.12), material=mats['desk_maple'], collection=col_props)
    create_cube_mesh("Dustpan_Pan", size=(0.24, 0.22, 0.06), location=(lock_x - 0.26, lock_y + 0.08, 0.08), material=mats['aluminum'], collection=col_props)

    # 5. Wall Clock (Diameter 320mm, Z = 2.65m, hands at 4:10 PM)
    create_cylinder_mesh("Analog_Wall_Clock", radius=0.16, depth=0.04, vertices=32, location=(1.75, 4.47, 2.65), rotation=(math.pi/2, 0, 0), material=mats['clock_face'], collection=col_props)
    create_cylinder_mesh("Clock_Bezel", radius=0.17, depth=0.035, vertices=32, location=(1.75, 4.468, 2.65), rotation=(math.pi/2, 0, 0), material=mats['aluminum'], collection=col_props)

    # 6. Emergency Broadcast Speaker
    create_cube_mesh("Broadcast_Speaker", size=(0.22, 0.08, 0.18), location=(1.25, 4.46, 2.70), material=mats['locker'], collection=col_props)

    # 7. Framed Calligraphy Banner "笑顔" (Smile)
    create_cube_mesh("Frame_Egao", size=(0.54, 0.03, 0.74), location=(2.65, 4.47, 2.65), material=mats['black_nylon'], collection=col_props)
    create_textured_vertical_panel("Poster_Egao", width=0.50, height=0.70, location=(2.65, 4.45, 2.65), material=mats['poster_egao'], collection=col_props)

    # 8. Cultural Festival Countdown Poster "文化祭まで 7日"
    create_textured_vertical_panel("Poster_Countdown", width=0.42, height=0.56, location=(2.15, 4.46, 2.65), material=mats['poster_countdown'], collection=col_props)

    # 9. Duty Roster Table (当番表)
    create_textured_vertical_panel("Poster_Duty", width=0.45, height=0.35, location=(-2.05, 4.46, 2.65), material=mats['poster_duty'], collection=col_props)

    # 10. Student Watercolor Artworks above the chalkboard
    create_textured_vertical_panel("Poster_Art_1", width=0.40, height=0.52, location=(-2.65, 4.46, 2.60), material=mats['art_watercolor_1'], collection=col_props)
    create_textured_vertical_panel("Poster_Art_2", width=0.48, height=0.36, location=(-1.45, 4.46, 2.68), material=mats['art_watercolor_2'], collection=col_props)
    create_textured_vertical_panel("Poster_Art_3", width=0.38, height=0.48, location=(3.15, 4.46, 2.60), material=mats['art_watercolor_1'], collection=col_props)


# ---------------------------------------------------------------------------
# Right Wall Library Bookshelf Suite (300+ Colorful Books & Binders)
# ---------------------------------------------------------------------------

def build_bookshelves_and_library(col_props, col_arch, mats):
    """
    Constructs the East Wall Library Suite (X = +3.35m):
    - 3 Modular Pine Bookshelf Units: each 1.75m W x 0.35m D x 2.25m H (4 tiers each)
    - Densely packed with realistic Japanese textbooks in varied authentic colors, lever-arch A4 binders, horizontal magazine stacks, leaning books, and Bankers Boxes
    - Sliding Hallway Doors
    """
    shelf_positions_y = [2.5, 0.7, -1.1]
    book_palette = [mats['book_navy'], mats['book_red'], mats['book_green'], mats['book_gold'], mats['book_purple'], mats['book_cream'], mats['book_cyan'], mats['book_orange']]
    
    for s_i, sy in enumerate(shelf_positions_y):
        unit_name = f"Bookshelf_Unit_{s_i}"
        create_cube_mesh(f"{unit_name}_SideL", size=(0.35, 0.03, 2.25), location=(3.35, sy - 0.86, 1.125), material=mats['wainscot'], collection=col_props)
        create_cube_mesh(f"{unit_name}_SideR", size=(0.35, 0.03, 2.25), location=(3.35, sy + 0.86, 1.125), material=mats['wainscot'], collection=col_props)
        create_cube_mesh(f"{unit_name}_Top", size=(0.35, 1.75, 0.03), location=(3.35, sy, 2.235), material=mats['wainscot'], collection=col_props)
        create_cube_mesh(f"{unit_name}_Bot", size=(0.35, 1.75, 0.04), location=(3.35, sy, 0.06), material=mats['wainscot'], collection=col_props)
        create_cube_mesh(f"{unit_name}_Back", size=(0.02, 1.72, 2.20), location=(3.51, sy, 1.125), material=mats['desk_maple'], collection=col_props)
        
        # 3 Interior fixed shelves
        tier_z = [0.58, 1.12, 1.66]
        for t_i, tz in enumerate(tier_z):
            create_cube_mesh(f"{unit_name}_Shelf_{t_i}", size=(0.33, 1.70, 0.03), location=(3.35, sy, tz), material=mats['wainscot'], collection=col_props)

        # Tier 1 (Bottom, Z = 0.08m): Horizontal magazine stacks & thick reference volumes
        for stk in range(5):
            stk_mat = book_palette[(stk + s_i * 3) % len(book_palette)]
            create_cube_mesh(f"{unit_name}_T1_Stack1_{stk}", size=(0.28, 0.22, 0.04), location=(3.33, sy - 0.62, 0.10 + stk * 0.042), material=stk_mat, collection=col_props)
        for stk in range(6):
            create_cube_mesh(f"{unit_name}_T1_Stack2_{stk}", size=(0.26, 0.20, 0.035), location=(3.33, sy - 0.32, 0.10 + stk * 0.038), material=mats['cardboard'], collection=col_props)
        for b in range(18):
            bx = 3.33
            by = sy - 0.12 + b * 0.046
            bz = 0.08 + 0.18
            b_mat = book_palette[(b + s_i * 2) % len(book_palette)]
            create_cube_mesh(f"{unit_name}_T1_Book_{b}", size=(0.24, 0.040, 0.36), location=(bx, by, bz), material=b_mat, collection=col_props)

        # Tier 2 (Z = 0.61m): A4 Lever-Arch Binders with spine labels
        for bind in range(22):
            bx = 3.33
            by = sy - 0.78 + bind * 0.070
            bz = 0.61 + 0.18
            bind_mat = book_palette[(bind + s_i * 4) % len(book_palette)]
            b_obj = create_cube_mesh(f"{unit_name}_T2_Binder_{bind}", size=(0.26, 0.064, 0.36), location=(bx, by, bz), material=bind_mat, collection=col_props)
            if bind in [6, 14]:
                b_obj.rotation_euler = Euler((0, math.radians(random.choice([-8, 8])), 0))

        # Tier 3 (Z = 1.15m): Japanese High School Textbooks (B5 format)
        curr_y = sy - 0.80
        b_idx = 0
        while curr_y < sy + 0.76:
            b_thickness = random.uniform(0.022, 0.045)
            b_height = random.uniform(0.24, 0.28)
            b_depth = random.uniform(0.18, 0.22)
            bx = 3.33
            bz = 1.15 + b_height / 2.0
            
            tilt = 0
            if b_idx % 7 == 6:
                tilt = math.radians(random.choice([-10, 10]))
                
            textbook_mat = book_palette[(b_idx + s_i * 5) % len(book_palette)]
            create_cube_mesh(f"{unit_name}_T3_Book_{b_idx}", size=(b_depth, b_thickness, b_height), location=(bx, curr_y + b_thickness/2.0, bz), rotation=(0, tilt, 0), material=textbook_mat, collection=col_props)
            curr_y += b_thickness + (0.02 if tilt != 0 else 0.002)
            b_idx += 1

        # Tier 4 (Top of unit, Z = 2.25m): 3 White Bankers Boxes & Rolled Maps
        for bb in range(3):
            create_cube_mesh(f"{unit_name}_BankersBox_{bb}", size=(0.32, 0.42, 0.28), location=(3.33, sy - 0.52 + bb * 0.46, 2.40), material=mats['cardboard'], collection=col_props)
        create_cylinder_mesh(f"{unit_name}_RolledMap", radius=0.035, depth=0.65, vertices=12, location=(3.33, sy + 0.62, 2.28), rotation=(math.pi/2, 0, 0), material=mats['plaster'], collection=col_props)

    # Corridor Sliding Doors
    for d_idx, dy in enumerate([-3.0, -4.0]):
        create_cube_mesh(f"Corridor_Door_{d_idx}_Frame", size=(0.06, 0.95, 2.2), location=(3.60, dy, 1.1), material=mats['wainscot'], collection=col_arch)
        create_cube_mesh(f"Corridor_Door_{d_idx}_Glass", size=(0.02, 0.80, 1.8), location=(3.60, dy, 1.1), material=mats['window_glass'], collection=col_arch)


# ---------------------------------------------------------------------------
# Student Desks, Chairs & 1:3:25 Storytelling Hierarchy
# ---------------------------------------------------------------------------

def build_student_furniture_and_props(col_furniture, col_props, mats):
    """
    Constructs 24 JIS Standard Class Desks and Chairs:
    - 4 columns x 6 rows with center aisle
    - Realistic bent plywood desktop, pencil groove, tubular steel legs, wire storage basket
    - Steam-bent beech chairs with nickel rivets, black glides
    - Hero Desk (Desk 3-3): open sketchbook with manga art & festival notes, pastel mint pencil case with pens/highlighters, Tombow eraser & crumbs, water bottle, hanging navy school bag with plush mascot
    """
    col_x = [-2.1, -0.9, +0.6, +1.8]
    row_y = [+2.4, +1.2, 0.0, -1.2, -2.4, -3.4]

    for r_i, ry in enumerate(row_y):
        for c_i, cx in enumerate(col_x):
            is_hero = (r_i == 2 and c_i == 2)
            is_p1_athletic = (r_i == 0 and c_i == 1)
            is_p2_cram = (r_i == 1 and c_i == 3)
            is_p3_festival = (r_i == 3 and c_i == 0)
            
            jit_x = 0.0 if is_hero else random.uniform(-0.02, 0.02)
            jit_y = 0.0 if is_hero else random.uniform(-0.02, 0.02)
            jit_rot = 0.0 if is_hero else math.radians(random.uniform(-1.5, 1.5))
            
            dx = cx + jit_x
            dy = ry + jit_y
            
            desk_name = f"Desk_R{r_i}_C{c_i}"
            
            # Desktop (18mm curved maple plywood top at Z = 0.70m)
            create_cube_mesh(f"{desk_name}_Top", size=(0.65, 0.45, 0.02), location=(dx, dy, 0.69), rotation=(0, 0, jit_rot), material=mats['desk_maple'], collection=col_furniture)
            create_cube_mesh(f"{desk_name}_Pencil_Groove", size=(0.40, 0.015, 0.006), location=(dx, dy - 0.18, 0.701), rotation=(0, 0, jit_rot), material=mats['wainscot'], collection=col_furniture)
            
            # 4 Tubular Steel Legs
            leg_offsets = [(-0.28, -0.18), (0.28, -0.18), (-0.28, 0.18), (0.28, 0.18)]
            for l_idx, (lx, ly) in enumerate(leg_offsets):
                cos_r, sin_r = math.cos(jit_rot), math.sin(jit_rot)
                rx_pos = dx + lx * cos_r - ly * sin_r
                ry_pos = dy + lx * sin_r + ly * cos_r
                
                create_cylinder_mesh(f"{desk_name}_Leg_{l_idx}", radius=0.013, depth=0.68, vertices=10, location=(rx_pos, ry_pos, 0.34), material=mats['desk_steel'], collection=col_furniture)
                create_cylinder_mesh(f"{desk_name}_Foot_{l_idx}", radius=0.016, depth=0.02, vertices=10, location=(rx_pos, ry_pos, 0.01), material=mats['black_nylon'], collection=col_furniture)

            # Under-desk storage tray
            create_cube_mesh(f"{desk_name}_Basket", size=(0.54, 0.36, 0.015), location=(dx, dy, 0.56), rotation=(0, 0, jit_rot), material=mats['desk_steel'], collection=col_furniture)
            
            # Bilateral bag hooks
            for h_side, h_x_off in [("L", -0.30), ("R", 0.30)]:
                create_cylinder_mesh(f"{desk_name}_Hook_{h_side}", radius=0.005, depth=0.05, vertices=8, location=(dx + h_x_off, dy, 0.60), rotation=(math.pi/2, 0, 0), material=mats['desk_steel'], collection=col_furniture)

            # Chair Setup
            chair_name = f"Chair_R{r_i}_C{c_i}"
            c_pull = -0.46 if is_hero else -0.46 + random.uniform(-0.08, 0.04)
            c_rot = jit_rot + (0.0 if is_hero else math.radians(random.uniform(-5.0, 5.0)))
            
            ch_x = dx
            ch_y = dy + c_pull
            
            create_cube_mesh(f"{chair_name}_Seat", size=(0.38, 0.38, 0.016), location=(ch_x, ch_y, 0.412), rotation=(0, 0, c_rot), material=mats['chair_plywood'], collection=col_furniture)
            create_cube_mesh(f"{chair_name}_Backrest", size=(0.38, 0.016, 0.16), location=(ch_x, ch_y - 0.18, 0.74), rotation=(math.radians(6), 0, c_rot), material=mats['chair_plywood'], collection=col_furniture)
            
            ch_leg_offsets = [(-0.16, -0.15), (0.16, -0.15), (-0.16, 0.15), (0.16, 0.15)]
            for cl_idx, (clx, cly) in enumerate(ch_leg_offsets):
                cos_cr, sin_cr = math.cos(c_rot), math.sin(c_rot)
                rcx = ch_x + clx * cos_cr - cly * sin_cr
                rcy = ch_y + clx * sin_cr + cly * cos_cr
                
                leg_h = 0.40 if cly > 0 else 0.74
                leg_z = leg_h / 2.0
                create_cylinder_mesh(f"{chair_name}_Leg_{cl_idx}", radius=0.011, depth=leg_h, vertices=10, location=(rcx, rcy, leg_z), material=mats['desk_steel'], collection=col_furniture)
                create_cylinder_mesh(f"{chair_name}_Glide_{cl_idx}", radius=0.014, depth=0.02, vertices=10, location=(rcx, rcy, 0.01), material=mats['black_nylon'], collection=col_furniture)

            # Props Assignment
            if is_hero:
                # HERO DESK (Desk 3-3)
                create_textured_horizontal_panel("Hero_Open_Sketchbook", width=0.36, length=0.26, location=(dx - 0.06, dy - 0.02, 0.702), rotation=(0, 0, math.radians(-4)), material=mats['hero_notebook'], collection=col_props)
                create_cube_mesh("Hero_Pen_Case", size=(0.20, 0.07, 0.04), location=(dx + 0.18, dy + 0.08, 0.72), rotation=(0, 0, math.radians(22)), material=mats['mint_green'], collection=col_props)
                create_cylinder_mesh("Hero_Plush_Charm", radius=0.016, depth=0.02, vertices=10, location=(dx + 0.10, dy + 0.12, 0.71), material=mats['white_plastic'], collection=col_props)
                
                create_cylinder_mesh("Hero_Pen_Micron", radius=0.005, depth=0.14, vertices=8, location=(dx + 0.14, dy + 0.02, 0.705), rotation=(0, math.pi/2, math.radians(35)), material=mats['black_nylon'], collection=col_props)
                create_cylinder_mesh("Hero_Highlighter_Pink", radius=0.007, depth=0.13, vertices=8, location=(dx + 0.16, dy - 0.04, 0.705), rotation=(0, math.pi/2, math.radians(15)), material=mats['notebook_pink'], collection=col_props)
                create_cylinder_mesh("Hero_Mechanical_Pencil", radius=0.005, depth=0.145, vertices=8, location=(dx + 0.02, dy - 0.14, 0.705), rotation=(0, math.pi/2, math.radians(-25)), material=mats['desk_steel'], collection=col_props)
                
                create_cube_mesh("Hero_Tombow_Eraser", size=(0.045, 0.02, 0.012), location=(dx + 0.12, dy - 0.12, 0.706), rotation=(0, 0, math.radians(18)), material=mats['white_plastic'], collection=col_props)
                create_cylinder_mesh("Hero_Water_Bottle", radius=0.034, depth=0.19, vertices=16, location=(dx + 0.22, dy - 0.08, 0.795), material=mats['mint_green'], collection=col_props)
                create_cylinder_mesh("Hero_Bottle_Cap", radius=0.035, depth=0.03, vertices=16, location=(dx + 0.22, dy - 0.08, 0.90), material=mats['white_plastic'], collection=col_props)
                create_cube_mesh("Hero_School_Bag", size=(0.14, 0.38, 0.28), location=(dx - 0.34, dy, 0.42), rotation=(math.radians(6), math.radians(-4), 0), material=mats['navy_leather'], collection=col_props)

            elif is_p1_athletic:
                create_cylinder_mesh("P1_Sports_Duffel", radius=0.14, depth=0.48, vertices=14, location=(dx - 0.32, dy - 0.15, 0.14), rotation=(math.pi/2, 0, math.radians(18)), material=mats['notebook_pink'], collection=col_props)
                create_cube_mesh("P1_Sports_Towel", size=(0.28, 0.18, 0.015), location=(dx - 0.12, dy + 0.04, 0.708), rotation=(0, 0, math.radians(-8)), material=mats['plaster'], collection=col_props)
                create_cylinder_mesh("P1_Thermal_Flask", radius=0.036, depth=0.22, vertices=14, location=(dx + 0.18, dy + 0.08, 0.81), material=mats['aluminum'], collection=col_props)

            elif is_p2_cram:
                create_cube_mesh("P2_RefBook_1", size=(0.19, 0.26, 0.045), location=(dx - 0.12, dy + 0.02, 0.723), material=mats['book_navy'], collection=col_props)
                create_cube_mesh("P2_RefBook_2", size=(0.18, 0.25, 0.040), location=(dx - 0.11, dy + 0.02, 0.765), material=mats['book_red'], collection=col_props)
                create_cube_mesh("P2_Stopwatch", size=(0.06, 0.06, 0.02), location=(dx + 0.15, dy + 0.10, 0.71), material=mats['black_nylon'], collection=col_props)
                create_cylinder_mesh("P2_Pencil", radius=0.004, depth=0.14, vertices=8, location=(dx + 0.12, dy - 0.05, 0.705), rotation=(0, math.pi/2, math.radians(10)), material=mats['desk_steel'], collection=col_props)

            elif is_p3_festival:
                create_textured_horizontal_panel("P3_Cutting_Mat", width=0.32, length=0.24, location=(dx - 0.06, dy, 0.702), material=mats['cutting_mat'], collection=col_props)
                create_cube_mesh("P3_Steel_Ruler", size=(0.30, 0.03, 0.003), location=(dx - 0.06, dy - 0.08, 0.706), material=mats['aluminum'], collection=col_props)
                create_cube_mesh("P3_Cutter_Knife", size=(0.14, 0.02, 0.012), location=(dx + 0.16, dy + 0.06, 0.708), material=mats['chalk_yellow'], collection=col_props)
                create_cube_mesh("P3_Origami_1", size=(0.12, 0.12, 0.002), location=(dx + 0.14, dy - 0.06, 0.704), material=mats['notebook_pink'], collection=col_props)
                create_cube_mesh("P3_Origami_2", size=(0.12, 0.12, 0.002), location=(dx + 0.16, dy - 0.04, 0.706), material=mats['notebook_blue'], collection=col_props)

            else:
                # Contextual Desk Dressing
                if random.random() < 0.70:
                    nb_col = random.choice(["blue", "green", "orange", "pink"])
                    nb_x = dx + random.uniform(-0.12, 0.12)
                    nb_y = dy + random.uniform(-0.05, 0.08)
                    nb_rot = math.radians(random.uniform(-15, 15))
                    create_textured_horizontal_panel(f"Context_NB_{r_i}_{c_i}", width=0.18, length=0.25, location=(nb_x, nb_y, 0.702), rotation=(0, 0, nb_rot), material=mats[f'notebook_{nb_col}'], collection=col_props)
                    
                if random.random() < 0.50:
                    pc_x = dx + random.uniform(0.10, 0.20)
                    pc_y = dy + random.uniform(0.04, 0.12)
                    pc_rot = math.radians(random.uniform(-25, 25))
                    pc_mat = random.choice([mats['mint_green'], mats['white_plastic'], mats['navy_leather'], mats['desk_steel']])
                    create_cube_mesh(f"Context_PC_{r_i}_{c_i}", size=(0.18, 0.06, 0.03), location=(pc_x, pc_y, 0.715), rotation=(0, 0, pc_rot), material=pc_mat, collection=col_props)

                if random.random() < 0.40:
                    bot_x = dx + random.choice([-0.22, 0.22])
                    bot_y = dy + random.uniform(-0.08, 0.12)
                    bot_mat = random.choice([mats['mint_green'], mats['white_plastic'], mats['aluminum']])
                    create_cylinder_mesh(f"Context_Bottle_{r_i}_{c_i}", radius=0.032, depth=0.18, vertices=12, location=(bot_x, bot_y, 0.79), material=bot_mat, collection=col_props)

                if random.random() < 0.30:
                    create_cube_mesh(f"Context_Bag_{r_i}_{c_i}", size=(0.12, 0.36, 0.26), location=(dx - 0.34, dy, 0.42), material=mats['navy_leather'], collection=col_props)


# ---------------------------------------------------------------------------
# Exterior Courtyard & Opposing School Wing
# ---------------------------------------------------------------------------

def build_courtyard_and_exterior(col_ext, mats):
    """
    Constructs the exterior courtyard visible through the West windows:
    - Concrete walkway, gravel borders, granite kerbs
    - Opposing 2-storey school building wing with ribbon windows (shadow-free)
    - Golden Ginkgo Biloba trees & Scarlet Japanese Maple (shadow-free foliage for direct sun)
    - Sky Backdrop plane
    """
    # 1. Sky Backdrop Plane (Shadow-free)
    create_textured_vertical_panel("Sky_Backdrop", width=42.0, height=22.0, location=(-30.0, 0, 10.0), rotation=(0, 0, math.pi/2), material=mats['sky_backdrop'], collection=col_ext, shadow_caster=False)

    # 2. Courtyard Ground
    create_cube_mesh("Courtyard_Ground", size=(25.0, 30.0, 0.2), location=(-16.0, 0, -0.1), material=mats['ext_concrete'], collection=col_ext)
    create_cube_mesh("Courtyard_Walkway", size=(4.0, 24.0, 0.05), location=(-5.8, 0, 0.025), material=mats['ext_pavement'], collection=col_ext)
    create_cube_mesh("Courtyard_Lawn", size=(12.0, 24.0, 0.04), location=(-14.0, 0, 0.02), material=mats['ext_grass'], collection=col_ext)

    # 3. Opposing School Building Wing (Shadow-free to let afternoon sun flood in)
    bldg_x = -24.0
    create_cube_mesh("School_Wing_Main", size=(6.0, 36.0, 6.0), location=(bldg_x, 0, 3.0), material=mats['ext_concrete'], collection=col_ext, shadow_caster=False)
    
    for fl in range(2):
        fl_z = 1.0 + fl * 2.8
        create_cube_mesh(f"School_Wing_Ribbon_Glass_{fl}", size=(0.2, 32.0, 1.2), location=(bldg_x + 3.02, 0, fl_z + 0.6), material=mats['window_glass'], collection=col_ext, shadow_caster=False)
        for my in range(-15, 16, 3):
            create_cube_mesh(f"School_Wing_Mullion_{fl}_{my}", size=(0.3, 0.08, 1.2), location=(bldg_x + 3.03, my, fl_z + 0.6), material=mats['desk_steel'], collection=col_ext, shadow_caster=False)
        create_cube_mesh(f"School_Wing_Canopy_{fl}", size=(1.0, 34.0, 0.15), location=(bldg_x + 3.4, 0, fl_z + 1.3), material=mats['ext_concrete'], collection=col_ext, shadow_caster=False)

    # 4. Courtyard Trees (Golden Ginkgo & Maple - shadow-free foliage)
    create_cylinder_mesh("Tree_Ginkgo_1_Trunk", radius=0.18, depth=5.0, vertices=14, location=(-7.5, 4.2, 2.5), material=mats['wainscot'], collection=col_ext, shadow_caster=False)
    for c_i, (cz, cr, cy_off) in enumerate([(3.8, 2.0, 0.0), (4.8, 2.4, 0.2), (5.8, 2.0, -0.1), (6.6, 1.4, 0.1)]):
        create_cylinder_mesh(f"Tree_Ginkgo_1_Canopy_{c_i}", radius=cr, depth=1.4, vertices=16, location=(-7.5, 4.2 + cy_off, cz), rotation=(random.uniform(-0.1, 0.1), random.uniform(-0.1, 0.1), 0), material=mats['ext_ginkgo_leaf'], collection=col_ext, shadow_caster=False)

    create_cylinder_mesh("Tree_Ginkgo_2_Trunk", radius=0.18, depth=5.0, vertices=14, location=(-7.8, -4.2, 2.5), material=mats['wainscot'], collection=col_ext, shadow_caster=False)
    for c_i, (cz, cr, cy_off) in enumerate([(3.8, 2.0, 0.0), (4.8, 2.4, -0.2), (5.8, 2.0, 0.1), (6.6, 1.4, -0.1)]):
        create_cylinder_mesh(f"Tree_Ginkgo_2_Canopy_{c_i}", radius=cr, depth=1.4, vertices=16, location=(-7.8, -4.2 + cy_off, cz), rotation=(random.uniform(-0.1, 0.1), random.uniform(-0.1, 0.1), 0), material=mats['ext_ginkgo_leaf'], collection=col_ext, shadow_caster=False)

    create_cylinder_mesh("Tree_Maple_Trunk", radius=0.14, depth=3.2, vertices=12, location=(-10.0, 1.0, 1.6), material=mats['wainscot'], collection=col_ext, shadow_caster=False)
    for c_i, (cz, cr) in enumerate([(2.4, 1.6), (3.4, 2.0), (4.2, 1.4)]):
        create_cylinder_mesh(f"Tree_Maple_Canopy_{c_i}", radius=cr, depth=1.2, vertices=14, location=(-10.0, 1.0, cz), rotation=(random.uniform(-0.1, 0.1), random.uniform(-0.1, 0.1), 0), material=mats['ext_maple_leaf'], collection=col_ext, shadow_caster=False)

    # 5. Courtyard Wooden Bench
    bench_x, bench_y = -6.2, 1.2
    create_cube_mesh("Courtyard_Bench_Seat", size=(0.50, 1.6, 0.04), location=(bench_x, bench_y, 0.44), material=mats['wainscot'], collection=col_ext)
    create_cube_mesh("Courtyard_Bench_Back", size=(0.04, 1.6, 0.40), location=(bench_x - 0.22, bench_y, 0.72), material=mats['wainscot'], collection=col_ext)
    for bly in [-0.65, 0.65]:
        create_cube_mesh(f"Bench_Leg_{bly}", size=(0.48, 0.05, 0.42), location=(bench_x, bench_y + bly, 0.21), material=mats['desk_steel'], collection=col_ext)


# ---------------------------------------------------------------------------
# Lighting, Light Portals & Atmospheric Volumetrics
# ---------------------------------------------------------------------------

def setup_lighting_and_atmosphere(col_light):
    """
    Sets up the golden hour lighting pipeline:
    - Directional Sun Key Light: Shining from South-West (+X, +Y, -Z) straight into the classroom
    - Periwinkle Sky Dome Ambient
    - Soft warm floor bounce fill
    - 4 Window Light Portals
    - Micro dust motes
    """
    # 1. Directional Sun Key Light
    sun_elev = math.radians(24.5)
    sun_dir = Vector((math.cos(sun_elev) * 0.94, math.cos(sun_elev) * 0.34, -math.sin(sun_elev))).normalized()
    
    sun_data = bpy.data.lights.new(name="Sun_Golden_Hour", type='SUN')
    sun_data.energy = 32.0
    sun_data.color = (1.0, 0.75, 0.38) # Warm 2750K amber-gold
    sun_data.angle = math.radians(1.2)
    
    sun_obj = bpy.data.objects.new("Sun_Golden_Hour", sun_data)
    col_light.objects.link(sun_obj)
    
    # Orient Blender sun emission (-Z) towards sun_dir
    sun_obj.rotation_euler = sun_dir.to_track_quat('-Z', 'Y').to_euler()

    # 2. World Background Sky Light
    world = bpy.context.scene.world
    if not world:
        world = bpy.data.worlds.new("World_Golden_Hour")
        bpy.context.scene.world = world
    world.use_nodes = True
    w_nodes = world.node_tree.nodes
    w_links = world.node_tree.links
    w_nodes.clear()
    
    w_out = w_nodes.new(type='ShaderNodeOutputWorld')
    w_out.location = (400, 0)
    w_bg = w_nodes.new(type='ShaderNodeBackground')
    w_bg.location = (100, 0)
    w_bg.inputs['Color'].default_value = (0.42, 0.62, 0.88, 1.0)
    w_bg.inputs['Strength'].default_value = 0.95
    w_links.new(w_bg.outputs['Background'], w_out.inputs['Surface'])

    # 3. Soft Warm Interior Bounce Light
    bounce_data = bpy.data.lights.new(name="Light_Floor_Bounce", type='AREA')
    bounce_data.shape = 'RECTANGLE'
    bounce_data.size = 5.5
    bounce_data.size_y = 7.5
    bounce_data.energy = 22.0
    bounce_data.color = (1.0, 0.76, 0.48)
    
    bounce_obj = bpy.data.objects.new("Light_Floor_Bounce", bounce_data)
    bounce_obj.location = Vector((0.0, 0.0, 0.15))
    bounce_obj.rotation_euler = Euler((math.pi, 0, 0))
    col_light.objects.link(bounce_obj)

    # 4. Window Light Portals on the 4 Window Bays
    bay_centers = [-3.375, -1.125, 1.125, 3.375]
    for idx, by in enumerate(bay_centers):
        portal_data = bpy.data.lights.new(name=f"Light_Portal_Bay_{idx}", type='AREA')
        portal_data.shape = 'RECTANGLE'
        portal_data.size = 2.1
        portal_data.size_y = 2.2
        if hasattr(portal_data, 'cycles'):
            portal_data.cycles.is_portal = True
        
        portal_obj = bpy.data.objects.new(f"Light_Portal_Bay_{idx}", portal_data)
        portal_obj.location = Vector((-3.58, by, 1.95))
        portal_obj.rotation_euler = Euler((0, math.pi/2, 0))
        col_light.objects.link(portal_obj)

    # 5. Micro Dust Motes
    mote_mat = make_pbr_material("Mat_Dust_Mote", (1.0, 0.90, 0.65, 1.0), roughness=0.1, emission=(1.0, 0.85, 0.55, 1.0), emission_strength=1.4)
    
    dust_bm = bmesh.new()
    for _ in range(75):
        mx = random.uniform(-2.6, 1.2)
        my = random.uniform(-2.2, 2.8)
        mz = random.uniform(0.4, 2.4)
        rad = random.uniform(0.0015, 0.0035)
        bmesh.ops.create_icosphere(dust_bm, subdivisions=1, radius=rad, matrix=Matrix.Translation((mx, my, mz)))
        
    dust_mesh = bpy.data.meshes.new("Dust_Motes_mesh")
    dust_bm.to_mesh(dust_mesh)
    dust_bm.free()
    
    dust_obj = bpy.data.objects.new("Dust_Motes", dust_mesh)
    col_light.objects.link(dust_obj)
    dust_obj.data.materials.append(mote_mat)


# ---------------------------------------------------------------------------
# Camera & Optical Setup
# ---------------------------------------------------------------------------

def setup_camera():
    """
    Sets up camera matching the reference framing:
    - Seated eye-height in back-right quadrant: X = 1.45m, Y = -3.95m, Z = 1.22m
    - Looking down center aisle towards blackboard, right bookshelf, and left window wall
    - 28mm focal length capturing windows, desks, board, and bookshelf suite
    """
    cam_data = bpy.data.cameras.new("Classroom_Main_Camera")
    cam_data.lens = 28.0
    cam_data.sensor_width = 36.0
    cam_data.clip_start = 0.1
    cam_data.clip_end = 200.0
    
    cam_data.dof.use_dof = True
    cam_data.dof.focus_distance = 3.80
    cam_data.dof.aperture_fstop = 3.5
    
    cam_obj = bpy.data.objects.new("Main_Camera", cam_data)
    bpy.context.scene.collection.objects.link(cam_obj)
    bpy.context.scene.camera = cam_obj
    
    cam_obj.location = Vector((1.45, -3.95, 1.22))
    
    target = Vector((0.15, 1.35, 1.32))
    direction = target - cam_obj.location
    rot_quat = direction.to_track_quat('-Z', 'Y')
    cam_obj.rotation_euler = rot_quat.to_euler()
    
    # AgX Color Management
    bpy.context.scene.display_settings.display_device = 'sRGB'
    bpy.context.scene.view_settings.view_transform = 'AgX'
    bpy.context.scene.view_settings.look = 'AgX - Medium High Contrast'
    bpy.context.scene.view_settings.exposure = 0.10
    
    return cam_obj


# ---------------------------------------------------------------------------
# Main Scene Builder Orchestration
# ---------------------------------------------------------------------------

def build_golden_hour_classroom():
    """Main build function to create the complete classroom environment."""
    print("Starting Golden Hour Classroom build...")
    clear_scene()
    
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_furniture = st.ensure_collection("ENV_FURNITURE")
    col_props = st.ensure_collection("ENV_PROPS")
    col_ext = st.ensure_collection("ENV_COURTYARD")
    col_light = st.ensure_collection("ENV_LIGHTING")
    
    print("Building materials...")
    mats = setup_all_materials()
    
    print("Building architectural shell...")
    build_classroom_architecture(col_arch, mats)
    
    print("Building front wall core...")
    build_front_wall_core(col_arch, col_props, mats)
    
    print("Building bookshelves and library...")
    build_bookshelves_and_library(col_props, col_arch, mats)
    
    print("Building desks, chairs, and storytelling props...")
    build_student_furniture_and_props(col_furniture, col_props, mats)
    
    print("Building courtyard and exterior context...")
    build_courtyard_and_exterior(col_ext, mats)
    
    print("Setting up lighting and atmosphere...")
    setup_lighting_and_atmosphere(col_light)
    
    print("Setting up camera...")
    cam = setup_camera()
    
    st.summary()
    print("Exporting scene.blend...")
    st.export_blend("scene.blend")
    print("Scene build complete and saved to scene.blend!")


if __name__ == "__main__":
    build_golden_hour_classroom()
