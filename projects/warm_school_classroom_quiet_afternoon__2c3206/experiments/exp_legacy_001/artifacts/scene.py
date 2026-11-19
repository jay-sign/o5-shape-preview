import os
import math
import random
import bpy
import bmesh
from mathutils import Vector, Euler, Matrix
import shape_tools as st

# ==============================================================================
# CONFIGURATION & CONSTANTS
# ==============================================================================
SEED = 42
random.seed(SEED)

TEXTURES_DIR = os.path.abspath("textures")

# Classroom dimensions (MEXT standard: 7.0m x 9.0m x 3.0m)
ROOM_WIDTH = 7.00    # X axis: -3.50m to +3.50m
ROOM_DEPTH = 9.00    # Y axis: -4.50m to +4.50m
ROOM_HEIGHT = 3.00   # Z axis: 0.00m to +3.00m

WAINSCOT_HEIGHT = 0.90
BASEBOARD_HEIGHT = 0.06
CHAIR_RAIL_HEIGHT = 0.045

# ==============================================================================
# MATERIAL FACTORY
# ==============================================================================
def create_node_material(name):
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    node_out = nodes.new(type="ShaderNodeOutputMaterial")
    node_out.location = (400, 0)
    
    node_bsdf = nodes.new(type="ShaderNodeBsdfPrincipled")
    node_bsdf.location = (0, 0)
    links.new(node_bsdf.outputs["BSDF"], node_out.inputs["Surface"])
    
    return mat, nodes, links, node_bsdf

def get_or_load_image(filename):
    path = os.path.join(TEXTURES_DIR, filename)
    if not os.path.exists(path):
        print(f"Warning: Texture file {path} does not exist.")
        return None
    for img in bpy.data.images:
        if img.filepath == path or img.name == filename:
            return img
    return bpy.data.images.load(path)

def setup_materials():
    mats = {}
    
    # 1. Parquet Floor (Honey Amber Oak 5-slat basketweave)
    mat_floor, nodes, links, bsdf = create_node_material("Mat_Parquet_Floor")
    tex_floor = get_or_load_image("parquet_floor.png")
    if tex_floor:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_floor
        n_tex.location = (-600, 0)
        
        n_coord = nodes.new(type="ShaderNodeTexCoord")
        n_coord.location = (-1000, 0)
        n_map = nodes.new(type="ShaderNodeMapping")
        n_map.location = (-800, 0)
        n_map.inputs["Scale"].default_value = (3.5, 4.5, 1.0)
        
        links.new(n_coord.outputs["UV"], n_map.inputs["Vector"])
        links.new(n_map.outputs["Vector"], n_tex.inputs["Vector"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        
        n_bump = nodes.new(type="ShaderNodeBump")
        n_bump.location = (-250, -200)
        n_bump.inputs["Strength"].default_value = 0.08
        n_bump.inputs["Distance"].default_value = 0.03
        links.new(n_tex.outputs["Color"], n_bump.inputs["Height"])
        links.new(n_bump.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.84, 0.60, 0.34, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.20
    bsdf.inputs["Specular IOR Level"].default_value = 0.90
    mats["floor"] = mat_floor
    
    # 2. Plaster Wall (Ivory Stucco #F2EFEB)
    mat_plaster, nodes, links, bsdf = create_node_material("Mat_Plaster_Wall")
    bsdf.inputs["Base Color"].default_value = (0.95, 0.93, 0.89, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.78
    n_noise = nodes.new(type="ShaderNodeTexNoise")
    n_noise.location = (-500, -100)
    n_noise.inputs["Scale"].default_value = 120.0
    n_noise.inputs["Detail"].default_value = 4.0
    n_bump = nodes.new(type="ShaderNodeBump")
    n_bump.location = (-250, -100)
    n_bump.inputs["Strength"].default_value = 0.02
    links.new(n_noise.outputs["Fac"], n_bump.inputs["Height"])
    links.new(n_bump.outputs["Normal"], bsdf.inputs["Normal"])
    mats["plaster"] = mat_plaster
    
    # 3. Hinoki / Cedar Wainscot Wood (Vertical slats)
    mat_hinoki, nodes, links, bsdf = create_node_material("Mat_Hinoki_Wainscot")
    tex_hinoki = get_or_load_image("wood_hinoki.png")
    if tex_hinoki:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_hinoki
        n_tex.location = (-500, 0)
        n_coord = nodes.new(type="ShaderNodeTexCoord")
        n_coord.location = (-900, 0)
        n_map = nodes.new(type="ShaderNodeMapping")
        n_map.location = (-700, 0)
        n_map.inputs["Scale"].default_value = (2.0, 1.0, 1.0)
        links.new(n_coord.outputs["UV"], n_map.inputs["Vector"])
        links.new(n_map.outputs["Vector"], n_tex.inputs["Vector"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.88, 0.65, 0.40, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.35
    mats["hinoki"] = mat_hinoki
    
    # 4. Dark Stained Baseboard / Chair Rail Trim
    mat_trim, nodes, links, bsdf = create_node_material("Mat_Dark_Wood_Trim")
    bsdf.inputs["Base Color"].default_value = (0.35, 0.22, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.40
    mats["trim"] = mat_trim

    # 5. Acoustic Ceiling Tile
    mat_ceil, nodes, links, bsdf = create_node_material("Mat_Ceiling_Tile")
    tex_ceil = get_or_load_image("ceiling_tile.png")
    if tex_ceil:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_ceil
        n_tex.location = (-600, 0)
        n_coord = nodes.new(type="ShaderNodeTexCoord")
        n_coord.location = (-1000, 0)
        n_map = nodes.new(type="ShaderNodeMapping")
        n_map.location = (-800, 0)
        n_map.inputs["Scale"].default_value = (11.66, 15.0, 1.0)
        links.new(n_coord.outputs["UV"], n_map.inputs["Vector"])
        links.new(n_map.outputs["Vector"], n_tex.inputs["Vector"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        n_bump = nodes.new(type="ShaderNodeBump")
        n_bump.location = (-250, -150)
        n_bump.inputs["Strength"].default_value = 0.06
        links.new(n_tex.outputs["Color"], n_bump.inputs["Height"])
        links.new(n_bump.outputs["Normal"], bsdf.inputs["Normal"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.93, 0.92, 0.89, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.85
    mats["ceiling"] = mat_ceil

    # 6. Window Frame (Warm Douglas Fir Timber)
    mat_wframe, nodes, links, bsdf = create_node_material("Mat_Window_Frame")
    bsdf.inputs["Base Color"].default_value = (0.75, 0.54, 0.32, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.32
    mats["window_frame"] = mat_wframe
    
    # 7. Window Float Glass (High-Clarity Architectural Glass)
    mat_glass = bpy.data.materials.new(name="Mat_Window_Glass")
    mat_glass.use_nodes = True
    g_nodes = mat_glass.node_tree.nodes
    g_links = mat_glass.node_tree.links
    g_nodes.clear()
    
    g_out = g_nodes.new(type="ShaderNodeOutputMaterial")
    g_out.location = (500, 0)
    
    g_bsdf = g_nodes.new(type="ShaderNodeBsdfPrincipled")
    g_bsdf.location = (0, 100)
    g_bsdf.inputs["Base Color"].default_value = (0.96, 0.98, 1.0, 1.0)
    g_bsdf.inputs["Roughness"].default_value = 0.01
    g_bsdf.inputs["Transmission Weight"].default_value = 0.98
    g_bsdf.inputs["IOR"].default_value = 1.45
    
    g_trans = g_nodes.new(type="ShaderNodeBsdfTransparent")
    g_trans.location = (0, -150)
    g_trans.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    
    g_lp = g_nodes.new(type="ShaderNodeLightPath")
    g_lp.location = (0, 300)
    
    g_mix = g_nodes.new(type="ShaderNodeMixShader")
    g_mix.location = (260, 0)
    
    g_links.new(g_lp.outputs["Is Shadow Ray"], g_mix.inputs["Fac"])
    g_links.new(g_bsdf.outputs["BSDF"], g_mix.inputs[1])
    g_links.new(g_trans.outputs["BSDF"], g_mix.inputs[2])
    g_links.new(g_mix.outputs["Shader"], g_out.inputs["Surface"])
    mats["glass"] = mat_glass

    # 8. Sheer Linen Curtain
    mat_curtain, nodes, links, bsdf = create_node_material("Mat_Sheer_Curtain")
    bsdf.inputs["Base Color"].default_value = (0.98, 0.97, 0.94, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.60
    bsdf.inputs["Subsurface Weight"].default_value = 0.50
    bsdf.inputs["Subsurface Radius"].default_value = (0.9, 0.8, 0.7)
    bsdf.inputs["Transmission Weight"].default_value = 0.30
    mats["curtain"] = mat_curtain

    # 9. Laminated Beech Desk & Chair Wood (Smooth golden honey finish)
    mat_beech, nodes, links, bsdf = create_node_material("Mat_Desk_Beech")
    tex_wood = get_or_load_image("wood_beech.png")
    if tex_wood:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_wood
        n_tex.location = (-500, 0)
        n_coord = nodes.new(type="ShaderNodeTexCoord")
        n_coord.location = (-900, 0)
        n_map = nodes.new(type="ShaderNodeMapping")
        n_map.location = (-700, 0)
        n_map.inputs["Scale"].default_value = (0.4, 0.4, 0.4)
        links.new(n_coord.outputs["UV"], n_map.inputs["Vector"])
        links.new(n_map.outputs["Vector"], n_tex.inputs["Vector"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.94, 0.74, 0.48, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.18
    bsdf.inputs["Specular IOR Level"].default_value = 0.90
    bsdf.inputs["Coat Weight"].default_value = 0.30
    bsdf.inputs["Coat Roughness"].default_value = 0.10
    mats["beech"] = mat_beech

    # 10. Tubular Steel Frame (Olive Grey Powdercoat #4B4E4A)
    mat_steel, nodes, links, bsdf = create_node_material("Mat_Steel_OliveGrey")
    bsdf.inputs["Base Color"].default_value = (0.32, 0.34, 0.31, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.45
    mats["steel_frame"] = mat_steel

    # 11. Rubber Foot Caps / Black Trim
    mat_rubber, nodes, links, bsdf = create_node_material("Mat_Rubber_Black")
    bsdf.inputs["Base Color"].default_value = (0.12, 0.12, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.80
    mats["rubber"] = mat_rubber

    # 12. Blackboard Porcelain & Chalk Art (Vivid chalk colors)
    mat_bb, nodes, links, bsdf = create_node_material("Mat_Blackboard")
    tex_bb = get_or_load_image("blackboard_art.png")
    if tex_bb:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_bb
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.18
    else:
        bsdf.inputs["Base Color"].default_value = (0.09, 0.18, 0.12, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.50
    mats["blackboard"] = mat_bb

    # 13. Clock Face
    mat_clock, nodes, links, bsdf = create_node_material("Mat_Clock_Face")
    tex_clock = get_or_load_image("clock_face.png")
    if tex_clock:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_clock
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.15
    else:
        bsdf.inputs["Base Color"].default_value = (0.95, 0.95, 0.95, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    mats["clock"] = mat_clock

    # 14. Calligraphy Banner
    mat_cal, nodes, links, bsdf = create_node_material("Mat_Calligraphy_Banner")
    tex_cal = get_or_load_image("calligraphy_banner.png")
    if tex_cal:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_cal
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.10
    bsdf.inputs["Roughness"].default_value = 0.75
    mats["calligraphy"] = mat_cal

    # 15. Bulletin Posters
    mat_posters, nodes, links, bsdf = create_node_material("Mat_Bulletin_Posters")
    tex_posters = get_or_load_image("bulletin_posters.png")
    if tex_posters:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_posters
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.10
    bsdf.inputs["Roughness"].default_value = 0.65
    mats["posters"] = mat_posters

    # 16. Cardboard Festival Banner ("3-B 喫茶店")
    mat_banner, nodes, links, bsdf = create_node_material("Mat_Cardboard_Banner")
    tex_banner = get_or_load_image("cardboard_banner.png")
    if tex_banner:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_banner
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.70
    mats["cardboard_banner"] = mat_banner

    # 17. Cutting Mat (Olfa A3)
    mat_cmat, nodes, links, bsdf = create_node_material("Mat_Cutting_Mat")
    tex_cmat = get_or_load_image("cutting_mat.png")
    if tex_cmat:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_cmat
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.40
    mats["cutting_mat"] = mat_cmat

    # 18. Sketchbook Pages (Mascot & Menu)
    mat_sketch, nodes, links, bsdf = create_node_material("Mat_Sketchbook_Pages")
    tex_sketch = get_or_load_image("sketchbook_pages.png")
    if tex_sketch:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_sketch
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.70
    mats["sketchbook"] = mat_sketch

    # 19. Notebook Math
    mat_nb, nodes, links, bsdf = create_node_material("Mat_Notebook_Math")
    tex_nb = get_or_load_image("notebook_math.png")
    if tex_nb:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_nb
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 0.08
    bsdf.inputs["Roughness"].default_value = 0.70
    mats["notebook"] = mat_nb

    # 20. Pocky Box
    mat_pocky, nodes, links, bsdf = create_node_material("Mat_Pocky_Box")
    tex_pocky = get_or_load_image("pocky_box.png")
    if tex_pocky:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_pocky
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.35
    mats["pocky"] = mat_pocky

    # 21. Tea Label (Mugicha)
    mat_tea, nodes, links, bsdf = create_node_material("Mat_Tea_Label")
    tex_tea = get_or_load_image("tea_label.png")
    if tex_tea:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_tea
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.40
    mats["tea_label"] = mat_tea

    # 22. Book Spines
    mat_books, nodes, links, bsdf = create_node_material("Mat_Book_Spines")
    tex_books = get_or_load_image("book_spines.png")
    if tex_books:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_books
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.45
    mats["books"] = mat_books

    # 23. Cleaning Locker Metal (Cream Enamel)
    mat_locker, nodes, links, bsdf = create_node_material("Mat_Cleaning_Locker")
    bsdf.inputs["Base Color"].default_value = (0.88, 0.86, 0.80, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.40
    bsdf.inputs["Roughness"].default_value = 0.38
    mats["locker"] = mat_locker

    # 24. Fluorescent Diffuser Panel (Milky white acrylic)
    mat_fluor, nodes, links, bsdf = create_node_material("Mat_Fluorescent_Diffuser")
    bsdf.inputs["Base Color"].default_value = (0.95, 0.95, 0.94, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.25
    bsdf.inputs["Emission Color"].default_value = (1.0, 1.0, 0.98, 1.0)
    bsdf.inputs["Emission Strength"].default_value = 0.12
    mats["diffuser"] = mat_fluor

    # 25. Aluminum Frame / Trim
    mat_alum, nodes, links, bsdf = create_node_material("Mat_Aluminum")
    bsdf.inputs["Base Color"].default_value = (0.84, 0.84, 0.86, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.95
    bsdf.inputs["Roughness"].default_value = 0.32
    mats["aluminum"] = mat_alum

    # 26. Gold / Brass Metal
    mat_brass, nodes, links, bsdf = create_node_material("Mat_Brass_Gold")
    bsdf.inputs["Base Color"].default_value = (0.94, 0.78, 0.35, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.95
    bsdf.inputs["Roughness"].default_value = 0.25
    mats["brass"] = mat_brass

    # 27. Navy High School Bag
    mat_bag, nodes, links, bsdf = create_node_material("Mat_Navy_School_Bag")
    bsdf.inputs["Base Color"].default_value = (0.12, 0.16, 0.28, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.65
    mats["school_bag"] = mat_bag

    # 28. Wool Knit Cardigan (Beige)
    mat_cardigan, nodes, links, bsdf = create_node_material("Mat_Beige_Cardigan")
    bsdf.inputs["Base Color"].default_value = (0.88, 0.82, 0.72, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.90
    bsdf.inputs["Sheen Weight"].default_value = 0.85
    bsdf.inputs["Sheen Tint"].default_value = (0.95, 0.90, 0.85, 1.0)
    mats["cardigan"] = mat_cardigan

    # 29. Cute Pencil Pouch
    mat_pouch_cute, nodes, links, bsdf = create_node_material("Mat_Pencil_Pouch_Cute")
    tex_pouch = get_or_load_image("pencil_pouch_cute.png")
    if tex_pouch:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_pouch
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
    else:
        bsdf.inputs["Base Color"].default_value = (0.95, 0.75, 0.82, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.55
    mats["pouch_cute"] = mat_pouch_cute

    # 30. Exterior Concrete Annex Facade
    mat_annex, nodes, links, bsdf = create_node_material("Mat_Concrete_Annex")
    bsdf.inputs["Base Color"].default_value = (0.86, 0.86, 0.84, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.75
    mats["annex"] = mat_annex

    # 31. Exterior Gravel Ground
    mat_gravel, nodes, links, bsdf = create_node_material("Mat_Gravel_Ground")
    bsdf.inputs["Base Color"].default_value = (0.76, 0.72, 0.64, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.90
    mats["gravel"] = mat_gravel

    # 32. Plant Leaves (Green Pothos & Foliage)
    mat_plant, nodes, links, bsdf = create_node_material("Mat_Plant_Leaves")
    bsdf.inputs["Base Color"].default_value = (0.28, 0.58, 0.18, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.35
    bsdf.inputs["Subsurface Weight"].default_value = 0.50
    bsdf.inputs["Subsurface Radius"].default_value = (0.5, 0.9, 0.2)
    mats["plant"] = mat_plant

    # 33. Exterior Sky Billboard
    mat_sky, nodes, links, bsdf = create_node_material("Mat_Sky_Billboard")
    tex_sky = get_or_load_image("sky_afternoon.png")
    if tex_sky:
        n_tex = nodes.new(type="ShaderNodeTexImage")
        n_tex.image = tex_sky
        n_tex.location = (-500, 0)
        links.new(n_tex.outputs["Color"], bsdf.inputs["Base Color"])
        links.new(n_tex.outputs["Color"], bsdf.inputs["Emission Color"])
        bsdf.inputs["Emission Strength"].default_value = 1.2
    else:
        bsdf.inputs["Base Color"].default_value = (0.55, 0.78, 1.0, 1.0)
    bsdf.inputs["Roughness"].default_value = 1.0
    mats["sky_billboard"] = mat_sky

    return mats

# ==============================================================================
# GEOMETRY HELPERS (BMESH)
# ==============================================================================
def create_mesh_object(name, collection=None):
    mesh = bpy.data.meshes.new(name + "_Mesh")
    obj = bpy.data.objects.new(name, mesh)
    col = collection if collection else bpy.context.scene.collection
    col.objects.link(obj)
    return obj, mesh

def add_box(bm, center, size, mat_index=0):
    x, y, z = center
    dx, dy, dz = size[0] / 2, size[1] / 2, size[2] / 2
    verts = [
        bm.verts.new((x - dx, y - dy, z - dz)),
        bm.verts.new((x + dx, y - dy, z - dz)),
        bm.verts.new((x + dx, y + dy, z - dz)),
        bm.verts.new((x - dx, y + dy, z - dz)),
        bm.verts.new((x - dx, y - dy, z + dz)),
        bm.verts.new((x + dx, y - dy, z + dz)),
        bm.verts.new((x + dx, y + dy, z + dz)),
        bm.verts.new((x - dx, y + dy, z + dz))
    ]
    faces = [
        bm.faces.new((verts[0], verts[1], verts[2], verts[3])),
        bm.faces.new((verts[4], verts[7], verts[6], verts[5])),
        bm.faces.new((verts[0], verts[4], verts[5], verts[1])),
        bm.faces.new((verts[2], verts[6], verts[7], verts[3])),
        bm.faces.new((verts[1], verts[5], verts[6], verts[2])),
        bm.faces.new((verts[3], verts[7], verts[4], verts[0]))
    ]
    for f in faces:
        f.material_index = mat_index
    return verts, faces

def add_cylinder(bm, center, radius, height, segments=12, axis='Z', mat_index=0):
    cx, cy, cz = center
    h2 = height / 2
    top_verts = []
    bot_verts = []
    for i in range(segments):
        theta = 2 * math.pi * i / segments
        c, s = math.cos(theta) * radius, math.sin(theta) * radius
        if axis == 'Z':
            top_verts.append(bm.verts.new((cx + c, cy + s, cz + h2)))
            bot_verts.append(bm.verts.new((cx + c, cy + s, cz - h2)))
        elif axis == 'Y':
            top_verts.append(bm.verts.new((cx + c, cy + h2, cz + s)))
            bot_verts.append(bm.verts.new((cx + c, cy - h2, cz + s)))
        elif axis == 'X':
            top_verts.append(bm.verts.new((cx + h2, cy + c, cz + s)))
            bot_verts.append(bm.verts.new((cx - h2, cy + c, cz + s)))
            
    f_top = bm.faces.new(top_verts)
    f_top.material_index = mat_index
    f_bot = bm.faces.new(reversed(bot_verts))
    f_bot.material_index = mat_index
    
    for i in range(segments):
        ni = (i + 1) % segments
        f_side = bm.faces.new((bot_verts[i], bot_verts[ni], top_verts[ni], top_verts[i]))
        f_side.material_index = mat_index
    return top_verts + bot_verts

def unwrap_box_uv(obj):
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    try:
        bpy.ops.object.mode_set(mode='EDIT')
        bpy.ops.mesh.select_all(action='SELECT')
        bpy.ops.uv.cube_project(cube_size=1.0)
        bpy.ops.object.mode_set(mode='OBJECT')
    except Exception:
        pass

# ==============================================================================
# ARCHITECTURE BUILDER
# ==============================================================================
def build_architecture(mats, col_arch):
    print("Building Classroom Architecture Envelope...")
    
    # 1. Floor Mesh
    obj_floor, mesh_floor = create_mesh_object("ENV_Floor_Parquet", col_arch)
    bm_floor = bmesh.new()
    v1 = bm_floor.verts.new((-ROOM_WIDTH/2, -ROOM_DEPTH/2, 0.0))
    v2 = bm_floor.verts.new(( ROOM_WIDTH/2, -ROOM_DEPTH/2, 0.0))
    v3 = bm_floor.verts.new(( ROOM_WIDTH/2,  ROOM_DEPTH/2, 0.0))
    v4 = bm_floor.verts.new((-ROOM_WIDTH/2,  ROOM_DEPTH/2, 0.0))
    f_floor = bm_floor.faces.new((v1, v2, v3, v4))
    
    uv_layer = bm_floor.loops.layers.uv.new("UVMap")
    for loop in f_floor.loops:
        u = (loop.vert.co.x + ROOM_WIDTH/2) / ROOM_WIDTH
        v = (loop.vert.co.y + ROOM_DEPTH/2) / ROOM_DEPTH
        loop[uv_layer].uv = (u, v)
        
    bm_floor.to_mesh(mesh_floor)
    bm_floor.free()
    obj_floor.data.materials.append(mats["floor"])
    
    # 2. Ceiling Mesh
    obj_ceil, mesh_ceil = create_mesh_object("ENV_Ceiling_Tiles", col_arch)
    bm_ceil = bmesh.new()
    cv1 = bm_ceil.verts.new((-ROOM_WIDTH/2, -ROOM_DEPTH/2, ROOM_HEIGHT))
    cv2 = bm_ceil.verts.new(( ROOM_WIDTH/2, -ROOM_DEPTH/2, ROOM_HEIGHT))
    cv3 = bm_ceil.verts.new(( ROOM_WIDTH/2,  ROOM_DEPTH/2, ROOM_HEIGHT))
    cv4 = bm_ceil.verts.new((-ROOM_WIDTH/2,  ROOM_DEPTH/2, ROOM_HEIGHT))
    f_ceil = bm_ceil.faces.new((cv4, cv3, cv2, cv1))
    
    uv_layer_c = bm_ceil.loops.layers.uv.new("UVMap")
    for loop in f_ceil.loops:
        u = (loop.vert.co.x + ROOM_WIDTH/2) / ROOM_WIDTH
        v = (loop.vert.co.y + ROOM_DEPTH/2) / ROOM_DEPTH
        loop[uv_layer_c].uv = (u, v)
        
    bm_ceil.to_mesh(mesh_ceil)
    bm_ceil.free()
    obj_ceil.data.materials.append(mats["ceiling"])
    obj_ceil.visible_camera = True
    
    # 3. Walls Structure (Front, Right and Rear Walls)
    obj_walls, mesh_walls = create_mesh_object("ENV_Walls_Plaster_Wainscot", col_arch)
    obj_walls.data.materials.append(mats["plaster"])  # 0
    obj_walls.data.materials.append(mats["hinoki"])   # 1
    obj_walls.data.materials.append(mats["trim"])     # 2
    
    bm_w = bmesh.new()
    upper_h = ROOM_HEIGHT - WAINSCOT_HEIGHT
    
    # Front Wall (Y = +ROOM_DEPTH/2 = +4.5m)
    add_box(bm_w, (0, ROOM_DEPTH/2 + 0.05, WAINSCOT_HEIGHT/2), (ROOM_WIDTH, 0.10, WAINSCOT_HEIGHT), mat_index=1)
    add_box(bm_w, (0, ROOM_DEPTH/2 + 0.05, WAINSCOT_HEIGHT + upper_h/2), (ROOM_WIDTH, 0.10, upper_h), mat_index=0)
    add_box(bm_w, (0, ROOM_DEPTH/2 - 0.01, BASEBOARD_HEIGHT/2), (ROOM_WIDTH, 0.02, BASEBOARD_HEIGHT), mat_index=2)
    add_box(bm_w, (0, ROOM_DEPTH/2 - 0.015, WAINSCOT_HEIGHT), (ROOM_WIDTH, 0.03, CHAIR_RAIL_HEIGHT), mat_index=2)
    
    # Right Wall (X = +ROOM_WIDTH/2 = +3.5m)
    add_box(bm_w, (ROOM_WIDTH/2 + 0.05, 0, WAINSCOT_HEIGHT/2), (0.10, ROOM_DEPTH, WAINSCOT_HEIGHT), mat_index=1)
    add_box(bm_w, (ROOM_WIDTH/2 + 0.05, 0, WAINSCOT_HEIGHT + upper_h/2), (0.10, ROOM_DEPTH, upper_h), mat_index=0)
    add_box(bm_w, (ROOM_WIDTH/2 - 0.01, 0, BASEBOARD_HEIGHT/2), (0.02, ROOM_DEPTH, BASEBOARD_HEIGHT), mat_index=2)
    add_box(bm_w, (ROOM_WIDTH/2 - 0.015, 0, WAINSCOT_HEIGHT), (0.03, ROOM_DEPTH, CHAIR_RAIL_HEIGHT), mat_index=2)

    # Rear Wall (Y = -ROOM_DEPTH/2 = -4.5m)
    add_box(bm_w, (0, -ROOM_DEPTH/2 - 0.05, WAINSCOT_HEIGHT/2), (ROOM_WIDTH, 0.10, WAINSCOT_HEIGHT), mat_index=1)
    add_box(bm_w, (0, -ROOM_DEPTH/2 - 0.05, WAINSCOT_HEIGHT + upper_h/2), (ROOM_WIDTH, 0.10, upper_h), mat_index=0)

    bm_w.to_mesh(mesh_walls)
    bm_w.free()
    unwrap_box_uv(obj_walls)

    # 4. Left Window Wall Assembly (X = -3.5m)
    obj_win, mesh_win = create_mesh_object("ENV_Windows_Frames_Sash", col_arch)
    obj_win.data.materials.append(mats["window_frame"]) # 0
    obj_win.data.materials.append(mats["hinoki"])       # 1
    obj_win.data.materials.append(mats["brass"])        # 2
    
    bm_win = bmesh.new()
    
    # Lower sill wall (Z = 0.0 to 0.40m)
    add_box(bm_win, (-ROOM_WIDTH/2 - 0.05, 0, 0.20), (0.10, ROOM_DEPTH, 0.40), mat_index=1)
    add_box(bm_win, (-ROOM_WIDTH/2 + 0.02, 0, 0.41), (0.16, ROOM_DEPTH, 0.03), mat_index=0)
    add_box(bm_win, (-ROOM_WIDTH/2 + 0.02, 0, 2.95), (0.16, ROOM_DEPTH, 0.10), mat_index=0)

    # 4 Vertical Mullion Pillars dividing the 3 Bays
    pillar_ys = [-ROOM_DEPTH/2 + 0.20, -1.45, 1.45, ROOM_DEPTH/2 - 0.20]
    for py in pillar_ys:
        add_box(bm_win, (-ROOM_WIDTH/2 + 0.02, py, 1.65), (0.14, 0.22, 2.50), mat_index=0)

    # Window Sash Rails and Transoms for each of the 3 Bays
    bay_centers = [(-ROOM_DEPTH/2 + 0.20 + -1.45)/2, (-1.45 + 1.45)/2, (1.45 + ROOM_DEPTH/2 - 0.20)/2]
    bay_width = 2.65
    
    for by in bay_centers:
        # Top Transom Rail
        add_box(bm_win, (-ROOM_WIDTH/2 + 0.02, by, 2.20), (0.08, bay_width, 0.06), mat_index=0)
        add_box(bm_win, (-ROOM_WIDTH/2 + 0.02, by, 2.55), (0.06, 0.05, 0.65), mat_index=0)
        # Bottom Rail
        add_box(bm_win, (-ROOM_WIDTH/2 + 0.02, by, 0.44), (0.08, bay_width, 0.04), mat_index=0)
        # Sliding Sash Vertical Rails
        add_box(bm_win, (-ROOM_WIDTH/2 + 0.01, by - 0.02, 1.32), (0.06, 0.06, 1.70), mat_index=0)
        add_box(bm_win, (-ROOM_WIDTH/2 + 0.03, by + 0.02, 1.32), (0.06, 0.06, 1.70), mat_index=0)
        # Crescent Lock Brass Latches
        add_box(bm_win, (-ROOM_WIDTH/2 + 0.04, by, 1.32), (0.04, 0.05, 0.08), mat_index=2)

    bm_win.to_mesh(mesh_win)
    bm_win.free()
    unwrap_box_uv(obj_win)

    # 5. Window Float Glass Panes
    obj_glass, mesh_glass = create_mesh_object("ENV_Window_Glass_Panes", col_arch)
    bm_gl = bmesh.new()
    for by in bay_centers:
        add_box(bm_gl, (-ROOM_WIDTH/2 + 0.02, by, 1.32), (0.008, bay_width - 0.08, 1.68), mat_index=0)
        add_box(bm_gl, (-ROOM_WIDTH/2 + 0.02, by, 2.56), (0.008, bay_width - 0.08, 0.62), mat_index=0)
    bm_gl.to_mesh(mesh_glass)
    bm_gl.free()
    obj_glass.data.materials.append(mats["glass"])

    # 6. Sheer Linen Curtains
    obj_curtain, mesh_curtain = create_mesh_object("ENV_Curtains_Linen", col_arch)
    bm_cur = bmesh.new()
    add_box(bm_cur, (-ROOM_WIDTH/2 + 0.12, 0, 2.97), (0.05, ROOM_DEPTH - 0.4, 0.02), mat_index=0)
    
    for py in pillar_ys:
        add_box(bm_cur, (-ROOM_WIDTH/2 + 0.14, py - 0.12, 2.10), (0.12, 0.16, 1.70), mat_index=0)
        add_box(bm_cur, (-ROOM_WIDTH/2 + 0.14, py + 0.12, 2.10), (0.12, 0.16, 1.70), mat_index=0)
        add_box(bm_cur, (-ROOM_WIDTH/2 + 0.15, py - 0.12, 1.30), (0.14, 0.18, 0.06), mat_index=0)
        add_box(bm_cur, (-ROOM_WIDTH/2 + 0.15, py + 0.12, 1.30), (0.14, 0.18, 0.06), mat_index=0)
        add_box(bm_cur, (-ROOM_WIDTH/2 + 0.14, py - 0.10, 0.70), (0.10, 0.22, 1.10), mat_index=0)
        add_box(bm_cur, (-ROOM_WIDTH/2 + 0.14, py + 0.10, 0.70), (0.10, 0.22, 1.10), mat_index=0)
        
    bm_cur.to_mesh(mesh_curtain)
    bm_cur.free()
    obj_curtain.data.materials.append(mats["curtain"])
    unwrap_box_uv(obj_curtain)

    # 7. Fluorescent Lighting Fixtures (Milky white diffusers)
    obj_lights, mesh_lights = create_mesh_object("ENV_Fluorescent_Fixtures", col_arch)
    obj_lights.data.materials.append(mats["aluminum"]) # 0
    obj_lights.data.materials.append(mats["diffuser"]) # 1
    
    bm_fl = bmesh.new()
    light_ys = [-2.40, 0.0, 2.40]
    light_xs = [-1.40, 1.40]
    for lx in light_xs:
        for ly in light_ys:
            add_box(bm_fl, (lx, ly, ROOM_HEIGHT - 0.02), (0.34, 1.30, 0.04), mat_index=0)
            add_box(bm_fl, (lx, ly, ROOM_HEIGHT - 0.035), (0.28, 1.24, 0.01), mat_index=1)
            
    bm_fl.to_mesh(mesh_lights)
    bm_fl.free()
    unwrap_box_uv(obj_lights)
    obj_lights.visible_camera = True

    print("Architecture build complete.")

# ==============================================================================
# BLACKBOARD & FRONT WALL PROPS
# ==============================================================================
def build_blackboard_and_front_wall(mats, col_furniture, col_props):
    print("Building Blackboard and Front Wall Assembly...")
    
    # 1. Blackboard Frame & Board
    obj_bb, mesh_bb = create_mesh_object("PROP_Blackboard_Assembly", col_furniture)
    obj_bb.data.materials.append(mats["blackboard"]) # 0
    obj_bb.data.materials.append(mats["aluminum"])   # 1
    obj_bb.data.materials.append(mats["trim"])       # 2
    
    bm_bb = bmesh.new()
    bb_x, bb_y, bb_z = -0.20, ROOM_DEPTH/2 - 0.02, 1.45
    bb_w, bb_h = 3.60, 1.20
    
    # Wooden Outer Frame & Aluminum Inner Bezel
    add_box(bm_bb, (bb_x, bb_y + 0.005, bb_z), (bb_w + 0.08, 0.03, bb_h + 0.08), mat_index=2)
    add_box(bm_bb, (bb_x, bb_y - 0.005, bb_z), (bb_w + 0.03, 0.02, bb_h + 0.03), mat_index=1)
    
    # Board Front Face
    dx, dz = bb_w / 2, bb_h / 2
    v1 = bm_bb.verts.new((bb_x + dx, bb_y - 0.016, bb_z - dz))
    v2 = bm_bb.verts.new((bb_x - dx, bb_y - 0.016, bb_z - dz))
    v3 = bm_bb.verts.new((bb_x - dx, bb_y - 0.016, bb_z + dz))
    v4 = bm_bb.verts.new((bb_x + dx, bb_y - 0.016, bb_z + dz))
    f_bb = bm_bb.faces.new((v1, v2, v3, v4))
    f_bb.material_index = 0
    
    uv_layer = bm_bb.loops.layers.uv.new("UVMap")
    f_bb.loops[0][uv_layer].uv = (1.0, 0.0)
    f_bb.loops[1][uv_layer].uv = (0.0, 0.0)
    f_bb.loops[2][uv_layer].uv = (0.0, 1.0)
    f_bb.loops[3][uv_layer].uv = (1.0, 1.0)
    
    # Extruded Chalk Tray along Bottom
    tray_z = bb_z - dz - 0.02
    add_box(bm_bb, (bb_x, bb_y - 0.04, tray_z), (bb_w + 0.08, 0.08, 0.025), mat_index=1)
    add_box(bm_bb, (bb_x, bb_y - 0.08, tray_z + 0.015), (bb_w + 0.08, 0.01, 0.03), mat_index=1)
    
    # Felt Chalkboard Erasers
    for ex in [bb_x - 0.80, bb_x + 0.90]:
        add_box(bm_bb, (ex, bb_y - 0.04, tray_z + 0.02), (0.16, 0.055, 0.03), mat_index=2)
        add_box(bm_bb, (ex, bb_y - 0.04, tray_z + 0.04), (0.15, 0.05, 0.015), mat_index=1)
        
    # Broken Chalk Stubs
    for i in range(12):
        cx = bb_x - 0.40 + (i * 0.07) + random.uniform(-0.01, 0.01)
        add_box(bm_bb, (cx, bb_y - 0.04, tray_z + 0.015), (0.05, 0.012, 0.012), mat_index=1)
        
    bm_bb.to_mesh(mesh_bb)
    bm_bb.free()

    # 2. Round Analog Wall Clock (Seiko, reading 16:42)
    obj_clock, mesh_clock = create_mesh_object("PROP_Wall_Clock_Analog", col_props)
    obj_clock.data.materials.append(mats["clock"])
    obj_clock.data.materials.append(mats["rubber"])
    
    bm_clk = bmesh.new()
    clk_x, clk_y, clk_z = bb_x, ROOM_DEPTH/2 - 0.01, 2.45
    add_box(bm_clk, (clk_x, clk_y, clk_z), (0.32, 0.04, 0.32), mat_index=1)
    cr = 0.145
    cv1 = bm_clk.verts.new((clk_x + cr, clk_y - 0.022, clk_z - cr))
    cv2 = bm_clk.verts.new((clk_x - cr, clk_y - 0.022, clk_z - cr))
    cv3 = bm_clk.verts.new((clk_x - cr, clk_y - 0.022, clk_z + cr))
    cv4 = bm_clk.verts.new((clk_x + cr, clk_y - 0.022, clk_z + cr))
    f_clk = bm_clk.faces.new((cv1, cv2, cv3, cv4))
    f_clk.material_index = 0
    uv_layer_clk = bm_clk.loops.layers.uv.new("UVMap")
    f_clk.loops[0][uv_layer_clk].uv = (1.0, 0.0)
    f_clk.loops[1][uv_layer_clk].uv = (0.0, 0.0)
    f_clk.loops[2][uv_layer_clk].uv = (0.0, 1.0)
    f_clk.loops[3][uv_layer_clk].uv = (1.0, 1.0)
    bm_clk.to_mesh(mesh_clock)
    bm_clk.free()

    # 3. Wall PA Speaker Box
    obj_spk, mesh_spk = create_mesh_object("PROP_PA_Speaker_Box", col_props)
    obj_spk.data.materials.append(mats["hinoki"])
    obj_spk.data.materials.append(mats["steel_frame"])
    bm_spk = bmesh.new()
    spk_x, spk_y, spk_z = 2.20, ROOM_DEPTH/2 - 0.08, 2.45
    add_box(bm_spk, (spk_x, spk_y, spk_z), (0.28, 0.16, 0.22), mat_index=0)
    add_box(bm_spk, (spk_x, spk_y - 0.082, spk_z), (0.24, 0.01, 0.18), mat_index=1)
    bm_spk.to_mesh(mesh_spk)
    bm_spk.free()

    # 4. Calligraphy Banner ("日進月歩")
    obj_cal, mesh_cal = create_mesh_object("PROP_Calligraphy_Banner", col_props)
    obj_cal.data.materials.append(mats["calligraphy"])
    obj_cal.data.materials.append(mats["trim"])
    bm_cal = bmesh.new()
    cal_x, cal_y, cal_z = -2.25, ROOM_DEPTH/2 - 0.01, 2.45
    add_box(bm_cal, (cal_x, cal_y, cal_z), (1.02, 0.03, 0.46), mat_index=1)
    cw, ch = 0.96, 0.40
    v1 = bm_cal.verts.new((cal_x + cw/2, cal_y - 0.018, cal_z - ch/2))
    v2 = bm_cal.verts.new((cal_x - cw/2, cal_y - 0.018, cal_z - ch/2))
    v3 = bm_cal.verts.new((cal_x - cw/2, cal_y - 0.018, cal_z + ch/2))
    v4 = bm_cal.verts.new((cal_x + cw/2, cal_y - 0.018, cal_z + ch/2))
    f_cal = bm_cal.faces.new((v1, v2, v3, v4))
    f_cal.material_index = 0
    uv_l = bm_cal.loops.layers.uv.new("UVMap")
    f_cal.loops[0][uv_l].uv = (1.0, 0.0)
    f_cal.loops[1][uv_l].uv = (0.0, 0.0)
    f_cal.loops[2][uv_l].uv = (0.0, 1.0)
    f_cal.loops[3][uv_l].uv = (1.0, 1.0)
    bm_cal.to_mesh(mesh_cal)
    bm_cal.free()

    # 5. Cork Bulletin Boards with Student Posters
    obj_posters, mesh_posters = create_mesh_object("PROP_Cork_Bulletin_Boards", col_props)
    obj_posters.data.materials.append(mats["posters"])
    obj_posters.data.materials.append(mats["trim"])
    bm_pos = bmesh.new()
    p_x1, p_y1, p_z1 = -2.55, ROOM_DEPTH/2 - 0.01, 1.35
    add_box(bm_pos, (p_x1, p_y1, p_z1), (0.94, 0.03, 0.64), mat_index=1)
    v1 = bm_pos.verts.new((p_x1 + 0.44, p_y1 - 0.018, p_z1 - 0.28))
    v2 = bm_pos.verts.new((p_x1 - 0.44, p_y1 - 0.018, p_z1 - 0.28))
    v3 = bm_pos.verts.new((p_x1 - 0.44, p_y1 - 0.018, p_z1 + 0.28))
    v4 = bm_pos.verts.new((p_x1 + 0.44, p_y1 - 0.018, p_z1 + 0.28))
    f1 = bm_pos.faces.new((v1, v2, v3, v4))
    f1.material_index = 0
    
    p_x2, p_y2, p_z2 = 2.15, ROOM_DEPTH/2 - 0.01, 1.35
    add_box(bm_pos, (p_x2, p_y2, p_z2), (0.94, 0.03, 0.64), mat_index=1)
    v5 = bm_pos.verts.new((p_x2 + 0.44, p_y2 - 0.018, p_z2 - 0.28))
    v6 = bm_pos.verts.new((p_x2 - 0.44, p_y2 - 0.018, p_z2 - 0.28))
    v7 = bm_pos.verts.new((p_x2 - 0.44, p_y2 - 0.018, p_z2 + 0.28))
    v8 = bm_pos.verts.new((p_x2 + 0.44, p_y2 - 0.018, p_z2 + 0.28))
    f2 = bm_pos.faces.new((v5, v6, v7, v8))
    f2.material_index = 0
    
    uv_lp = bm_pos.loops.layers.uv.new("UVMap")
    f1.loops[0][uv_lp].uv = (0.5, 0.0)
    f1.loops[1][uv_lp].uv = (0.0, 0.0)
    f1.loops[2][uv_lp].uv = (0.0, 1.0)
    f1.loops[3][uv_lp].uv = (0.5, 1.0)
    f2.loops[0][uv_lp].uv = (1.0, 0.0)
    f2.loops[1][uv_lp].uv = (0.5, 0.0)
    f2.loops[2][uv_lp].uv = (0.5, 1.0)
    f2.loops[3][uv_lp].uv = (1.0, 1.0)
    
    bm_pos.to_mesh(mesh_posters)
    bm_pos.free()

    # 6. Cleaning Locker & Broom
    obj_lock, mesh_lock = create_mesh_object("PROP_Cleaning_Locker", col_props)
    obj_lock.data.materials.append(mats["locker"])
    obj_lock.data.materials.append(mats["aluminum"])
    obj_lock.data.materials.append(mats["hinoki"])
    
    bm_lck = bmesh.new()
    lx, ly, lz = -3.10, ROOM_DEPTH/2 - 0.32, 0.90
    add_box(bm_lck, (lx, ly, lz), (0.45, 0.50, 1.78), mat_index=0)
    add_box(bm_lck, (lx + 0.16, ly - 0.26, lz), (0.03, 0.02, 0.12), mat_index=1)
    for lv_z in [lz + 0.65, lz + 0.69, lz + 0.73, lz - 0.65, lz - 0.69]:
        add_box(bm_lck, (lx, ly - 0.255, lv_z), (0.24, 0.01, 0.015), mat_index=1)
        
    bx, by, bz = lx + 0.32, ly - 0.08, 0.60
    add_cylinder(bm_lck, (bx, by, bz + 0.25), 0.012, 1.15, axis='Z', mat_index=2)
    add_box(bm_lck, (bx + 0.02, by - 0.04, 0.12), (0.16, 0.06, 0.24), mat_index=2)
    add_box(bm_lck, (bx - 0.08, by - 0.05, 0.14), (0.22, 0.20, 0.04), mat_index=1)
    
    bm_lck.to_mesh(mesh_lock)
    bm_lck.free()
    unwrap_box_uv(obj_lock)

    # 7. Teacher's Podium / Lectern with Plant
    obj_pod, mesh_pod = create_mesh_object("PROP_Teacher_Podium", col_furniture)
    obj_pod.data.materials.append(mats["beech"])
    obj_pod.data.materials.append(mats["school_bag"])
    obj_pod.data.materials.append(mats["plant"])
    obj_pod.data.materials.append(mats["trim"])
    
    bm_pod = bmesh.new()
    px, py, pz = 0.85, ROOM_DEPTH/2 - 0.85, 0.50
    add_box(bm_pod, (px, py, pz), (0.75, 0.50, 0.98), mat_index=0)
    add_box(bm_pod, (px, py, pz + 0.50), (0.78, 0.53, 0.03), mat_index=3)
    add_box(bm_pod, (px - 0.15, py - 0.05, pz + 0.53), (0.24, 0.32, 0.025), mat_index=1) # Attendance ledger
    add_cylinder(bm_pod, (px + 0.22, py, pz + 0.53), 0.065, 0.02, axis='Z', mat_index=3) # Terracotta saucer
    add_cylinder(bm_pod, (px + 0.22, py, pz + 0.60), 0.055, 0.12, axis='Z', mat_index=0) # Flower pot
    for ang in range(6):
        a = ang * math.pi / 3
        lx = px + 0.22 + 0.06 * math.cos(a)
        ly = py + 0.06 * math.sin(a)
        add_box(bm_pod, (lx, ly, pz + 0.66), (0.08, 0.08, 0.02), mat_index=2) # Green leaves
    add_box(bm_pod, (px + 0.28, py - 0.08, pz + 0.56), (0.06, 0.06, 0.02), mat_index=2)
    add_box(bm_pod, (px + 0.30, py - 0.12, pz + 0.48), (0.05, 0.05, 0.02), mat_index=2)
    
    bm_pod.to_mesh(mesh_pod)
    bm_pod.free()
    unwrap_box_uv(obj_pod)

    print("Blackboard and Front Wall Props complete.")

# ==============================================================================
# BOOKCASE & ARCHIVES (RIGHT WALL)
# ==============================================================================
def build_bookcase_and_right_wall(mats, col_furniture, col_props):
    print("Building Right Wall Bookcase and Archives...")
    
    obj_bc, mesh_bc = create_mesh_object("PROP_Bookcase_Tall", col_furniture)
    obj_bc.data.materials.append(mats["beech"])            # 0: Wood casing
    obj_bc.data.materials.append(mats["books"])            # 1: Book spines
    obj_bc.data.materials.append(mats["cardboard_banner"]) # 2: Kraft boxes
    obj_bc.data.materials.append(mats["trim"])             # 3: Dark trim
    
    bm_bc = bmesh.new()
    
    bc_x = ROOM_WIDTH/2 - 0.20 # At X = 3.30m
    bc_y = 0.05                # Positioned to frame the right side of the main camera
    bc_w, bc_d, bc_h = 3.10, 0.38, 2.20 # Tall prominent 5-tier bookcase
    
    # Outer Frame (Sides, Top, Bottom, Backing)
    add_box(bm_bc, (bc_x, bc_y - bc_w/2 + 0.015, bc_h/2), (bc_d, 0.03, bc_h), mat_index=0)
    add_box(bm_bc, (bc_x, bc_y + bc_w/2 - 0.015, bc_h/2), (bc_d, 0.03, bc_h), mat_index=0)
    add_box(bm_bc, (bc_x, bc_y, bc_h - 0.015), (bc_d, bc_w, 0.03), mat_index=0)
    add_box(bm_bc, (bc_x, bc_y, 0.04), (bc_d, bc_w, 0.08), mat_index=0)
    add_box(bm_bc, (bc_x + bc_d/2 - 0.008, bc_y, bc_h/2), (0.015, bc_w, bc_h), mat_index=0) # Backing panel
    add_box(bm_bc, (bc_x, bc_y, bc_h/2), (bc_d - 0.02, 0.025, bc_h - 0.08), mat_index=0)    # Center vertical divider
    
    # 5 Horizontal Shelves
    shelf_heights = [0.44, 0.86, 1.28, 1.70]
    for sh in shelf_heights:
        add_box(bm_bc, (bc_x, bc_y, sh), (bc_d - 0.02, bc_w - 0.06, 0.025), mat_index=0)
        
    # Top Shelf: 4 Corrugated Cardboard Archive Storage Boxes
    add_box(bm_bc, (bc_x - 0.02, bc_y - 1.05, 1.94), (0.30, 0.38, 0.28), mat_index=2)
    add_box(bm_bc, (bc_x - 0.02, bc_y - 0.40, 1.94), (0.30, 0.38, 0.28), mat_index=2)
    add_box(bm_bc, (bc_x - 0.02, bc_y + 0.35, 1.94), (0.30, 0.42, 0.28), mat_index=2)
    add_box(bm_bc, (bc_x - 0.02, bc_y + 1.00, 1.94), (0.30, 0.38, 0.28), mat_index=2)
    
    # Shelves 3 & 4 (Heights 1.30, 0.88): Dense King Jim Lever-Arch Binders
    for sh in [1.30, 0.88]:
        for b_i in range(12):
            by = bc_y - 1.45 + (b_i * 0.112)
            bw, bd, bh = 0.102, 0.28, 0.36
            add_box(bm_bc, (bc_x - 0.02, by, sh + bh/2), (bd, bw, bh), mat_index=1)
        for b_i in range(12):
            by = bc_y + 0.12 + (b_i * 0.112)
            bw, bd, bh = 0.102, 0.28, 0.36
            add_box(bm_bc, (bc_x - 0.02, by, sh + bh/2), (bd, bw, bh), mat_index=1)

    # Shelves 1 & 2 (Heights 0.46, 0.08): Textbooks & Dictionaries
    for sh in [0.46, 0.08]:
        for b_i in range(22):
            by = bc_y - 1.48 + (b_i * 0.064)
            bw, bd, bh = 0.058, 0.24 + random.uniform(-0.02, 0.02), 0.30 + random.uniform(-0.03, 0.03)
            add_box(bm_bc, (bc_x - 0.03, by, sh + bh/2), (bd, bw, bh), mat_index=1)
        for b_i in range(20):
            by = bc_y + 0.12 + (b_i * 0.070)
            bw, bd, bh = 0.064, 0.25 + random.uniform(-0.02, 0.02), 0.32 + random.uniform(-0.02, 0.03)
            add_box(bm_bc, (bc_x - 0.03, by, sh + bh/2), (bd, bw, bh), mat_index=1)
            
    bm_bc.to_mesh(mesh_bc)
    bm_bc.free()
    unwrap_box_uv(obj_bc)
    print("Bookcase build complete.")

# ==============================================================================
# JIS STANDARD DESKS & CHAIRS
# ==============================================================================
def create_desk_prototype(mats):
    obj, mesh = create_mesh_object("PROP_Desk_Prototype")
    obj.data.materials.append(mats["beech"])       # 0: Desk Top
    obj.data.materials.append(mats["steel_frame"]) # 1: Steel Legs
    obj.data.materials.append(mats["rubber"])      # 2: Rubber Feet
    obj.data.materials.append(mats["trim"])        # 3: Pencil Groove / ID
    
    bm = bmesh.new()
    dw, dd, dh = 0.65, 0.45, 0.70
    top_th = 0.022
    
    # 1. Laminated Beech Top with chamfered profile
    add_box(bm, (0, 0, dh - top_th/2), (dw, dd, top_th), mat_index=0)
    
    # 2. Pencil Groove routed on top surface (near front edge)
    add_box(bm, (0, -dd/2 + 0.05, dh - 0.001), (0.46, 0.018, 0.004), mat_index=3)
    # Student ID label sticker on top-right corner
    add_box(bm, (dw/2 - 0.07, -dd/2 + 0.05, dh + 0.001), (0.08, 0.035, 0.001), mat_index=3)
    
    # 3. Steel Under-Desk Book Tray (Placed directly under the top at Z = 0.60m)
    add_box(bm, (0, 0, 0.60), (dw - 0.10, dd - 0.08, 0.07), mat_index=1)
    
    # 4. JIS Standard Tubular Steel Leg Structure (22mm cold-rolled steel)
    leg_r = 0.011
    leg_x = dw/2 - 0.04
    leg_y_f = -dd/2 + 0.06
    leg_y_b =  dd/2 - 0.06
    
    for lx in [-leg_x, leg_x]:
        # Vertical tubular legs
        add_cylinder(bm, (lx, leg_y_f, dh/2 - 0.02), leg_r, dh - 0.06, axis='Z', mat_index=1)
        add_cylinder(bm, (lx, leg_y_b, dh/2 - 0.02), leg_r, dh - 0.06, axis='Z', mat_index=1)
        # Bottom floor glide runner bar
        add_cylinder(bm, (lx, 0, 0.03), leg_r, dd - 0.06, axis='Y', mat_index=1)
        # Top reinforcement support bar
        add_cylinder(bm, (lx, 0, dh - 0.03), leg_r, dd - 0.06, axis='Y', mat_index=1)
        # Rubber Foot Glides
        add_cylinder(bm, (lx, leg_y_f, 0.015), leg_r + 0.004, 0.03, axis='Z', mat_index=2)
        add_cylinder(bm, (lx, leg_y_b, 0.015), leg_r + 0.004, 0.03, axis='Z', mat_index=2)
        # Side Backpack Hook (welded to leg)
        hook_x = lx + (0.025 if lx > 0 else -0.025)
        add_cylinder(bm, (hook_x, leg_y_f + 0.05, 0.58), 0.004, 0.04, axis='X', mat_index=1)
        
    # Lower horizontal crossbar connecting rear legs
    add_cylinder(bm, (0, leg_y_b, 0.16), leg_r, dw - 0.08, axis='X', mat_index=1)
    
    bm.to_mesh(mesh)
    bm.free()
    unwrap_box_uv(obj)
    obj.hide_render = True
    obj.hide_viewport = True
    return obj

def create_chair_prototype(mats):
    obj, mesh = create_mesh_object("PROP_Chair_Prototype")
    obj.data.materials.append(mats["beech"])       # 0: Bentwood
    obj.data.materials.append(mats["steel_frame"]) # 1: Steel Legs
    obj.data.materials.append(mats["rubber"])      # 2: Rubber Feet
    
    bm = bmesh.new()
    cw, cd = 0.38, 0.38
    seat_z = 0.42
    back_z = 0.74
    leg_r = 0.009
    
    # 1. Curved Bentwood Seat with waterfall front edge
    add_box(bm, (0, 0, seat_z), (cw, cd, 0.016), mat_index=0)
    add_box(bm, (0, -cd/2 + 0.02, seat_z - 0.006), (cw, 0.04, 0.014), mat_index=0)
    
    # 2. Curved Bentwood Backrest with rounded corners
    add_box(bm, (0, cd/2 - 0.02, back_z), (cw, 0.018, 0.16), mat_index=0)
    # Cutout handle / center notch
    add_box(bm, (0, cd/2 - 0.02, back_z + 0.04), (0.12, 0.022, 0.035), mat_index=1)
    
    # 3. Tubular Steel Chair Frame
    lx = cw/2 - 0.03
    ly_f = -cd/2 + 0.04
    ly_b =  cd/2 - 0.03
    for px in [-lx, lx]:
        # Front leg
        add_cylinder(bm, (px, ly_f, seat_z/2), leg_r, seat_z - 0.02, axis='Z', mat_index=1)
        # Rear leg extending up to support backrest
        add_cylinder(bm, (px, ly_b, back_z/2 + 0.02), leg_r, back_z - 0.02, axis='Z', mat_index=1)
        # Side rung
        add_cylinder(bm, (px, 0, 0.14), leg_r, cd - 0.08, axis='Y', mat_index=1)
        # Rubber foot caps
        add_cylinder(bm, (px, ly_f, 0.012), leg_r + 0.003, 0.024, axis='Z', mat_index=2)
        add_cylinder(bm, (px, ly_b, 0.012), leg_r + 0.003, 0.024, axis='Z', mat_index=2)
        
    # Lower front & rear crossbars
    add_cylinder(bm, (0, ly_f, 0.14), leg_r, cw - 0.06, axis='X', mat_index=1)
    add_cylinder(bm, (0, ly_b, 0.14), leg_r, cw - 0.06, axis='X', mat_index=1)
        
    bm.to_mesh(mesh)
    bm.free()
    unwrap_box_uv(obj)
    obj.hide_render = True
    obj.hide_viewport = True
    return obj

def build_student_desks_and_chairs(mats, col_furniture):
    print("Spawning 4x5 Student Desks and Chairs Grid...")
    
    proto_desk = create_desk_prototype(mats)
    proto_chair = create_chair_prototype(mats)
    
    cols_x = [-2.10, -0.70, 0.70, 2.10]
    rows_y = [2.20, 0.90, -0.40, -1.70, -3.00]
    
    placed_desks = []
    
    for r_idx, ry in enumerate(rows_y):
        for c_idx, cx in enumerate(cols_x):
            is_hero_left = (r_idx == 1 and c_idx == 1)
            is_hero_right = (r_idx == 1 and c_idx == 2)
            
            if is_hero_left:
                desk_pos = (cx + 0.34, ry, 0.0)
                desk_rot = (0, 0, math.radians(1.0))
            elif is_hero_right:
                desk_pos = (cx - 0.34, ry, 0.0)
                desk_rot = (0, 0, math.radians(-1.0))
            else:
                jit_x = random.uniform(-0.02, 0.02)
                jit_y = random.uniform(-0.02, 0.02)
                jit_rot = random.uniform(-1.5, 1.5)
                desk_pos = (cx + jit_x, ry + jit_y, 0.0)
                desk_rot = (0, 0, math.radians(jit_rot))
                
            desk_inst = st.instance(proto_desk, desk_pos, name=f"Desk_R{r_idx+1}_C{c_idx+1}", rotation=desk_rot, collection=col_furniture)
            placed_desks.append((r_idx, c_idx, desk_pos, desk_rot, desk_inst))
            
            chair_jit_x = random.uniform(-0.03, 0.03)
            chair_jit_y = random.uniform(-0.04, 0.04)
            chair_rot = random.uniform(-3.0, 3.0)
            chair_pos = (desk_pos[0] + chair_jit_x, desk_pos[1] - 0.46 + chair_jit_y, 0.0)
            
            st.instance(proto_chair, chair_pos, name=f"Chair_R{r_idx+1}_C{c_idx+1}", rotation=(0, 0, math.radians(chair_rot)), collection=col_furniture)
            
    print(f"Placed {len(placed_desks)} student desk and chair pairs.")
    return placed_desks

# ==============================================================================
# HERO FESTIVAL ISLAND PROPS
# ==============================================================================
def build_hero_festival_island(mats, col_hero):
    print("Crafting Hero Festival Workshop Island Props...")
    
    hx_left, hx_right = -0.34, 0.34
    hy = 0.90
    hz = 0.70
    
    # 1. Cardboard Banner Sign ("3-B 喫茶店「めいど・いん・ヘブン」")
    obj_ban, mesh_ban = create_mesh_object("PROP_Hero_Cardboard_Banner", col_hero)
    obj_ban.data.materials.append(mats["cardboard_banner"])
    bm_ban = bmesh.new()
    add_box(bm_ban, (0.0, hy + 0.12, hz + 0.10), (0.80, 0.01, 0.26), mat_index=0)
    bm_ban.to_mesh(mesh_ban)
    bm_ban.free()
    unwrap_box_uv(obj_ban)
    obj_ban.rotation_euler = (math.radians(-15.0), math.radians(2.0), math.radians(-3.0))

    # 2. Olfa A3 Blue Cutting Mat (on Left Desk)
    obj_cmat, mesh_cmat = create_mesh_object("PROP_Hero_Cutting_Mat_A3", col_hero)
    obj_cmat.data.materials.append(mats["cutting_mat"])
    bm_cmat = bmesh.new()
    cm_x, cm_y, cm_z = hx_left + 0.02, hy - 0.04, hz + 0.002
    v1 = bm_cmat.verts.new((cm_x + 0.22, cm_y - 0.15, cm_z))
    v2 = bm_cmat.verts.new((cm_x - 0.22, cm_y - 0.15, cm_z))
    v3 = bm_cmat.verts.new((cm_x - 0.22, cm_y + 0.15, cm_z))
    v4 = bm_cmat.verts.new((cm_x + 0.22, cm_y + 0.15, cm_z))
    f_cm = bm_cmat.faces.new((v1, v2, v3, v4))
    f_cm.material_index = 0
    uv_l = bm_cmat.loops.layers.uv.new("UVMap")
    f_cm.loops[0][uv_l].uv = (1.0, 0.0)
    f_cm.loops[1][uv_l].uv = (0.0, 0.0)
    f_cm.loops[2][uv_l].uv = (0.0, 1.0)
    f_cm.loops[3][uv_l].uv = (1.0, 1.0)
    bm_cmat.to_mesh(mesh_cmat)
    bm_cmat.free()
    
    # 3. Olfa Utility Knife & 30cm Metal Ruler
    obj_tools, mesh_tools = create_mesh_object("PROP_Hero_Knife_And_Ruler", col_hero)
    obj_tools.data.materials.append(mats["aluminum"])
    obj_tools.data.materials.append(mats["brass"])
    obj_tools.data.materials.append(mats["rubber"])
    bm_t = bmesh.new()
    add_box(bm_t, (cm_x - 0.05, cm_y + 0.08, cm_z + 0.002), (0.31, 0.028, 0.002), mat_index=0)
    add_box(bm_t, (cm_x + 0.08, cm_y - 0.02, cm_z + 0.007), (0.14, 0.025, 0.012), mat_index=1)
    add_box(bm_t, (cm_x + 0.16, cm_y - 0.02, cm_z + 0.005), (0.03, 0.015, 0.002), mat_index=0)
    add_box(bm_t, (cm_x + 0.06, cm_y - 0.02, cm_z + 0.014), (0.025, 0.018, 0.005), mat_index=2)
    bm_t.to_mesh(mesh_tools)
    bm_t.free()

    # 4. Open Spiral Sketchbook (on Right Desk)
    obj_sk, mesh_sk = create_mesh_object("PROP_Hero_Sketchbook_Open", col_hero)
    obj_sk.data.materials.append(mats["sketchbook"])
    obj_sk.data.materials.append(mats["aluminum"])
    bm_sk = bmesh.new()
    sk_x, sk_y, sk_z = hx_right - 0.05, hy - 0.05, hz + 0.004
    sk_w, sk_d = 0.42, 0.29
    v1 = bm_sk.verts.new((sk_x + sk_w/2, sk_y - sk_d/2, sk_z))
    v2 = bm_sk.verts.new((sk_x - sk_w/2, sk_y - sk_d/2, sk_z))
    v3 = bm_sk.verts.new((sk_x - sk_w/2, sk_y + sk_d/2, sk_z))
    v4 = bm_sk.verts.new((sk_x + sk_w/2, sk_y + sk_d/2, sk_z))
    f_sk = bm_sk.faces.new((v1, v2, v3, v4))
    f_sk.material_index = 0
    uv_lsk = bm_sk.loops.layers.uv.new("UVMap")
    f_sk.loops[0][uv_lsk].uv = (1.0, 0.0)
    f_sk.loops[1][uv_lsk].uv = (0.0, 0.0)
    f_sk.loops[2][uv_lsk].uv = (0.0, 1.0)
    f_sk.loops[3][uv_lsk].uv = (1.0, 1.0)
    for sy in range(-6, 7):
        add_cylinder(bm_sk, (sk_x, sk_y + sy * 0.02, sk_z + 0.006), 0.005, 0.015, axis='Y', mat_index=1)
    bm_sk.to_mesh(mesh_sk)
    bm_sk.free()

    # 5. Pink Cute Pencil Pouch Overflowing with Stationery
    obj_pouch, mesh_pouch = create_mesh_object("PROP_Hero_Pencil_Pouch", col_hero)
    obj_pouch.data.materials.append(mats["pouch_cute"])
    obj_pouch.data.materials.append(mats["brass"])
    obj_pouch.data.materials.append(mats["rubber"])
    bm_pch = bmesh.new()
    px, py, pz = hx_right + 0.16, hy + 0.08, hz + 0.03
    add_box(bm_pch, (px, py, pz), (0.19, 0.08, 0.06), mat_index=0)
    add_box(bm_pch, (px, py, pz + 0.032), (0.18, 0.01, 0.006), mat_index=1)
    for p_i in range(5):
        pen_x = px - 0.06 + p_i * 0.03
        add_cylinder(bm_pch, (pen_x, py - 0.04, pz + 0.01), 0.004, 0.13, axis='Y', mat_index=2)
    bm_pch.to_mesh(mesh_pouch)
    bm_pch.free()
    unwrap_box_uv(obj_pouch)

    # 6. Glico Pocky Box & Protruding Sticks
    obj_pocky, mesh_pocky = create_mesh_object("PROP_Hero_Pocky_Box", col_hero)
    obj_pocky.data.materials.append(mats["pocky"])
    obj_pocky.data.materials.append(mats["trim"])
    obj_pocky.data.materials.append(mats["beech"])
    bm_pky = bmesh.new()
    pk_x, pk_y, pk_z = hx_right + 0.14, hy - 0.14, hz + 0.08
    add_box(bm_pky, (pk_x, pk_y, pk_z), (0.09, 0.026, 0.16), mat_index=0)
    add_cylinder(bm_pky, (pk_x - 0.015, pk_y, pk_z + 0.10), 0.003, 0.08, axis='Z', mat_index=1)
    add_cylinder(bm_pky, (pk_x + 0.015, pk_y + 0.005, pk_z + 0.12), 0.003, 0.08, axis='Z', mat_index=1)
    bm_pky.to_mesh(mesh_pocky)
    bm_pky.free()
    unwrap_box_uv(obj_pocky)

    # 7. Chilled 500mL Mugicha PET Tea Bottle
    obj_tea, mesh_tea = create_mesh_object("PROP_Hero_Mugicha_Bottle", col_hero)
    obj_tea.data.materials.append(mats["tea_label"])
    obj_tea.data.materials.append(mats["glass"])
    obj_tea.data.materials.append(mats["plant"])
    bm_tea = bmesh.new()
    tx, ty, tz = hx_right - 0.20, hy + 0.10, hz + 0.105
    add_cylinder(bm_tea, (tx, ty, tz), 0.033, 0.20, axis='Z', mat_index=1)
    add_cylinder(bm_tea, (tx, ty, tz), 0.0335, 0.10, axis='Z', mat_index=0)
    add_cylinder(bm_tea, (tx, ty, tz + 0.105), 0.016, 0.02, axis='Z', mat_index=2)
    for _ in range(8):
        ca = random.uniform(0, 6.28)
        cz = tz + random.uniform(-0.06, 0.06)
        cdx = tx + 0.034 * math.cos(ca)
        cdy = ty + 0.034 * math.sin(ca)
        add_box(bm_tea, (cdx, cdy, cz), (0.004, 0.004, 0.004), mat_index=1)
        
    bm_tea.to_mesh(mesh_tea)
    bm_tea.free()
    unwrap_box_uv(obj_tea)

    # 8. Masking Tape Scraps & Eraser Crumbs
    obj_debris, mesh_debris = create_mesh_object("PROP_Hero_Craft_Debris", col_hero)
    obj_debris.data.materials.append(mats["brass"])
    obj_debris.data.materials.append(mats["rubber"])
    bm_deb = bmesh.new()
    add_box(bm_deb, (hx_left - 0.25, hy - 0.22, hz + 0.001), (0.06, 0.018, 0.001), mat_index=0)
    add_box(bm_deb, (hx_left - 0.15, hy - 0.22, hz + 0.001), (0.05, 0.018, 0.001), mat_index=0)
    add_box(bm_deb, (hx_right + 0.22, hy - 0.22, hz + 0.001), (0.07, 0.018, 0.001), mat_index=0)
    for _ in range(16):
        ex = sk_x + random.uniform(-0.15, 0.15)
        ey = sk_y - 0.16 + random.uniform(-0.04, 0.04)
        add_box(bm_deb, (ex, ey, hz + 0.001), (0.003, 0.003, 0.002), mat_index=1)
    bm_deb.to_mesh(mesh_debris)
    bm_deb.free()

    print("Hero Festival Island Props complete.")

# ==============================================================================
# ENVIRONMENTAL STORYTELLING PROPS
# ==============================================================================
def build_environmental_props(mats, col_props, placed_desks):
    print("Distributing Environmental Student Props...")
    
    # 1. Navy Blue School Shoulder Bags with Anime Charms
    obj_bag, mesh_bag = create_mesh_object("PROP_School_Bags", col_props)
    obj_bag.data.materials.append(mats["school_bag"])
    obj_bag.data.materials.append(mats["glass"])
    obj_bag.data.materials.append(mats["brass"])
    bm_bag = bmesh.new()
    
    # Hanging on Window Desk Row 1
    bag1_x, bag1_y, bag1_z = -2.10 - 0.35, 2.20 - 0.15, 0.36
    add_box(bm_bag, (bag1_x, bag1_y, bag1_z), (0.12, 0.38, 0.28), mat_index=0)
    add_box(bm_bag, (bag1_x, bag1_y, bag1_z + 0.20), (0.02, 0.04, 0.16), mat_index=0)
    add_box(bm_bag, (bag1_x + 0.07, bag1_y - 0.10, bag1_z + 0.06), (0.008, 0.05, 0.06), mat_index=1) # Acrylic charm
    
    # Hanging on Foreground Desk Row 4 Col 1
    bag2_x, bag2_y, bag2_z = -2.10 - 0.35, -1.70 - 0.15, 0.36
    add_box(bm_bag, (bag2_x, bag2_y, bag2_z), (0.12, 0.38, 0.28), mat_index=0)
    add_box(bm_bag, (bag2_x, bag2_y, bag2_z + 0.20), (0.02, 0.04, 0.16), mat_index=0)
    
    # Hanging on Foreground Desk Row 4 Col 3
    bag3_x, bag3_y, bag3_z = 0.70 + 0.35, -1.70 - 0.15, 0.36
    add_box(bm_bag, (bag3_x, bag3_y, bag3_z), (0.12, 0.38, 0.28), mat_index=0)
    add_box(bm_bag, (bag3_x, bag3_y, bag3_z + 0.20), (0.02, 0.04, 0.16), mat_index=0)
    
    bm_bag.to_mesh(mesh_bag)
    bm_bag.free()
    unwrap_box_uv(obj_bag)

    # 2. Draped Beige Knit Cardigan on Chair Backrest (Row 3, Center Chair)
    obj_card, mesh_card = create_mesh_object("PROP_Cardigan_Draped", col_props)
    obj_card.data.materials.append(mats["cardigan"])
    bm_card = bmesh.new()
    card_x, card_y, card_z = -0.70, -0.40 - 0.46, 0.74
    add_box(bm_card, (card_x, card_y, card_z + 0.02), (0.40, 0.06, 0.04), mat_index=0)
    add_box(bm_card, (card_x, card_y - 0.03, card_z - 0.12), (0.38, 0.03, 0.26), mat_index=0)
    add_box(bm_card, (card_x, card_y + 0.03, card_z - 0.14), (0.38, 0.03, 0.30), mat_index=0)
    add_box(bm_card, (card_x - 0.20, card_y, card_z - 0.18), (0.06, 0.05, 0.32), mat_index=0)
    add_box(bm_card, (card_x + 0.20, card_y, card_z - 0.18), (0.06, 0.05, 0.32), mat_index=0)
    bm_card.to_mesh(mesh_card)
    bm_card.free()
    unwrap_box_uv(obj_card)

    # 3. Foreground Desk Row 4 Col 2: Open Mathematics Notebook + Cute Stationery Pouch
    obj_fg1, mesh_fg1 = create_mesh_object("PROP_Foreground_Desk_Center", col_props)
    obj_fg1.data.materials.append(mats["notebook"])   # 0
    obj_fg1.data.materials.append(mats["pouch_cute"]) # 1
    obj_fg1.data.materials.append(mats["rubber"])     # 2
    obj_fg1.data.materials.append(mats["brass"])      # 3
    
    bm_fg1 = bmesh.new()
    fg1_x, fg1_y, fg1_z = -0.70, -1.70, 0.704
    nw, nd = 0.36, 0.25
    v1 = bm_fg1.verts.new((fg1_x - 0.04 + nw/2, fg1_y - 0.02 - nd/2, fg1_z))
    v2 = bm_fg1.verts.new((fg1_x - 0.04 - nw/2, fg1_y - 0.02 - nd/2, fg1_z))
    v3 = bm_fg1.verts.new((fg1_x - 0.04 - nw/2, fg1_y - 0.02 + nd/2, fg1_z))
    v4 = bm_fg1.verts.new((fg1_x - 0.04 + nw/2, fg1_y - 0.02 + nd/2, fg1_z))
    f_fg1 = bm_fg1.faces.new((v1, v2, v3, v4))
    f_fg1.material_index = 0
    uv_lfg1 = bm_fg1.loops.layers.uv.new("UVMap")
    f_fg1.loops[0][uv_lfg1].uv = (1.0, 0.0)
    f_fg1.loops[1][uv_lfg1].uv = (0.0, 0.0)
    f_fg1.loops[2][uv_lfg1].uv = (0.0, 1.0)
    f_fg1.loops[3][uv_lfg1].uv = (1.0, 1.0)
    
    # Cute Pink Pencil Pouch on right side of desk
    add_box(bm_fg1, (fg1_x + 0.18, fg1_y + 0.08, fg1_z + 0.025), (0.16, 0.07, 0.045), mat_index=1)
    # Pen in groove
    add_cylinder(bm_fg1, (fg1_x - 0.02, fg1_y - 0.18, fg1_z + 0.005), 0.004, 0.14, axis='X', mat_index=2)
    # Mascot charm beside pouch
    add_box(bm_fg1, (fg1_x + 0.12, fg1_y + 0.02, fg1_z + 0.008), (0.03, 0.03, 0.015), mat_index=3)
    
    bm_fg1.to_mesh(mesh_fg1)
    bm_fg1.free()

    # 4. Foreground Desk Row 4 Col 3: Open Notebook + Green Tea Tumbler
    obj_fg2, mesh_fg2 = create_mesh_object("PROP_Foreground_Desk_Right", col_props)
    obj_fg2.data.materials.append(mats["sketchbook"])  # 0
    obj_fg2.data.materials.append(mats["plant"])       # 1: Green tumbler
    obj_fg2.data.materials.append(mats["aluminum"])    # 2
    obj_fg2.data.materials.append(mats["rubber"])      # 3
    
    bm_fg2 = bmesh.new()
    fg2_x, fg2_y, fg2_z = 0.70, -1.70, 0.704
    v1 = bm_fg2.verts.new((fg2_x - 0.05 + nw/2, fg2_y - 0.02 - nd/2, fg2_z))
    v2 = bm_fg2.verts.new((fg2_x - 0.05 - nw/2, fg2_y - 0.02 - nd/2, fg2_z))
    v3 = bm_fg2.verts.new((fg2_x - 0.05 - nw/2, fg2_y - 0.02 + nd/2, fg2_z))
    v4 = bm_fg2.verts.new((fg2_x - 0.05 + nw/2, fg2_y - 0.02 + nd/2, fg2_z))
    f_fg2 = bm_fg2.faces.new((v1, v2, v3, v4))
    f_fg2.material_index = 0
    uv_lfg2 = bm_fg2.loops.layers.uv.new("UVMap")
    f_fg2.loops[0][uv_lfg2].uv = (1.0, 0.0)
    f_fg2.loops[1][uv_lfg2].uv = (0.0, 0.0)
    f_fg2.loops[2][uv_lfg2].uv = (0.0, 1.0)
    f_fg2.loops[3][uv_lfg2].uv = (1.0, 1.0)
    
    # Pastel Green Drink Tumbler
    add_cylinder(bm_fg2, (fg2_x + 0.22, fg2_y + 0.08, fg2_z + 0.09), 0.032, 0.18, axis='Z', mat_index=1)
    add_cylinder(bm_fg2, (fg2_x + 0.22, fg2_y + 0.08, fg2_z + 0.18), 0.030, 0.03, axis='Z', mat_index=2)
    # Pencil Case
    add_box(bm_fg2, (fg2_x - 0.08, fg2_y + 0.14, fg2_z + 0.02), (0.18, 0.06, 0.035), mat_index=3)
    
    bm_fg2.to_mesh(mesh_fg2)
    bm_fg2.free()

    # 5. Window Desk Row 3 Col 1: Water Bottle
    obj_bot, mesh_bot = create_mesh_object("PROP_Student_Drink_Bottle", col_props)
    obj_bot.data.materials.append(mats["plant"])
    obj_bot.data.materials.append(mats["aluminum"])
    bm_bot = bmesh.new()
    bx, by, bz = -2.10 + 0.22, -0.40 + 0.12, 0.70
    add_cylinder(bm_bot, (bx, by, bz + 0.09), 0.032, 0.18, axis='Z', mat_index=0)
    add_cylinder(bm_bot, (bx, by, bz + 0.18), 0.030, 0.03, axis='Z', mat_index=1)
    bm_bot.to_mesh(mesh_bot)
    bm_bot.free()

    print("Environmental storytelling props complete.")

# ==============================================================================
# EXTERIOR WORLD & COURTYARD
# ==============================================================================
def build_exterior_world(mats, col_ext):
    print("Constructing Exterior Campus Courtyard and School Building...")
    
    # 1. Courtyard Ground Plane (Outside left windows)
    obj_ground, mesh_ground = create_mesh_object("EXT_Courtyard_Ground", col_ext)
    obj_ground.data.materials.append(mats["gravel"])
    bm_g = bmesh.new()
    gx1, gx2 = -3.50, -22.00
    gy1, gy2 = -12.00, 12.00
    v1 = bm_g.verts.new((gx1, gy1, -0.05))
    v2 = bm_g.verts.new((gx2, gy1, -0.05))
    v3 = bm_g.verts.new((gx2, gy2, -0.05))
    v4 = bm_g.verts.new((gx1, gy2, -0.05))
    bm_g.faces.new((v1, v2, v3, v4))
    bm_g.to_mesh(mesh_ground)
    bm_g.free()
    unwrap_box_uv(obj_ground)

    # 2. Distant School Annex Building (Placed far at X = -16.0m so it doesn't block golden sunbeams)
    obj_sch, mesh_sch = create_mesh_object("EXT_School_Annex_Building", col_ext)
    obj_sch.data.materials.append(mats["annex"])        # 0: Concrete
    obj_sch.data.materials.append(mats["glass"])        # 1: Windows
    obj_sch.data.materials.append(mats["steel_frame"])  # 2: Railings
    obj_sch.data.materials.append(mats["window_frame"]) # 3: Trim
    
    bm_s = bmesh.new()
    sx = -16.00
    sw, sd, sh = 3.00, 20.00, 7.50
    add_box(bm_s, (sx, 0.0, sh/2), (sw, sd, sh), mat_index=0)
    
    for fl in range(3):
        fz = 1.2 + fl * 2.2
        add_box(bm_s, (sx + sw/2 + 0.35, 0.0, fz), (0.70, sd - 0.4, 0.15), mat_index=0)
        add_box(bm_s, (sx + sw/2 + 0.65, 0.0, fz + 0.45), (0.04, sd - 0.4, 0.75), mat_index=2)
        add_box(bm_s, (sx + sw/2 + 0.05, 0.0, fz + 0.95), (0.04, sd - 1.2, 1.20), mat_index=1)
        for wy in range(-8, 9, 2):
            add_box(bm_s, (sx + sw/2 + 0.06, wy, fz + 0.95), (0.06, 0.10, 1.20), mat_index=3)

    add_box(bm_s, (sx + sw/2 + 0.05, 0.0, sh + 0.45), (0.05, sd, 0.90), mat_index=2)
    
    bm_s.to_mesh(mesh_sch)
    bm_s.free()
    unwrap_box_uv(obj_sch)

    # 3. Mature Stylized Keyaki (Zelkova) Trees outside window (Properly spaced from glass)
    print("Spawning Stylized Courtyard Trees...")
    try:
        tree1 = st.make("tree_stylized", preset="Tree Big", name="EXT_Zelkova_Tree_1", location=(-6.8, 2.2, 0.0), scale=0.85, collection=col_ext)
        tree1.scale = (0.85, 0.85, 0.65)
        for m in tree1.data.materials:
            if m and m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == 'BSDF_PRINCIPLED':
                        n.inputs["Base Color"].default_value = (0.62, 0.78, 0.22, 1.0)
                        n.inputs["Subsurface Weight"].default_value = 0.50
    except Exception as e:
        print("Fallback for Tree 1:", e)
        
    try:
        tree2 = st.make("tree_stylized", preset="Tree Big Fantasy", name="EXT_Zelkova_Tree_2", location=(-7.2, -1.8, 0.0), scale=0.80, collection=col_ext)
        tree2.scale = (0.80, 0.80, 0.60)
        for m in tree2.data.materials:
            if m and m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == 'BSDF_PRINCIPLED':
                        n.inputs["Base Color"].default_value = (0.88, 0.68, 0.18, 1.0)
                        n.inputs["Subsurface Weight"].default_value = 0.50
    except Exception as e:
        print("Fallback for Tree 2:", e)

    try:
        tree3 = st.make("tree_stylized", preset="Tree Big", name="EXT_Zelkova_Tree_3", location=(-6.6, 4.5, 0.0), scale=0.75, collection=col_ext)
        tree3.scale = (0.75, 0.75, 0.55)
        for m in tree3.data.materials:
            if m and m.node_tree:
                for n in m.node_tree.nodes:
                    if n.type == 'BSDF_PRINCIPLED':
                        n.inputs["Base Color"].default_value = (0.65, 0.80, 0.25, 1.0)
                        n.inputs["Subsurface Weight"].default_value = 0.50
    except Exception as e:
        print("Fallback for Tree 3:", e)

    # Low Manicured Boxwood Shrub Hedges
    obj_hedge, mesh_hedge = create_mesh_object("EXT_Courtyard_Hedges", col_ext)
    obj_hedge.data.materials.append(mats["plant"])
    bm_hdg = bmesh.new()
    for hy in [-4.5, -2.5, -0.5, 1.5, 3.5]:
        add_box(bm_hdg, (-4.8, hy, 0.35), (0.50, 1.40, 0.70), mat_index=0)
    bm_hdg.to_mesh(mesh_hedge)
    bm_hdg.free()
    unwrap_box_uv(obj_hedge)

    # 4. Distant Sky Backdrop Billboard (X = -20.0m)
    obj_skyb, mesh_skyb = create_mesh_object("EXT_Sky_Backdrop_Plane", col_ext)
    obj_skyb.data.materials.append(mats["sky_billboard"])
    bm_sky = bmesh.new()
    sk_x = -20.0
    sv1 = bm_sky.verts.new((sk_x,  20.0, -1.0))
    sv2 = bm_sky.verts.new((sk_x, -20.0, -1.0))
    sv3 = bm_sky.verts.new((sk_x, -20.0, 15.0))
    sv4 = bm_sky.verts.new((sk_x,  20.0, 15.0))
    f_sky = bm_sky.faces.new((sv1, sv2, sv3, sv4))
    f_sky.material_index = 0
    uv_lsky = bm_sky.loops.layers.uv.new("UVMap")
    f_sky.loops[0][uv_lsky].uv = (1.0, 0.0)
    f_sky.loops[1][uv_lsky].uv = (0.0, 0.0)
    f_sky.loops[2][uv_lsky].uv = (0.0, 1.0)
    f_sky.loops[3][uv_lsky].uv = (1.0, 1.0)
    bm_sky.to_mesh(mesh_skyb)
    bm_sky.free()

    print("Exterior World construction complete.")

# ==============================================================================
# LIGHTING, ATMOSPHERE & CAMERA SETUP
# ==============================================================================
def setup_lighting_and_camera(mats, col_light, col_cam):
    print("Configuring Golden Hour Sunlight, Sky Dome, Ambient Fill and Camera...")
    
    scene = bpy.context.scene
    
    # 1. World Sky Dome (Bright Japanese Autumn sky)
    scene.world = bpy.data.worlds.new("World_Afternoon_Sky")
    scene.world.use_nodes = True
    w_nodes = scene.world.node_tree.nodes
    w_links = scene.world.node_tree.links
    w_nodes.clear()
    
    w_out = w_nodes.new(type="ShaderNodeOutputWorld")
    w_bg = w_nodes.new(type="ShaderNodeBackground")
    w_bg.inputs["Color"].default_value = (0.55, 0.76, 0.98, 1.0)
    w_bg.inputs["Strength"].default_value = 1.6
    w_links.new(w_bg.outputs["Background"], w_out.inputs["Surface"])

    # 2. Sunlight Engine (Primary Key: 3200K Honey-Amber @ 17.5° Elevation, 238° Azimuth)
    sun_data = bpy.data.lights.new(name="LIGHT_Sun_GoldenHour", type='SUN')
    sun_data.color = (1.0, 0.76, 0.42) # Rich 3200K golden honey
    sun_data.energy = 52.0              # Radiant intensity for glowing golden pools
    sun_data.angle = math.radians(1.4)  # Soft natural shadow falloff
    
    sun_obj = bpy.data.objects.new(name="LIGHT_Sun_GoldenHour", object_data=sun_data)
    col_light.objects.link(sun_obj)
    
    elev_rad = math.radians(17.5)
    azim_rad = math.radians(238.0)
    sun_dir = Vector((
        math.cos(elev_rad) * math.sin(azim_rad),
        math.cos(elev_rad) * math.cos(azim_rad),
        math.sin(elev_rad)
    ))
    sun_obj.location = (-10.0, -6.0, 5.0)
    rot_quat = (-sun_dir).to_track_quat('-Z', 'Y')
    sun_obj.rotation_euler = rot_quat.to_euler()

    # 3. Upward Floor Bounce Area Light (3600K amber bounce from parquet)
    bounce_data = bpy.data.lights.new(name="LIGHT_Parquet_Bounce_Fill", type='AREA')
    bounce_data.shape = 'RECTANGLE'
    bounce_data.size = 6.0
    bounce_data.size_y = 8.0
    bounce_data.color = (1.0, 0.84, 0.58)
    bounce_data.energy = 280.0
    
    bounce_obj = bpy.data.objects.new(name="LIGHT_Parquet_Bounce_Fill", object_data=bounce_data)
    col_light.objects.link(bounce_obj)
    bounce_obj.location = (0.0, 0.0, 0.05)
    bounce_obj.rotation_euler = (0.0, 0.0, 0.0)

    # 4. Soft Window Sky Ambient Area Light
    win_data = bpy.data.lights.new(name="LIGHT_Window_Sky_Fill", type='AREA')
    win_data.shape = 'RECTANGLE'
    win_data.size = 8.5
    win_data.size_y = 2.6
    win_data.color = (0.88, 0.94, 1.0)
    win_data.energy = 160.0
    win_obj = bpy.data.objects.new(name="LIGHT_Window_Sky_Fill", object_data=win_data)
    col_light.objects.link(win_obj)
    win_obj.location = (-3.8, 0.0, 1.6)
    win_obj.rotation_euler = (0, math.radians(90), 0)

    # 5. Main Cinematic Camera (Wide standard lens, framing bookcase on right, blackboard center, windows left)
    cam_data = bpy.data.cameras.new("Camera_Main_35mm")
    cam_data.lens = 27.0
    cam_data.sensor_width = 36.0
    cam_data.sensor_height = 24.0
    cam_data.dof.use_dof = False
    
    cam_obj = bpy.data.objects.new("Camera_Main_35mm", cam_data)
    col_cam.objects.link(cam_obj)
    
    # Seated perspective framing the full classroom panorama matching reference
    cam_obj.location = (1.45, -3.75, 1.22)
    cam_target = Vector((0.15, 1.40, 1.05))
    cam_dir = cam_target - cam_obj.location
    cam_rot_quat = cam_dir.to_track_quat('-Z', 'Y')
    cam_obj.rotation_euler = cam_rot_quat.to_euler()
    
    scene.camera = cam_obj
    print("Lighting and Camera setup complete.")

# ==============================================================================
# MAIN SCENE BUILD PIPELINE
# ==============================================================================
def build_houkago_classroom_scene():
    print("======================================================================")
    print("Starting Build: Afternoon Classroom (放課後 - Houkago)")
    print("======================================================================")
    
    # 1. Reset Blender Scene
    st.reset()
    
    # 2. Setup Collections Hierarchy
    col_arch = st.ensure_collection("ENV_ARCHITECTURE")
    col_furn = st.ensure_collection("ENV_FURNITURE")
    col_hero = st.ensure_collection("ENV_HERO_FESTIVAL")
    col_props = st.ensure_collection("ENV_PROPS_ENVIRONMENTAL")
    col_ext = st.ensure_collection("EXT_WORLD")
    col_light = st.ensure_collection("ENV_LIGHTING_ATMOSPHERE")
    col_cam = st.ensure_collection("CAMERAS")
    
    # 3. Setup Procedural & Texture Materials
    mats = setup_materials()
    
    # 4. Build Room Envelope & Windows
    build_architecture(mats, col_arch)
    
    # 5. Build Blackboard, Clock, Banners & Front Wall Assembly
    build_blackboard_and_front_wall(mats, col_furn, col_props)
    
    # 6. Build Tall Bookcase & Archives on Right Wall
    build_bookcase_and_right_wall(mats, col_furn, col_props)
    
    # 7. Spawn JIS Standard Desks & Chairs Grid (4x5)
    placed_desks = build_student_desks_and_chairs(mats, col_furn)
    
    # 8. Build Hero Festival Workshop Island Props
    build_hero_festival_island(mats, col_hero)
    
    # 9. Build Environmental Student Props (Bags, Cardigan, Math Notebook)
    build_environmental_props(mats, col_props, placed_desks)
    
    # 10. Construct Exterior Courtyard, Zelkova Trees and Annex Building
    build_exterior_world(mats, col_ext)
    
    # 11. Configure Golden Sunlight, Sky Dome, Volumetrics and 35mm Camera
    setup_lighting_and_camera(mats, col_light, col_cam)
    
    # 12. Save Lossless Project Deliverable
    blend_path = "scene.blend"
    st.export_blend(blend_path)
    print(f"Successfully built and exported {blend_path}!")
    print("======================================================================")

if __name__ == "__main__":
    build_houkago_classroom_scene()
