import os
import sys
import numpy as np

exp_dir = os.path.dirname(os.path.abspath(__file__))
if exp_dir not in sys.path:
    sys.path.insert(0, exp_dir)

import mujoco
from builder import compose_model_xml
from seismic import generate_kobe_accelerogram, generate_el_centro_accelerogram

def evaluate(candidate, scenario=None, seed=42, run=None):
    if isinstance(candidate, dict):
        cand_name = candidate.get("name", "c_moment_frame")
    else:
        cand_name = str(candidate)
        
    scenario = scenario or {}
    pga = float(scenario.get("pga", 0.70))
    incidence_angle_deg = float(scenario.get("incidence_angle", 0.0))
    freq_scale = float(scenario.get("frequency_scale", 1.0))
    nominal_live_load = float(scenario.get("floor_live_load", 1.0))
    record_type = str(scenario.get("record", "kobe")).lower()
    ablation = scenario.get("ablation", None)
    
    rng = np.random.RandomState(seed)
    live_load_perturbation = nominal_live_load * (1.0 + rng.uniform(-0.20, 0.20))
    
    dt = 0.002
    total_duration = 30.0
    pga_ms2 = pga * 9.81
    
    if record_type == "el_centro":
        t_arr, acc_1d, vel_1d, disp_1d = generate_el_centro_accelerogram(dt=dt, duration=total_duration, pga_target=pga_ms2)
    else:
        t_arr, acc_1d, vel_1d, disp_1d = generate_kobe_accelerogram(dt=dt, duration=total_duration, pga_target=pga_ms2)
        
    if abs(freq_scale - 1.0) > 1e-4:
        t_scaled = t_arr * freq_scale
        acc_1d = np.interp(t_arr, t_scaled, acc_1d, left=0.0, right=0.0)
        vel_1d = np.interp(t_arr, t_scaled, vel_1d, left=0.0, right=0.0)
        disp_1d = np.interp(t_arr, t_scaled, disp_1d, left=0.0, right=0.0)
        
    theta_rad = np.radians(incidence_angle_deg)
    acc_x = acc_1d * np.cos(theta_rad)
    acc_y = acc_1d * np.sin(theta_rad)
    
    world_xml_path = os.path.join(os.path.dirname(exp_dir), "..", "world.xml")
    if not os.path.exists(world_xml_path):
        world_xml_path = "world.xml"
        
    xml_str = compose_model_xml(
        candidate_name=cand_name,
        world_xml_path=world_xml_path,
        live_load_scale=live_load_perturbation,
        is_ablated=ablation
    )
    
    model = mujoco.MjModel.from_xml_string(xml_str)
    data = mujoco.MjData(model)
    
    story_h = 3.5
    H_total = 21.0
    num_stories = 6
    nominal_floor_mass = 40000.0 * live_load_perturbation
    W_total = (num_stories * nominal_floor_mass) * 9.81
    
    is_base_isolated = (cand_name == "c_base_isolated" and ablation != "decoupling")
    
    story_jnt_x_ids = [model.joint(f"joint_story_{s}_x").id for s in range(1, 7)]
    story_jnt_y_ids = [model.joint(f"joint_story_{s}_y").id for s in range(1, 7)]
    story_qpos_x_adr = [model.jnt_qposadr[jid] for jid in story_jnt_x_ids]
    story_qpos_y_adr = [model.jnt_qposadr[jid] for jid in story_jnt_y_ids]
    story_qvel_x_adr = [model.jnt_dofadr[jid] for jid in story_jnt_x_ids]
    story_qvel_y_adr = [model.jnt_dofadr[jid] for jid in story_jnt_y_ids]
    
    if is_base_isolated:
        iso_x_id = model.joint("iso_x").id
        iso_y_id = model.joint("iso_y").id
        iso_qpos_x_adr = model.jnt_qposadr[iso_x_id]
        iso_qpos_y_adr = model.jnt_qposadr[iso_y_id]
        iso_qvel_x_adr = model.jnt_dofadr[iso_x_id]
        iso_qvel_y_adr = model.jnt_dofadr[iso_y_id]
        k_iso = model.jnt_stiffness[iso_x_id]
        c_iso = model.dof_damping[iso_qvel_x_adr]
    else:
        k1 = model.jnt_stiffness[story_jnt_x_ids[0]]
        c1 = model.dof_damping[story_qvel_x_adr[0]]
        
    # Yield drift thresholds based on lateral-force system
    if cand_name == "c_x_braced":
        dy_ratio = 0.0075
    elif cand_name == "c_outrigger_core":
        dy_ratio = 0.0110
    elif cand_name == "c_base_isolated":
        dy_ratio = 0.0150
    else:
        dy_ratio = 0.0125
        
    theta_u = 0.040 # 4.0% ultimate plastic drift capacity
    
    peak_idr_per_story = np.zeros(num_stories)
    peak_floor_accel_per_story = np.zeros(num_stories)
    plastic_damage_per_story = np.zeros(num_stories)
    peak_roof_drift = 0.0
    peak_base_shear = 0.0
    collapsed = False
    
    num_steps = len(t_arr)
    
    for step_idx in range(num_steps):
        ax = acc_x[step_idx]
        ay = acc_y[step_idx]
        
        model.opt.gravity[0] = -ax
        model.opt.gravity[1] = -ay
        model.opt.gravity[2] = -9.81
        
        mujoco.mj_step(model, data)
        
        if np.isnan(data.qpos).any() or np.isnan(data.qvel).any():
            collapsed = True
            break
            
        # Base shear calculation
        if is_base_isolated:
            iso_dx = data.qpos[iso_qpos_x_adr]
            iso_dy = data.qpos[iso_qpos_y_adr]
            iso_vx = data.qvel[iso_qvel_x_adr]
            iso_vy = data.qvel[iso_qvel_y_adr]
            v_base_x = k_iso * iso_dx + c_iso * iso_vx
            v_base_y = k_iso * iso_dy + c_iso * iso_vy
            v_base_inst = np.sqrt(v_base_x**2 + v_base_y**2)
            if v_base_inst > peak_base_shear:
                peak_base_shear = v_base_inst
        else:
            dx1 = data.qpos[story_qpos_x_adr[0]]
            dy1 = data.qpos[story_qpos_y_adr[0]]
            vx1 = data.qvel[story_qvel_x_adr[0]]
            vy1 = data.qvel[story_qvel_y_adr[0]]
            v_base_x = k1 * dx1 + c1 * vx1
            v_base_y = k1 * dy1 + c1 * vy1
            v_base_inst = np.sqrt(v_base_x**2 + v_base_y**2)
            if v_base_inst > peak_base_shear:
                peak_base_shear = v_base_inst
                
        # Inter-story drifts and floor accelerations
        rel_acc_x = data.qacc[iso_qvel_x_adr] if is_base_isolated else 0.0
        rel_acc_y = data.qacc[iso_qvel_y_adr] if is_base_isolated else 0.0
        
        disp_x_accum = data.qpos[iso_qpos_x_adr] if is_base_isolated else 0.0
        disp_y_accum = data.qpos[iso_qpos_y_adr] if is_base_isolated else 0.0
        
        for s_idx in range(num_stories):
            dx_s = data.qpos[story_qpos_x_adr[s_idx]]
            dy_s = data.qpos[story_qpos_y_adr[s_idx]]
            drift_s = np.sqrt(dx_s**2 + dy_s**2)
            idr_s = (drift_s / story_h) * 100.0
            
            if idr_s > peak_idr_per_story[s_idx]:
                peak_idr_per_story[s_idx] = idr_s
                
            if (idr_s / 100.0) > dy_ratio:
                pl_strain = (idr_s / 100.0) - dy_ratio
                dmg = min(1.0, pl_strain / theta_u)
                if dmg > plastic_damage_per_story[s_idx]:
                    plastic_damage_per_story[s_idx] = dmg
                    
            disp_x_accum += dx_s
            disp_y_accum += dy_s
            
            rel_acc_x += data.qacc[story_qvel_x_adr[s_idx]]
            rel_acc_y += data.qacc[story_qvel_y_adr[s_idx]]
            
            abs_acc_x = ax + rel_acc_x
            abs_acc_y = ay + rel_acc_y
            floor_acc_g = np.sqrt(abs_acc_x**2 + abs_acc_y**2) / 9.81
            if floor_acc_g > peak_floor_accel_per_story[s_idx]:
                peak_floor_accel_per_story[s_idx] = floor_acc_g
                
        roof_drift_inst = np.sqrt(disp_x_accum**2 + disp_y_accum**2)
        if roof_drift_inst > peak_roof_drift:
            peak_roof_drift = roof_drift_inst
            
        if np.max(peak_idr_per_story) > 6.0:
            collapsed = True
            break
            
    if collapsed:
        survival_state = 0
        residual_drift_ratio = 10.0
        cum_damage = 1.0
        max_idr = max(np.max(peak_idr_per_story), 6.5)
        max_floor_accel = np.max(peak_floor_accel_per_story)
        base_shear_coeff = peak_base_shear / W_total
        resilience_score = 0.0
    else:
        survival_state = 1
        res_x = sum(data.qpos[story_qpos_x_adr[s]] for s in range(num_stories))
        res_y = sum(data.qpos[story_qpos_y_adr[s]] for s in range(num_stories))
        if is_base_isolated:
            res_x += data.qpos[iso_qpos_x_adr]
            res_y += data.qpos[iso_qpos_y_adr]
        res_dist = np.sqrt(res_x**2 + res_y**2)
        residual_drift_ratio = (res_dist / H_total) * 100.0
        
        cum_damage = float(np.mean(plastic_damage_per_story))
        max_idr = float(np.max(peak_idr_per_story))
        max_floor_accel = float(np.max(peak_floor_accel_per_story))
        base_shear_coeff = float(peak_base_shear / W_total)
        
        penalty = 0.25 * (
            (max_idr / 2.0) +
            (max_floor_accel / 1.5) +
            (cum_damage / 0.4) +
            (residual_drift_ratio / 0.5)
        )
        resilience_score = float(100.0 * np.exp(-penalty))
        
    return {
        "m_survival_state": int(survival_state),
        "m_peak_interstory_drift_ratio": float(np.round(max_idr, 3)),
        "m_peak_roof_drift": float(np.round(peak_roof_drift, 3)),
        "m_peak_floor_accel": float(np.round(max_floor_accel, 3)),
        "m_base_shear_coeff": float(np.round(base_shear_coeff, 3)),
        "m_cumulative_plastic_damage": float(np.round(cum_damage, 3)),
        "m_residual_drift_ratio": float(np.round(residual_drift_ratio, 3)),
        "m_resilience_score": float(np.round(resilience_score, 2))
    }

if __name__ == "__main__":
    for cand in ["c_moment_frame", "c_x_braced", "c_tuned_mass_damper", "c_base_isolated", "c_outrigger_core"]:
        res = evaluate(cand, {"pga": 0.70}, seed=101)
        print(f"=== {cand} ===")
        for k, v in res.items():
            print(f"  {k}: {v}")
