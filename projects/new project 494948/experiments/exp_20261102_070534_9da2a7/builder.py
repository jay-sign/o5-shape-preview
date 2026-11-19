import xml.etree.ElementTree as ET
import os

def compose_model_xml(candidate_name, world_xml_path="world.xml", live_load_scale=1.0, is_ablated=None):
    """
    Composes candidate tower overlay onto world.xml.
    Candidate archetypes:
      - c_moment_frame
      - c_x_braced
      - c_tuned_mass_damper
      - c_base_isolated
      - c_outrigger_core
    """
    tree = ET.parse(world_xml_path)
    root = tree.getroot()
    
    # 1. Add assets (materials for structural steel, concrete, dampers, isolators)
    asset = root.find("asset")
    if asset is None:
        asset = ET.SubElement(root, "asset")
        
    ET.SubElement(asset, "material", name="mat_steel", rgba="0.35 0.42 0.52 1.0", reflectance="0.3", shininess="0.5")
    ET.SubElement(asset, "material", name="mat_concrete", rgba="0.75 0.75 0.78 1.0", reflectance="0.1")
    ET.SubElement(asset, "material", name="mat_brace", rgba="0.95 0.62 0.12 1.0", reflectance="0.4")
    ET.SubElement(asset, "material", name="mat_damper", rgba="0.65 0.35 0.95 1.0", reflectance="0.5")
    ET.SubElement(asset, "material", name="mat_isolator", rgba="0.05 0.75 0.85 1.0", reflectance="0.5")
    ET.SubElement(asset, "material", name="mat_core", rgba="0.15 0.65 0.60 1.0", reflectance="0.2")
    ET.SubElement(asset, "material", name="mat_table", rgba="0.20 0.22 0.25 1.0", reflectance="0.2")
    ET.SubElement(asset, "material", name="mat_moat", rgba="0.80 0.20 0.20 0.4", reflectance="0.1")
    
    # 2. Add cameras to worldbody
    worldbody = root.find("worldbody")
    ET.SubElement(worldbody, "camera", name="e_camera_front", pos="0 -34 11", xyaxes="1 0 0 0 0.316 0.949", fovy="48")
    ET.SubElement(worldbody, "camera", name="e_camera_isometric", pos="-26 -26 22", xyaxes="0.707 -0.707 0 0.408 0.408 0.816", fovy="52")
    
    # 3. Shake table overlay body
    table_body = ET.SubElement(worldbody, "body", name="e_shake_table", pos="0 0 0.2")
    ET.SubElement(table_body, "geom", name="geom_table_top", type="box", size="6.0 6.0 0.15", material="mat_table", mass="30000", contype="0", conaffinity="0")
    ET.SubElement(table_body, "site", name="shake_table_surface", pos="0 0 0.15", size="0.2", rgba="0 1 0 0")
    ET.SubElement(table_body, "site", name="tower_base_anchor", pos="0 0 0.15", size="0.2", rgba="1 1 0 0")
    
    num_stories = 6
    story_h = 3.5
    footprint = 8.0
    half_fp = footprint / 2.0
    nominal_floor_mass = 40000.0 * live_load_scale
    
    is_base_isolated = (candidate_name == "c_base_isolated")
    if is_base_isolated and (is_ablated == "decoupling"):
        is_base_isolated = False
        
    parent_body = table_body
    
    # If base isolated, insert isolation bearing layer at ground level
    if is_base_isolated:
        iso_body = ET.SubElement(table_body, "body", name="iso_bearing_plinth", pos="0 0 0.5")
        for cx in [-half_fp, half_fp]:
            for cy in [-half_fp, half_fp]:
                ET.SubElement(iso_body, "geom", type="cylinder", size="0.6 0.25", pos=f"{cx} {cy} -0.25", material="mat_isolator", mass="1000", contype="0", conaffinity="0")
                
        # Plinth slab
        ET.SubElement(iso_body, "geom", name="geom_iso_plinth", type="box", size="4.4 4.4 0.1", pos="0 0 0.0", material="mat_concrete", mass="15000", contype="0", conaffinity="0")
        
        # Lead-Rubber Bearing parameters:
        # Calibrated for T_iso ~ 1.8 - 2.0s with ~25% effective damping
        k_iso = 3.2e6
        c_iso = 4.5e5 if is_ablated != "damping" else 1000.0
        
        ET.SubElement(iso_body, "joint", name="iso_x", type="slide", axis="1 0 0", pos="0 0 0", stiffness=str(k_iso), damping=str(c_iso), limited="true", range="-0.45 0.45", solreflimit="0.04 1", solimplimit="0.9 0.95 0.01")
        ET.SubElement(iso_body, "joint", name="iso_y", type="slide", axis="0 1 0", pos="0 0 0", stiffness=str(k_iso), damping=str(c_iso), limited="true", range="-0.45 0.45", solreflimit="0.04 1", solimplimit="0.9 0.95 0.01")
        parent_body = iso_body
        
    # Story stiffness parameters
    # Baseline moment frame: T1 ~ 0.88 s -> k_story ~ 2.8e7 N/m
    # X-braced: k_story ~ 9.0e7 N/m
    # Outrigger core: k_story ~ 5.5e7 N/m
    if candidate_name == "c_x_braced":
        k_story = 9.0e7
        c_story = 3.5e5 if is_ablated != "damping" else 1000.0
    elif candidate_name == "c_outrigger_core":
        k_story = 5.5e7
        c_story = 2.5e5 if is_ablated != "damping" else 1000.0
    elif candidate_name == "c_base_isolated":
        # Stiff superstructure above isolator
        k_story = 6.5e7
        c_story = 2.5e5 if is_ablated != "damping" else 1000.0
    else: # c_moment_frame and c_tuned_mass_damper
        k_story = 2.8e7
        c_story = 1.5e5 if is_ablated != "damping" else 1000.0
        
    for s in range(1, num_stories + 1):
        story_body = ET.SubElement(parent_body, "body", name=f"story_{s}", pos=f"0 0 {story_h}")
        
        ET.SubElement(story_body, "joint", name=f"joint_story_{s}_x", type="slide", axis="1 0 0", pos="0 0 0", stiffness=str(k_story), damping=str(c_story))
        ET.SubElement(story_body, "joint", name=f"joint_story_{s}_y", type="slide", axis="0 1 0", pos="0 0 0", stiffness=str(k_story), damping=str(c_story))
        
        # Floor slab geom (box 8m x 8m x 0.3m)
        ET.SubElement(story_body, "geom", name=f"geom_slab_{s}", type="box", size="4.0 4.0 0.15", pos="0 0 0.0", material="mat_concrete", mass=str(nominal_floor_mass), contype="0", conaffinity="0")
        
        # 4 Corner columns
        col_r = 0.25
        col_h = story_h / 2.0
        for cx in [-3.7, 3.7]:
            for cy in [-3.7, 3.7]:
                ET.SubElement(story_body, "geom", name=f"geom_col_{s}_{cx}_{cy}", type="cylinder", size=f"{col_r} {col_h}", pos=f"{cx} {cy} {-col_h}", material="mat_steel", mass="800", contype="0", conaffinity="0")
                
        if candidate_name == "c_x_braced":
            brace_r = 0.12
            ET.SubElement(story_body, "geom", type="capsule", fromto=f"-3.7 -3.7 {-story_h} 3.7 -3.7 0", size=f"{brace_r}", material="mat_brace", mass="300", contype="0", conaffinity="0")
            ET.SubElement(story_body, "geom", type="capsule", fromto=f"3.7 -3.7 {-story_h} -3.7 -3.7 0", size=f"{brace_r}", material="mat_brace", mass="300", contype="0", conaffinity="0")
            ET.SubElement(story_body, "geom", type="capsule", fromto=f"-3.7 3.7 {-story_h} 3.7 3.7 0", size=f"{brace_r}", material="mat_brace", mass="300", contype="0", conaffinity="0")
            ET.SubElement(story_body, "geom", type="capsule", fromto=f"3.7 3.7 {-story_h} -3.7 3.7 0", size=f"{brace_r}", material="mat_brace", mass="300", contype="0", conaffinity="0")
            
        elif candidate_name == "c_outrigger_core":
            ET.SubElement(story_body, "geom", name=f"geom_core_{s}", type="box", size=f"1.5 1.5 {col_h}", pos=f"0 0 {-col_h}", material="mat_core", mass="4000", contype="0", conaffinity="0")
            if s in [3, 6]:
                for cx in [-3.7, 3.7]:
                    ET.SubElement(story_body, "geom", type="capsule", fromto=f"0 0 0 {cx} 0 0", size="0.2", material="mat_brace", mass="400", contype="0", conaffinity="0")
                for cy in [-3.7, 3.7]:
                    ET.SubElement(story_body, "geom", type="capsule", fromto=f"0 0 0 0 {cy} 0", size="0.2", material="mat_brace", mass="400", contype="0", conaffinity="0")
                    
        elif candidate_name == "c_tuned_mass_damper" and s == 6 and is_ablated != "decoupling":
            k_tmd = 3.13e5
            c_tmd = 8.66e3 if is_ablated != "damping" else 100.0
            tmd_body = ET.SubElement(story_body, "body", name="tmd_mass_body", pos="0 0 -1.5")
            ET.SubElement(tmd_body, "geom", name="geom_tmd_sphere", type="sphere", size="0.9", material="mat_damper", mass="6000", contype="0", conaffinity="0")
            ET.SubElement(tmd_body, "joint", name="tmd_x", type="slide", axis="1 0 0", pos="0 0 0", stiffness=str(k_tmd), damping=str(c_tmd))
            ET.SubElement(tmd_body, "joint", name="tmd_y", type="slide", axis="0 1 0", pos="0 0 0", stiffness=str(k_tmd), damping=str(c_tmd))
            
        if s == 6:
            ET.SubElement(story_body, "site", name="tower_roof_anchor", pos="0 0 0.15", size="0.2", rgba="1 0 0 1")
            
        parent_body = story_body
        
    return ET.tostring(root, encoding="unicode")
