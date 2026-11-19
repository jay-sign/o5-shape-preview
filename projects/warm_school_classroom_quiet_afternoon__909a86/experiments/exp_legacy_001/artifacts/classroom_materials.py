"""
Classroom Materials Module for Blender 5.0
High-quality PBR procedural and texture shaders for Japanese High School Classroom (Golden Hour).
Accurate Linear Rec.709 color conversion for rich, deep Makoto Shinkai & Kyoto Animation tones.
"""

import os
import bpy

def srgb_to_linear(r, g, b, a=1.0):
    def conv(c):
        return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4
    return (conv(r), conv(g), conv(b), a)

def hex_to_linear(hex_str, a=1.0):
    hex_str = hex_str.lstrip('#')
    r = int(hex_str[0:2], 16) / 255.0
    g = int(hex_str[2:4], 16) / 255.0
    b = int(hex_str[4:6], 16) / 255.0
    return srgb_to_linear(r, g, b, a)

def get_or_create_material(name):
    if name in bpy.data.materials:
        mat = bpy.data.materials[name]
        mat.use_nodes = True
        mat.node_tree.nodes.clear()
        return mat
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    mat.node_tree.nodes.clear()
    return mat

def load_image_texture(nodes, image_filename):
    tex_node = nodes.new("ShaderNodeTexImage")
    path = os.path.abspath(image_filename)
    if os.path.exists(path):
        img = bpy.data.images.load(path, check_existing=True)
        tex_node.image = img
    return tex_node

def setup_all_materials():
    materials = {}

    # =========================================================================
    # 1. Honey Beech Parquet Flooring (M_Parquet_Floor) - #C68B45
    # =========================================================================
    mat = get_or_create_material("M_Parquet_Floor")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    
    tc = nodes.new("ShaderNodeTexCoord")
    map_node = nodes.new("ShaderNodeMapping")
    map_node.inputs["Scale"].default_value = (5.0, 15.0, 1.0)
    links.new(tc.outputs["Object"], map_node.inputs["Vector"])
    
    brick = nodes.new("ShaderNodeTexBrick")
    brick.inputs["Scale"].default_value = 1.0
    brick.inputs["Mortar Size"].default_value = 0.003
    brick.inputs["Mortar Smooth"].default_value = 0.3
    brick.inputs["Color1"].default_value = hex_to_linear("#C68B45") # Honey Beech
    brick.inputs["Color2"].default_value = hex_to_linear("#B57832") # Darker plank variation
    brick.inputs["Mortar"].default_value = hex_to_linear("#3D2614")
    brick.inputs["Row Height"].default_value = 0.25
    brick.inputs["Brick Width"].default_value = 1.0
    links.new(map_node.outputs["Vector"], brick.inputs["Vector"])
    
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 40.0
    noise.inputs["Detail"].default_value = 5.0
    noise.inputs["Roughness"].default_value = 0.5
    links.new(map_node.outputs["Vector"], noise.inputs["Vector"])
    
    mix_col = nodes.new("ShaderNodeMix")
    mix_col.data_type = 'RGBA'
    mix_col.inputs["Factor"].default_value = 0.12
    links.new(brick.outputs["Color"], mix_col.inputs[6])
    links.new(noise.outputs["Color"], mix_col.inputs[7])
    
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.03
    bump.inputs["Distance"].default_value = 0.01
    links.new(brick.outputs["Fac"], bump.inputs["Height"])
    
    links.new(mix_col.outputs[2], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.24
    bsdf.inputs["Specular IOR Level"].default_value = 0.70
    bsdf.inputs["Anisotropic"].default_value = 0.50
    bsdf.inputs["Anisotropic Rotation"].default_value = 0.0
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Parquet_Floor"] = mat

    # =========================================================================
    # 2. Varnished Birch Plywood Desktop (M_Desk_Wood) - #D49B55
    # =========================================================================
    mat = get_or_create_material("M_Desk_Wood")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#D49B55")
    bsdf.inputs["Roughness"].default_value = 0.22
    bsdf.inputs["Specular IOR Level"].default_value = 0.65
    bsdf.inputs["Coat Weight"].default_value = 0.50
    bsdf.inputs["Coat Roughness"].default_value = 0.10
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Desk_Wood"] = mat

    # =========================================================================
    # 3. Curved Beech Plywood Chair (M_Chair_Wood) - #B87333
    # =========================================================================
    mat = get_or_create_material("M_Chair_Wood")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#C07B38")
    bsdf.inputs["Roughness"].default_value = 0.28
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    bsdf.inputs["Coat Weight"].default_value = 0.35
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Chair_Wood"] = mat

    # =========================================================================
    # 4. Powder-Coat Grey Tubular Steel Frame (M_Steel_Grey) - #8A9097
    # =========================================================================
    mat = get_or_create_material("M_Steel_Grey")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#8A9097")
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.32
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Steel_Grey"] = mat

    # =========================================================================
    # 5. Magnetic Classroom Chalkboard (M_Chalkboard)
    # =========================================================================
    mat = get_or_create_material("M_Chalkboard")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "chalkboard_art.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.75
    bsdf.inputs["Specular IOR Level"].default_value = 0.25
    links.new(tex.outputs["Color"], bsdf.inputs["Emission Color"])
    bsdf.inputs["Emission Strength"].default_value = 0.30
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Chalkboard"] = mat

    # =========================================================================
    # 6. Chalk Sticks (White, Yellow, Pink, Blue)
    # =========================================================================
    chalk_colors = {
        "M_Chalk_White": hex_to_linear("#F5F5F5"),
        "M_Chalk_Yellow": hex_to_linear("#FDE047"),
        "M_Chalk_Pink": hex_to_linear("#F472B6"),
        "M_Chalk_Blue": hex_to_linear("#60A5FA"),
    }
    for cname, cval in chalk_colors.items():
        cmat = get_or_create_material(cname)
        cnodes = cmat.node_tree.nodes
        clinks = cmat.node_tree.links
        cout = cnodes.new("ShaderNodeOutputMaterial")
        cbsdf = cnodes.new("ShaderNodeBsdfPrincipled")
        cbsdf.inputs["Base Color"].default_value = cval
        cbsdf.inputs["Roughness"].default_value = 0.95
        clinks.new(cbsdf.outputs["BSDF"], cout.inputs["Surface"])
        materials[cname] = cmat

    # =========================================================================
    # 7. Chalk Eraser Felt & Wood
    # =========================================================================
    mat = get_or_create_material("M_Eraser_Felt")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#71717A")
    bsdf.inputs["Roughness"].default_value = 0.98
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Eraser_Felt"] = mat

    mat = get_or_create_material("M_Eraser_Wood")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#B45309")
    bsdf.inputs["Roughness"].default_value = 0.45
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Eraser_Wood"] = mat

    # =========================================================================
    # 8. Warm Cream Plaster Wall (M_Wall_Plaster) - #F4EEDB
    # =========================================================================
    mat = get_or_create_material("M_Wall_Plaster")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#F4EEDB")
    bsdf.inputs["Roughness"].default_value = 0.85
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Wall_Plaster"] = mat

    # =========================================================================
    # 9. Honey Cedar Wainscoting (M_Wainscot_Wood) - #A66329
    # =========================================================================
    mat = get_or_create_material("M_Wainscot_Wood")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#A66329")
    bsdf.inputs["Roughness"].default_value = 0.32
    bsdf.inputs["Specular IOR Level"].default_value = 0.55
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Wainscot_Wood"] = mat

    # =========================================================================
    # 10. Acoustic Ceiling Tile (M_Ceiling_Tile) - #EDE8D8
    # =========================================================================
    mat = get_or_create_material("M_Ceiling_Tile")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#EDE8D8")
    bsdf.inputs["Roughness"].default_value = 0.88
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Ceiling_Tile"] = mat

    # =========================================================================
    # 11. Champagne Aluminum Frame (M_Window_Frame) - #C4BEB0
    # =========================================================================
    mat = get_or_create_material("M_Window_Frame")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#C4BEB0")
    bsdf.inputs["Metallic"].default_value = 0.90
    bsdf.inputs["Roughness"].default_value = 0.28
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Window_Frame"] = mat

    # =========================================================================
    # 12. Architectural Glass (Crystal Clear with subtle Fresnel Reflection)
    # =========================================================================
    mat = get_or_create_material("M_Window_Glass")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    
    trans = nodes.new("ShaderNodeBsdfTransparent")
    trans.inputs["Color"].default_value = (1.0, 1.0, 1.0, 1.0)
    
    gloss = nodes.new("ShaderNodeBsdfGlossy")
    gloss.inputs["Color"].default_value = (0.95, 0.98, 1.0, 1.0)
    gloss.inputs["Roughness"].default_value = 0.01
    
    fresnel = nodes.new("ShaderNodeFresnel")
    fresnel.inputs["IOR"].default_value = 1.35
    
    mix = nodes.new("ShaderNodeMixShader")
    links.new(fresnel.outputs["Fac"], mix.inputs["Factor"])
    links.new(trans.outputs["BSDF"], mix.inputs[1])
    links.new(gloss.outputs["BSDF"], mix.inputs[2])
    links.new(mix.outputs["Shader"], out.inputs["Surface"])
    materials["M_Window_Glass"] = mat

    # =========================================================================
    # 13. Translucent Linen Curtain (M_Curtain_Linen)
    # =========================================================================
    mat = get_or_create_material("M_Curtain_Linen")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#FAF8F0")
    bsdf.inputs["Roughness"].default_value = 0.60
    bsdf.inputs["Subsurface Weight"].default_value = 0.50
    bsdf.inputs["Subsurface Radius"].default_value = (1.0, 0.85, 0.65)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Curtain_Linen"] = mat

    # =========================================================================
    # 14. Open B5 Grid Math Notebook (M_Notebook)
    # =========================================================================
    mat = get_or_create_material("M_Notebook")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "notebook_math.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.60
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Notebook"] = mat

    # =========================================================================
    # 15. A2 Cutting Mat (M_Cutting_Mat)
    # =========================================================================
    mat = get_or_create_material("M_Cutting_Mat")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "cutting_mat.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.38
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Cutting_Mat"] = mat

    # =========================================================================
    # 16. Seiko Clock (M_Clock)
    # =========================================================================
    mat = get_or_create_material("M_Clock")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "clock_face.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.18
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Clock"] = mat

    # =========================================================================
    # 17. Student Posters & Calligraphy (M_Posters)
    # =========================================================================
    mat = get_or_create_material("M_Posters")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "student_posters.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.65
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Posters"] = mat

    # =========================================================================
    # 18. Cardboard Mascot Standee (M_Mascot_Standee)
    # =========================================================================
    mat = get_or_create_material("M_Mascot_Standee")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "mascot_standee.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.60
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Mascot_Standee"] = mat

    # =========================================================================
    # 19. Glico Pocky Box (M_Pocky)
    # =========================================================================
    mat = get_or_create_material("M_Pocky")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "pocky_box.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.32
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Pocky"] = mat

    # =========================================================================
    # 20. Bookshelf Book Materials (Varied colorful spines)
    # =========================================================================
    mat = get_or_create_material("M_Book_Spines")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "book_spines.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.40
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Book_Spines"] = mat

    book_variations = {
        "M_Book_White_Binder": (hex_to_linear("#F0F0EE"), 0.35),
        "M_Book_Red": (hex_to_linear("#B91C1C"), 0.45),
        "M_Book_Green": (hex_to_linear("#15803D"), 0.45),
        "M_Book_Blue": (hex_to_linear("#1D4ED8"), 0.45),
        "M_Book_Gold": (hex_to_linear("#D97706"), 0.40),
        "M_Book_Navy": (hex_to_linear("#1E293B"), 0.45),
    }
    for bname, (bcol, brough) in book_variations.items():
        bmat = get_or_create_material(bname)
        bnodes = bmat.node_tree.nodes
        blinks = bmat.node_tree.links
        bout = bnodes.new("ShaderNodeOutputMaterial")
        bbsdf = bnodes.new("ShaderNodeBsdfPrincipled")
        bbsdf.inputs["Base Color"].default_value = bcol
        bbsdf.inputs["Roughness"].default_value = brough
        blinks.new(bbsdf.outputs["BSDF"], bout.inputs["Surface"])
        materials[bname] = bmat

    # =========================================================================
    # 21. Polka Dot Pencil Case (M_Pencil_Case)
    # =========================================================================
    mat = get_or_create_material("M_Pencil_Case")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    tex = load_image_texture(nodes, "pencil_case_pattern.png")
    links.new(tex.outputs["Color"], bsdf.inputs["Base Color"])
    bsdf.inputs["Roughness"].default_value = 0.68
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Pencil_Case"] = mat

    # =========================================================================
    # 22. Sage Green Stainless Steel Thermos (M_Thermos) - #7EA88A
    # =========================================================================
    mat = get_or_create_material("M_Thermos")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#7EA88A")
    bsdf.inputs["Metallic"].default_value = 0.20
    bsdf.inputs["Roughness"].default_value = 0.30
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Thermos"] = mat

    # =========================================================================
    # 23. Fluorescent Ceiling Tube Light (M_Fluorescent_Light)
    # =========================================================================
    mat = get_or_create_material("M_Fluorescent_Light")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#F8FAFC")
    bsdf.inputs["Emission Color"].default_value = hex_to_linear("#FEF3C7")
    bsdf.inputs["Emission Strength"].default_value = 0.6
    bsdf.inputs["Roughness"].default_value = 0.20
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Fluorescent_Light"] = mat

    # =========================================================================
    # 24. Cork Bulletin Board (M_Cork_Board) - #B47846
    # =========================================================================
    mat = get_or_create_material("M_Cork_Board")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#B47846")
    bsdf.inputs["Roughness"].default_value = 0.85
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Cork_Board"] = mat

    # =========================================================================
    # 25. Posca Marker Plastics
    # =========================================================================
    posca_colors = {
        "M_Posca_Red": hex_to_linear("#E77B68"),
        "M_Posca_Blue": hex_to_linear("#3B82F6"),
        "M_Posca_Yellow": hex_to_linear("#FACC15"),
        "M_Posca_Green": hex_to_linear("#22C55E"),
        "M_Posca_Pink": hex_to_linear("#EC4899"),
        "M_Posca_White": hex_to_linear("#F8FAFC"),
        "M_Posca_Black": hex_to_linear("#18181B"),
    }
    for pname, pval in posca_colors.items():
        pmat = get_or_create_material(pname)
        pnodes = pmat.node_tree.nodes
        plinks = pmat.node_tree.links
        pout = pnodes.new("ShaderNodeOutputMaterial")
        pbsdf = pnodes.new("ShaderNodeBsdfPrincipled")
        pbsdf.inputs["Base Color"].default_value = pval
        pbsdf.inputs["Roughness"].default_value = 0.20
        pbsdf.inputs["Specular IOR Level"].default_value = 0.50
        plinks.new(pbsdf.outputs["BSDF"], pout.inputs["Surface"])
        materials[pname] = pmat

    # =========================================================================
    # 26. Ceramic & Plant Leaves
    # =========================================================================
    mat = get_or_create_material("M_Ceramic_White")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#F1F5F9")
    bsdf.inputs["Roughness"].default_value = 0.15
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Ceramic_White"] = mat

    mat = get_or_create_material("M_Plant_Leaf")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#16A34A")
    bsdf.inputs["Roughness"].default_value = 0.35
    bsdf.inputs["Subsurface Weight"].default_value = 0.35
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Plant_Leaf"] = mat

    # =========================================================================
    # 27. Exterior Foliage / Trees (Golden Autumn Green & Ginkgo Yellow)
    # =========================================================================
    mat = get_or_create_material("M_Foliage_Autumn")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#7FA842")
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Subsurface Weight"].default_value = 0.50
    bsdf.inputs["Subsurface Radius"].default_value = (0.8, 1.0, 0.3)
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Foliage_Autumn"] = mat

    mat = get_or_create_material("M_Foliage_Ginkgo")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#EAB308")
    bsdf.inputs["Roughness"].default_value = 0.40
    bsdf.inputs["Subsurface Weight"].default_value = 0.45
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Foliage_Ginkgo"] = mat

    # =========================================================================
    # 28. Tree Bark & Exterior Concrete
    # =========================================================================
    mat = get_or_create_material("M_Tree_Bark")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#573C27")
    bsdf.inputs["Roughness"].default_value = 0.80
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Tree_Bark"] = mat

    mat = get_or_create_material("M_Ext_Concrete")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#CBD5E1")
    bsdf.inputs["Roughness"].default_value = 0.65
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Ext_Concrete"] = mat

    mat = get_or_create_material("M_Ext_Building_Wall")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#E2E8F0")
    bsdf.inputs["Roughness"].default_value = 0.60
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Ext_Building_Wall"] = mat

    # =========================================================================
    # 29. School Bag Material (Navy Nylon Fabric)
    # =========================================================================
    mat = get_or_create_material("M_Bag_Navy")
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = hex_to_linear("#1E293B")
    bsdf.inputs["Roughness"].default_value = 0.60
    bsdf.inputs["Sheen Weight"].default_value = 0.40
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    materials["M_Bag_Navy"] = mat

    return materials
