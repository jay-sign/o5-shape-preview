"""
The Rooftop Haven of the Sunlit Felines (Il Rifugio dei Tetti)
Complete Procedural Environment Script targeting Blender 5.0.
"""

import bpy
import bmesh
import math
import random
from mathutils import Vector, Matrix, Euler
import shape_tools as st

def build_materials():
    """Build all procedural shaders required for the environment."""
    mats = {}
    
    # 1. Terracotta Barrel Roof Tile (roof_tile)
    mat = bpy.data.materials.new(name="Mat_Terracotta_Tile")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.78
    
    coord = nodes.new("ShaderNodeTexCoord")
    noise = nodes.new("ShaderNodeTexNoise")
    noise.inputs["Scale"].default_value = 18.0
    noise.inputs["Detail"].default_value = 6.0
    noise.inputs["Roughness"].default_value = 0.65
    links.new(coord.outputs["Object"], noise.inputs["Vector"])
    
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.2
    ramp.color_ramp.elements[0].color = (0.75, 0.32, 0.12, 1.0) # Baked clay deep orange
    ramp.color_ramp.elements.new(0.6)
    ramp.color_ramp.elements[1].position = 0.55
    ramp.color_ramp.elements[1].color = (0.85, 0.42, 0.15, 1.0) # Sunlit terracotta
    ramp.color_ramp.elements[2].position = 0.85
    ramp.color_ramp.elements[2].color = (0.92, 0.58, 0.25, 1.0) # Weathered pale edge
    links.new(noise.outputs["Fac"], ramp.inputs["Fac"])
    
    # Lichen crusts (Xanthoria parietina - orange/mint spots)
    vor = nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 35.0
    links.new(coord.outputs["Object"], vor.inputs["Vector"])
    
    lichen_ramp = nodes.new("ShaderNodeValToRGB")
    lichen_ramp.color_ramp.elements[0].position = 0.05
    lichen_ramp.color_ramp.elements[0].color = (0.90, 0.60, 0.15, 1.0) # Bright lichen orange
    lichen_ramp.color_ramp.elements[1].position = 0.15
    lichen_ramp.color_ramp.elements[1].color = (0.62, 0.72, 0.63, 1.0) # Mint grey lichen
    links.new(vor.outputs["Distance"], lichen_ramp.inputs["Fac"])
    
    mix_lichen = nodes.new("ShaderNodeMix")
    mix_lichen.data_type = 'RGBA'
    mix_lichen.inputs["Factor"].default_value = 0.18
    links.new(ramp.outputs["Color"], mix_lichen.inputs[6])
    links.new(lichen_ramp.outputs["Color"], mix_lichen.inputs[7])
    links.new(mix_lichen.outputs["Result"], bsdf.inputs["Base Color"])
    
    # Bump
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.25
    bump.inputs["Distance"].default_value = 0.05
    links.new(noise.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["terracotta"] = mat
    
    # 2. Warm Ochre Plaster Facade (plaster)
    def make_stucco(name, base_col, sec_col):
        m = bpy.data.materials.new(name=name)
        m.use_nodes = True
        ns = m.node_tree.nodes
        ls = m.node_tree.links
        ns.clear()
        o = ns.new("ShaderNodeOutputMaterial")
        b = ns.new("ShaderNodeBsdfPrincipled")
        b.inputs["Roughness"].default_value = 0.85
        
        tc = ns.new("ShaderNodeTexCoord")
        nz = ns.new("ShaderNodeTexNoise")
        nz.inputs["Scale"].default_value = 24.0
        nz.inputs["Detail"].default_value = 8.0
        ls.new(tc.outputs["Object"], nz.inputs["Vector"])
        
        cr = ns.new("ShaderNodeValToRGB")
        cr.color_ramp.elements[0].position = 0.3
        cr.color_ramp.elements[0].color = (*base_col, 1.0)
        cr.color_ramp.elements[1].position = 0.7
        cr.color_ramp.elements[1].color = (*sec_col, 1.0)
        ls.new(nz.outputs["Fac"], cr.inputs["Fac"])
        ls.new(cr.outputs["Color"], b.inputs["Base Color"])
        
        bp = ns.new("ShaderNodeBump")
        bp.inputs["Strength"].default_value = 0.2
        bp.inputs["Distance"].default_value = 0.02
        ls.new(nz.outputs["Fac"], bp.inputs["Height"])
        ls.new(bp.outputs["Normal"], b.inputs["Normal"])
        
        ls.new(b.outputs["BSDF"], o.inputs["Surface"])
        return m
        
    mats["stucco_ochre"] = make_stucco("Mat_Stucco_Ochre", (0.91, 0.72, 0.47), (0.84, 0.60, 0.35))
    mats["stucco_peach"] = make_stucco("Mat_Stucco_Peach", (0.89, 0.61, 0.48), (0.80, 0.48, 0.36))
    mats["stucco_rose"]  = make_stucco("Mat_Stucco_Rose",  (0.85, 0.54, 0.47), (0.75, 0.42, 0.36))
    mats["stucco_olive"] = make_stucco("Mat_Stucco_Olive", (0.64, 0.66, 0.53), (0.52, 0.55, 0.42))
    mats["stucco_cream"] = make_stucco("Mat_Stucco_Cream", (0.92, 0.89, 0.81), (0.82, 0.78, 0.68))

    # 3. Weathered Chestnut Wood (wood)
    mat = bpy.data.materials.new(name="Mat_Chestnut_Wood")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.82
    
    tc = nodes.new("ShaderNodeTexCoord")
    map_node = nodes.new("ShaderNodeMapping")
    map_node.inputs["Scale"].default_value = (1.0, 15.0, 1.0) # Longitudinal grain
    links.new(tc.outputs["Object"], map_node.inputs["Vector"])
    
    wave = nodes.new("ShaderNodeTexWave")
    wave.inputs["Scale"].default_value = 4.0
    wave.inputs["Distortion"].default_value = 2.5
    wave.inputs["Detail"].default_value = 4.0
    links.new(map_node.outputs["Vector"], wave.inputs["Vector"])
    
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.3
    ramp.color_ramp.elements[0].color = (0.24, 0.19, 0.16, 1.0) # Aged dark chestnut
    ramp.color_ramp.elements[1].position = 0.7
    ramp.color_ramp.elements[1].color = (0.45, 0.36, 0.28, 1.0) # Sun-bleached grain
    links.new(wave.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.35
    bump.inputs["Distance"].default_value = 0.04
    links.new(wave.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["wood_chestnut"] = mat

    # 4. Faded Sage Green Shutters
    mat = bpy.data.materials.new(name="Mat_Shutter_Green")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.37, 0.48, 0.41, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.75
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["shutter_green"] = mat

    # 5. Limestone Rock / Retaining Walls
    mat = bpy.data.materials.new(name="Mat_Limestone")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.88
    
    tc = nodes.new("ShaderNodeTexCoord")
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 8.0
    nz.inputs["Detail"].default_value = 8.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.25
    ramp.color_ramp.elements[0].color = (0.42, 0.40, 0.38, 1.0) # Grey limestone
    ramp.color_ramp.elements[1].position = 0.75
    ramp.color_ramp.elements[1].color = (0.65, 0.60, 0.52, 1.0) # Calcified golden seam
    links.new(nz.outputs["Fac"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.4
    links.new(nz.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["limestone"] = mat

    # 6. River Cobblestones
    mat = bpy.data.materials.new(name="Mat_Cobblestone")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Specular IOR Level"].default_value = 0.65
    
    tc = nodes.new("ShaderNodeTexCoord")
    vor = nodes.new("ShaderNodeTexVoronoi")
    vor.inputs["Scale"].default_value = 14.0
    vor.feature = 'SMOOTH_F1'
    links.new(tc.outputs["Object"], vor.inputs["Vector"])
    
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.15
    ramp.color_ramp.elements[0].color = (0.18, 0.17, 0.16, 1.0) # Dark damp joints
    ramp.color_ramp.elements[1].position = 0.5
    ramp.color_ramp.elements[1].color = (0.35, 0.34, 0.32, 1.0) # Polished crown stone
    links.new(vor.outputs["Distance"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.55
    links.new(vor.outputs["Distance"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["cobblestone"] = mat

    # 7. Rusted Wrought Iron (metal_rusted)
    mat = bpy.data.materials.new(name="Mat_Wrought_Iron")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.16, 0.15, 0.15, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.85
    bsdf.inputs["Roughness"].default_value = 0.68
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["wrought_iron"] = mat

    # 8. Verdigris Copper (copper_patina)
    mat = bpy.data.materials.new(name="Mat_Copper_Patina")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.29, 0.42, 0.39, 1.0) # Verdigris turquoise
    bsdf.inputs["Roughness"].default_value = 0.72
    bsdf.inputs["Metallic"].default_value = 0.25
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["copper_patina"] = mat

    # 9. Bougainvillea Bracts (bougainvillea_bract - vibrant magenta with translucency)
    mat = bpy.data.materials.new(name="Mat_Bougainvillea_Bract")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.72, 0.15, 0.37, 1.0) # Vivid fuchsia-magenta
    bsdf.inputs["Roughness"].default_value = 0.45
    bsdf.inputs["Subsurface Weight"].default_value = 0.65 # Hybrid translucent glow
    bsdf.inputs["Subsurface Radius"].default_value = (0.9, 0.2, 0.4)
    bsdf.inputs["Subsurface Scale"].default_value = 0.08
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["bougainvillea_bract"] = mat

    # 10. Bougainvillea Leaf (glossy deep green)
    mat = bpy.data.materials.new(name="Mat_Bougainvillea_Leaf")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.22, 0.36, 0.16, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.38
    bsdf.inputs["Subsurface Weight"].default_value = 0.25
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["bougainvillea_leaf"] = mat

    # 11. White Porcelain with Cobalt Trim
    mat = bpy.data.materials.new(name="Mat_Ceramic_Saucer")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.96, 0.95, 0.93, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.12
    bsdf.inputs["Specular IOR Level"].default_value = 0.75
    
    tc = nodes.new("ShaderNodeTexCoord")
    dist = nodes.new("ShaderNodeVectorMath")
    dist.operation = 'LENGTH'
    links.new(tc.outputs["Object"], dist.inputs[0])
    
    ramp = nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.elements[0].position = 0.78
    ramp.color_ramp.elements[0].color = (0.96, 0.95, 0.93, 1.0)
    ramp.color_ramp.elements.new(0.85)
    ramp.color_ramp.elements[1].position = 0.85
    ramp.color_ramp.elements[1].color = (0.12, 0.25, 0.55, 1.0) # Cobalt Blue trim
    ramp.color_ramp.elements[2].position = 0.92
    ramp.color_ramp.elements[2].color = (0.96, 0.95, 0.93, 1.0)
    links.new(dist.outputs["Value"], ramp.inputs["Fac"])
    links.new(ramp.outputs["Color"], bsdf.inputs["Base Color"])
    
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["ceramic_saucer"] = mat

    # 12. Milk / Water Liquid
    mat = bpy.data.materials.new(name="Mat_Milk_Water")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.94, 0.95, 0.98, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.02
    bsdf.inputs["Transmission Weight"].default_value = 0.88
    bsdf.inputs["IOR"].default_value = 1.333
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["milk_water"] = mat

    # 13. Wet Paw Prints
    mat = bpy.data.materials.new(name="Mat_Wet_Paw_Print")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.32, 0.21, 0.14, 1.0) # Dark wet stain
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["Specular IOR Level"].default_value = 0.85
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["wet_paw"] = mat

    # 14. Tin Can & Fishbone
    mat = bpy.data.materials.new(name="Mat_Tin_Can")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.75, 0.75, 0.75, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.9
    bsdf.inputs["Roughness"].default_value = 0.35
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["tin_can"] = mat

    mat = bpy.data.materials.new(name="Mat_Fishbone")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.92, 0.89, 0.82, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.5
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["fishbone"] = mat

    # 15. Linen Laundry (Sun-bleached white and pastel cloths)
    mat = bpy.data.materials.new(name="Mat_Linen_White")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.95, 0.94, 0.91, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.8
    bsdf.inputs["Subsurface Weight"].default_value = 0.5 # Glows in golden sun
    bsdf.inputs["Subsurface Scale"].default_value = 0.05
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["linen_white"] = mat

    mat = bpy.data.materials.new(name="Mat_Linen_Blue")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.65, 0.78, 0.85, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.8
    bsdf.inputs["Subsurface Weight"].default_value = 0.4
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["linen_blue"] = mat

    # 16. Mediterranean Sea Water
    mat = bpy.data.materials.new(name="Mat_Sea_Water")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.11, 0.23, 0.38, 1.0) # Deep Cobalt-Cyan
    bsdf.inputs["Roughness"].default_value = 0.08
    bsdf.inputs["Specular IOR Level"].default_value = 0.8
    bsdf.inputs["Transmission Weight"].default_value = 0.6
    bsdf.inputs["IOR"].default_value = 1.333
    
    tc = nodes.new("ShaderNodeTexCoord")
    nz = nodes.new("ShaderNodeTexNoise")
    nz.inputs["Scale"].default_value = 35.0
    nz.inputs["Detail"].default_value = 4.0
    links.new(tc.outputs["Object"], nz.inputs["Vector"])
    
    bump = nodes.new("ShaderNodeBump")
    bump.inputs["Strength"].default_value = 0.12
    links.new(nz.outputs["Fac"], bump.inputs["Height"])
    links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])
    
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["sea_water"] = mat

    # 17. Terracotta Pots & Herb Flora
    mat = bpy.data.materials.new(name="Mat_Terracotta_Pot")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.75, 0.38, 0.22, 1.0)
    bsdf.inputs["Roughness"].default_value = 0.82
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["pot_clay"] = mat

    mat = bpy.data.materials.new(name="Mat_Lavender_Bloom")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.48, 0.35, 0.58, 1.0) # Lavender purple
    bsdf.inputs["Roughness"].default_value = 0.6
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["lavender"] = mat

    mat = bpy.data.materials.new(name="Mat_Geranium_Bloom")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.85, 0.12, 0.12, 1.0) # Scarlet red
    bsdf.inputs["Roughness"].default_value = 0.5
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["geranium"] = mat

    mat = bpy.data.materials.new(name="Mat_Herb_Foliage")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.28, 0.38, 0.22, 1.0) # Grey-green rosemary/catmint
    bsdf.inputs["Roughness"].default_value = 0.55
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["herb_foliage"] = mat

    # 18. Brass Bell
    mat = bpy.data.materials.new(name="Mat_Brass_Bell")
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    out = nodes.new("ShaderNodeOutputMaterial")
    bsdf = nodes.new("ShaderNodeBsdfPrincipled")
    bsdf.inputs["Base Color"].default_value = (0.75, 0.62, 0.28, 1.0)
    bsdf.inputs["Metallic"].default_value = 0.88
    bsdf.inputs["Roughness"].default_value = 0.32
    links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])
    mats["brass_bell"] = mat

    return mats

print("Material builder function defined successfully!")
