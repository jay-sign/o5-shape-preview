import bpy
import bmesh
import math
from mathutils import Vector, Matrix, Euler
import random

def create_pbr_material(name, base_color=(0.8, 0.8, 0.8, 1.0), roughness=0.5, metallic=0.0, specular=0.5, transmission=0.0, ior=1.45, sss_weight=0.0, sss_color=None, clearcoat=0.0):
    mat = bpy.data.materials.get(name)
    if mat:
        bpy.data.materials.remove(mat)
    mat = bpy.data.materials.new(name=name)
    mat.use_nodes = True
    nodes = mat.node_tree.nodes
    links = mat.node_tree.links
    nodes.clear()
    
    output = nodes.new(type='ShaderNodeOutputMaterial')
    bsdf = nodes.new(type='ShaderNodeBsdfPrincipled')
    bsdf.inputs['Base Color'].default_value = base_color
    bsdf.inputs['Roughness'].default_value = roughness
    bsdf.inputs['Metallic'].default_value = metallic
    bsdf.inputs['IOR'].default_value = ior
    
    # Check available inputs for Blender 5.0 Principled BSDF
    if 'Specular IOR Level' in bsdf.inputs:
        bsdf.inputs['Specular IOR Level'].default_value = specular
    elif 'Specular' in bsdf.inputs:
        bsdf.inputs['Specular'].default_value = specular
        
    if 'Transmission Weight' in bsdf.inputs:
        bsdf.inputs['Transmission Weight'].default_value = transmission
    elif 'Transmission' in bsdf.inputs:
        bsdf.inputs['Transmission'].default_value = transmission
        
    if sss_weight > 0:
        if 'Subsurface Weight' in bsdf.inputs:
            bsdf.inputs['Subsurface Weight'].default_value = sss_weight
            if sss_color and 'Subsurface Color' in bsdf.inputs:
                bsdf.inputs['Subsurface Color'].default_value = sss_color
            if sss_color and 'Subsurface Radius' in bsdf.inputs:
                bsdf.inputs['Subsurface Radius'].default_value = (sss_color[0]*0.1, sss_color[1]*0.1, sss_color[2]*0.1)
        elif 'Subsurface' in bsdf.inputs:
            bsdf.inputs['Subsurface'].default_value = sss_weight
            if sss_color and 'Subsurface Color' in bsdf.inputs:
                bsdf.inputs['Subsurface Color'].default_value = sss_color
                
    if clearcoat > 0:
        if 'Coat Weight' in bsdf.inputs:
            bsdf.inputs['Coat Weight'].default_value = clearcoat
            if 'Coat Roughness' in bsdf.inputs:
                bsdf.inputs['Coat Roughness'].default_value = 0.05
        elif 'Clearcoat' in bsdf.inputs:
            bsdf.inputs['Clearcoat'].default_value = clearcoat
            if 'Clearcoat Roughness' in bsdf.inputs:
                bsdf.inputs['Clearcoat Roughness'].default_value = 0.05
                
    links.new(bsdf.outputs['BSDF'], output.inputs['Surface'])
    return mat

def test_mats():
    print("Testing materials...")
    m1 = create_pbr_material("Mat_Test_Grass", base_color=(0.3, 0.5, 0.15, 1.0), roughness=0.3, sss_weight=0.5, sss_color=(0.4, 0.6, 0.1, 1.0))
    m2 = create_pbr_material("Mat_Test_Water", base_color=(0.1, 0.2, 0.2, 1.0), roughness=0.02, transmission=1.0, ior=1.333)
    print("Materials created successfully:", m1.name, m2.name)

if __name__ == "__main__":
    test_mats()
