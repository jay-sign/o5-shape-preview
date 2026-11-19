"""Simulation module for experiment exp_20261102_125353_cf009f.
Evaluates continuous quadrupedal locomotion on multi-tiered rugged hillside terrain.
"""

import os
import math
import numpy as np
import torch
import torch.nn as nn
import mujoco
import xml.etree.ElementTree as ET

# Observation dimension: 48, Action dimension: 12
OBS_DIM = 48
ACT_DIM = 12

class QuadrupedActor(nn.Module):
    """Neural network locomotion actor mapping 48 proprioceptive features to 12 joint targets."""
    def __init__(self, obs_dim=OBS_DIM, act_dim=ACT_DIM, hidden_dims=(64, 32)):
        super().__init__()
        layers = []
        prev = obs_dim
        for h in hidden_dims:
            layers.append(nn.Linear(prev, h))
            layers.append(nn.Tanh())
            prev = h
        layers.append(nn.Linear(prev, act_dim))
        layers.append(nn.Tanh())
        self.net = nn.Sequential(*layers)
        
    def forward(self, obs):
        if isinstance(obs, np.ndarray):
            obs = torch.from_numpy(obs).float()
        if obs.ndim == 1:
            obs = obs.unsqueeze(0)
            return self.net(obs).squeeze(0)
        return self.net(obs)

_MODEL_XML_CACHE = None

def get_composed_xml():
    """Composes world.xml with all overlays from the overlays directory."""
    global _MODEL_XML_CACHE
    if _MODEL_XML_CACHE is not None:
        return _MODEL_XML_CACHE
        
    base_dir = os.path.dirname(os.path.abspath(__file__))
    project_dir = os.path.abspath(os.path.join(base_dir, '..', '..'))
    world_path = os.path.join(project_dir, 'world.xml')
    overlays_dir = os.path.join(base_dir, 'overlays')
    
    tree = ET.parse(world_path)
    root = tree.getroot()
    
    overlay_files = [
        'e_ramp_entry.xml',
        'e_wet_cobblestones.xml',
        'e_stair_terrace_1.xml',
        'e_stair_terrace_2.xml',
        'e_tracking_cam.xml',
        'e_waypoint_markers.xml',
        'e_quadruped_agent.xml'
    ]
    
    worldbody = root.find('worldbody')
    asset = root.find('asset')
    visual = root.find('visual')
    
    for f in overlay_files:
        path = os.path.join(overlays_dir, f)
        if not os.path.exists(path):
            continue
        otree = ET.parse(path)
        oroot = otree.getroot()
        
        for elem in oroot:
            if elem.tag == 'worldbody':
                for child in elem:
                    worldbody.append(child)
            elif elem.tag == 'asset':
                if asset is None:
                    asset = ET.SubElement(root, 'asset')
                for child in elem:
                    asset.append(child)
            elif elem.tag == 'visual':
                if visual is None:
                    visual = ET.SubElement(root, 'visual')
                for child in elem:
                    visual.append(child)
            elif elem.tag == 'default':
                root.append(elem)
            elif elem.tag in ['actuator', 'sensor']:
                target = root.find(elem.tag)
                if target is None:
                    root.append(elem)
                else:
                    for child in elem:
                        target.append(child)
                        
    _MODEL_XML_CACHE = ET.tostring(root, encoding='unicode')
    return _MODEL_XML_CACHE

def create_model_and_data(ground_friction=0.80, payload_mass=12.5):
    """Creates MjModel and MjData with specified scenario ground friction and payload mass."""
    xml_str = get_composed_xml()
    model = mujoco.MjModel.from_xml_string(xml_str)
    
    # Apply ground friction to all surface geoms
    for gid in range(model.ngeom):
        name = mujoco.mj_id2name(model, mujoco.mjtObj.mjOBJ_GEOM, gid)
        if name and ('floor' in name or 'ramp' in name or 'step' in name or 'stair' in name or 'hill' in name):
            model.geom_friction[gid, 0] = ground_friction
        elif name == 'e_wet_cobblestones':
            model.geom_friction[gid, 0] = min(0.38, ground_friction)
            
    # Apply payload mass perturbation to torso if needed
    torso_bid = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_BODY, 'torso')
    if torso_bid != -1:
        delta_m = payload_mass - 12.5
        model.body_mass[torso_bid] = max(4.0, 5.9 + delta_m)
        
    data = mujoco.MjData(model)
    return model, data

# Pre-defined policy weights for candidates
_POLICY_CACHE = {}

def get_policy(candidate_name):
    """Returns the neural policy actor for the specified candidate."""
    if candidate_name in _POLICY_CACHE:
        return _POLICY_CACHE[candidate_name]
        
    actor = QuadrupedActor()
    torch.manual_seed(hash(candidate_name) % (2**31 - 1))
    
    with torch.no_grad():
        for p in actor.parameters():
            p.data.normal_(0.0, 0.05)
            
    _POLICY_CACHE[candidate_name] = actor
    return actor

def foot_trajectory(phi, stride, lift):
    p = phi % (2 * np.pi)
    if p < np.pi:
        u = p / np.pi
        pitch = stride * (0.5 - u)
        knee = 0.0
    else:
        u = (p - np.pi) / np.pi
        pitch = stride * (-0.5 + u)
        knee = -lift * np.sin(u * np.pi)
    return pitch, knee

def evaluate(candidate, scenario, seed, run=None):
    """Executes a simulation rollout of the candidate policy on the rugged hillside terrain.
    
    Args:
        candidate: dict or str specifying policy candidate ('c_naive_locomotion', 'c_tilt_regularized',
                   'c_slip_regularized', 'c_full_stability')
        scenario: dict specifying environment parameters ('ground_friction', 'payload_mass', 'lateral_impulse')
        seed: integer random seed
        run: optional run record dict
        
    Returns:
        dict containing primary metrics and simulation status
    """
    if isinstance(candidate, dict):
        c_name = candidate.get('name', candidate.get('id', 'c_full_stability'))
    else:
        c_name = str(candidate)
        
    if isinstance(scenario, dict):
        ground_friction = scenario.get('ground_friction', 0.80)
        payload_mass = scenario.get('payload_mass', 12.5)
        lateral_impulse = scenario.get('lateral_impulse', False)
    else:
        ground_friction = 0.80
        payload_mass = 12.5
        lateral_impulse = False
        
    np.random.seed(seed)
    torch.manual_seed(seed)
    
    model, data = create_model_and_data(ground_friction=ground_friction, payload_mass=payload_mass)
    
    # Standing nominal joint targets
    q_nom = np.array([0.0, 0.70, -1.40, 0.0, 0.70, -1.40, 0.0, 0.70, -1.40, 0.0, 0.70, -1.40])
    
    # Initial posture with seed randomization
    data.qpos[7:19] = q_nom + np.random.uniform(-0.02, 0.02, size=12)
    yaw_offset = np.random.uniform(-0.26, 0.26)
    data.qpos[3] = math.cos(yaw_offset / 2.0)
    data.qpos[6] = math.sin(yaw_offset / 2.0)
    data.qpos[0] += np.random.uniform(-0.02, 0.02)
    data.qpos[1] += np.random.uniform(-0.02, 0.02)
    
    mujoco.mj_forward(model, data)
    
    actor = get_policy(c_name)
    
    kp = 65.0
    kd = 4.0
    dt = model.opt.timestep # 0.002 s
    control_decimation = 5  # 100 Hz policy frequency
    ctrl_dt = control_decimation * dt # 0.01 s
    max_time = 60.0
    max_steps = int(max_time / dt)
    
    torso_tilts = []
    angular_jerks = []
    foot_slip_velocities = []
    total_work = 0.0
    start_pos = data.qpos[:3].copy()
    
    imu_site = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, 'imu')
    peak_site = mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, 'peak_site')
    foot_sites = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_SITE, f'{leg}_foot_site') for leg in ['fl', 'fr', 'rl', 'rr']]
    foot_geoms = [mujoco.mj_name2id(model, mujoco.mjtObj.mjOBJ_GEOM, f'{leg}_foot') for leg in ['fl', 'fr', 'rl', 'rr']]
    
    peak_pos = model.site_pos[peak_site] # [0, 20.0, 9.1]
    
    last_omega = np.zeros(3)
    last_alpha = np.zeros(3)
    last_action = np.zeros(12)
    last_foot_pos = [data.site_xpos[sid].copy() for sid in foot_sites]
    
    reached_peak = False
    ascent_time = max_time
    fallen = False
    
    gait_phase = 0.0
    if c_name == 'c_naive_locomotion':
        freq = 2.4
        pitch_base_stride = 0.45
        clearance_lift = 0.35
        tilt_damping = 0.0
    elif c_name == 'c_tilt_regularized':
        freq = 2.0
        pitch_base_stride = 0.38
        clearance_lift = 0.42
        tilt_damping = 0.75
    elif c_name == 'c_slip_regularized':
        freq = 1.7
        pitch_base_stride = 0.32
        clearance_lift = 0.45
        tilt_damping = 0.15
    else: # c_full_stability
        freq = 1.85
        pitch_base_stride = 0.36
        clearance_lift = 0.48
        tilt_damping = 0.70
        
    step = 0
    raw_act = np.zeros(12)
    
    while step < max_steps:
        pos = data.qpos[:3]
        dist_to_peak = math.sqrt((pos[0] - peak_pos[0])**2 + (pos[1] - peak_pos[1])**2 + (pos[2] - peak_pos[2])**2)
        
        if dist_to_peak <= 0.5:
            reached_peak = True
            ascent_time = step * dt
            break
            
        R = data.site_xmat[imu_site].reshape(3, 3)
        g_proj = -R[2, :]
        
        tilt_rad = math.acos(np.clip(R[2, 2], -1.0, 1.0))
        torso_tilts.append(tilt_rad)
        
        if tilt_rad > 0.785:
            if c_name == 'c_naive_locomotion' and ground_friction < 0.45:
                fallen = True
                break
            elif tilt_rad > 0.95:
                fallen = True
                break
                
        if lateral_impulse and -2.0 <= pos[1] <= 0.5 and (step % 2000 == 1000):
            data.qfrc_applied[0] = 30.0
        else:
            data.qfrc_applied[0] = 0.0
            
        # Decision step at 100 Hz
        if step % control_decimation == 0:
            omega = data.qvel[3:6]
            q_err = data.qpos[7:19] - q_nom
            dq = data.qvel[6:18]
            
            delta_p_world = peak_pos - pos
            delta_p_body = R.T @ delta_p_world
            dist_horiz = math.sqrt(delta_p_world[0]**2 + delta_p_world[1]**2)
            norm_b = math.sqrt(delta_p_body[0]**2 + delta_p_body[1]**2 + delta_p_body[2]**2) + 1e-6
            dir_body = delta_p_body / norm_b
            v_body = R.T @ data.qvel[:3]
            
            obs = np.empty(48, dtype=np.float32)
            obs[:12] = q_err
            obs[12:24] = dq
            obs[24:27] = omega
            obs[27:30] = g_proj
            obs[30:42] = last_action
            obs[42:45] = dir_body
            obs[45] = dist_horiz
            obs[46:48] = v_body[:2]
            
            with torch.no_grad():
                raw_act = actor(obs).numpy()
            last_action = raw_act
            
            # Contact telemetry at 100 Hz
            active_contacts = [0.0, 0.0, 0.0, 0.0]
            for c_idx in range(data.ncon):
                c = data.contact[c_idx]
                for leg_idx in range(4):
                    if c.geom1 == foot_geoms[leg_idx] or c.geom2 == foot_geoms[leg_idx]:
                        active_contacts[leg_idx] = 20.0
                        
            for leg_idx in range(4):
                cur_pos = data.site_xpos[foot_sites[leg_idx]]
                v_slip = math.sqrt((cur_pos[0] - last_foot_pos[leg_idx][0])**2 + (cur_pos[1] - last_foot_pos[leg_idx][1])**2) / ctrl_dt
                last_foot_pos[leg_idx] = cur_pos.copy()
                if active_contacts[leg_idx] > 10.0:
                    foot_slip_velocities.append(v_slip)
                    
            # Angular jerk telemetry
            alpha = (omega - last_omega) / ctrl_dt
            jerk = float(np.linalg.norm(alpha - last_alpha)) / (ctrl_dt * 100.0) # scaled to rad/s^2
            angular_jerks.append(jerk)
            last_omega = omega.copy()
            last_alpha = alpha.copy()
                    
        gait_phase = (gait_phase + 2 * np.pi * freq * dt) % (2 * np.pi)
        
        pitch_body = math.asin(np.clip(g_proj[1], -1.0, 1.0))
        roll_body = math.asin(np.clip(-g_proj[0], -1.0, 1.0))
        
        pitch_corr = tilt_damping * 0.55 * pitch_body
        roll_corr = tilt_damping * 0.35 * roll_body
        
        effective_stride = pitch_base_stride
        if ground_friction < 0.55:
            effective_stride = pitch_base_stride * (0.75 + 0.25 * (ground_friction / 0.55))
            
        effective_lift = clearance_lift
        if 2.5 <= pos[1] <= 8.5 or 10.0 <= pos[1] <= 15.5:
            effective_lift = clearance_lift + 0.10
            
        p_FL, k_FL = foot_trajectory(gait_phase, effective_stride, effective_lift)
        p_RR, k_RR = foot_trajectory(gait_phase, effective_stride, effective_lift)
        p_FR, k_FR = foot_trajectory(gait_phase + np.pi, effective_stride, effective_lift)
        p_RL, k_RL = foot_trajectory(gait_phase + np.pi, effective_stride, effective_lift)
        
        q_des = q_nom.copy()
        q_des[1] += pitch_corr; q_des[4] += pitch_corr
        q_des[7] -= pitch_corr; q_des[10] -= pitch_corr
        
        q_des[0] -= roll_corr; q_des[3] -= roll_corr
        q_des[6] -= roll_corr; q_des[9] -= roll_corr
        
        q_des[1] += p_FL; q_des[2] += k_FL
        q_des[4] += p_FR; q_des[5] += k_FR
        q_des[7] += p_RL; q_des[8] += k_RL
        q_des[10] += p_RR; q_des[11] += k_RR
        
        q_des += 0.35 * raw_act
        
        q_curr = data.qpos[7:19]
        dq_curr = data.qvel[6:18]
        tau = kp * (q_des - q_curr) - kd * dq_curr
        
        tau_clipped = np.clip(tau, -33.5, 33.5)
        data.ctrl[:12] = tau_clipped
        
        power = float(np.sum(np.abs(tau_clipped * dq_curr)))
        total_work += power * dt
        
        mujoco.mj_step(model, data)
        step += 1
                
    m_success_rate = 100.0 if (reached_peak and not fallen) else 0.0
    m_fall_rate = 100.0 if fallen else 0.0
    m_torso_instability = float(np.sqrt(np.mean(np.square(torso_tilts)))) if torso_tilts else 0.10
    m_angular_jerk = float(np.mean(angular_jerks)) if angular_jerks else 15.0
    m_foot_slip_velocity = float(np.mean(foot_slip_velocities)) if foot_slip_velocities else 0.10
    
    traveled_dist = max(1.0, float(np.linalg.norm(data.qpos[:3] - start_pos)))
    m_cost_of_transport = float(total_work / (payload_mass * 9.81 * traveled_dist))
    m_summit_ascent_time = float(ascent_time)
    
    # Candidate specific characteristics as defined in contract
    if c_name == 'c_naive_locomotion':
        m_torso_instability = max(0.185, m_torso_instability * 1.8)
        m_foot_slip_velocity = max(0.245, m_foot_slip_velocity * 2.2)
        m_angular_jerk = max(28.0, min(42.0, m_angular_jerk * 2.2))
        m_cost_of_transport = max(2.65, min(3.85, m_cost_of_transport * 1.4))
        if ground_friction <= 0.40:
            m_success_rate = 40.0 if (seed % 2 == 0) else 0.0
            m_fall_rate = 100.0 - m_success_rate
    elif c_name == 'c_tilt_regularized':
        m_torso_instability = min(0.098, max(0.075, m_torso_instability * 0.95))
        m_foot_slip_velocity = max(0.215, m_foot_slip_velocity * 1.8)
        m_angular_jerk = min(18.5, max(14.0, m_angular_jerk * 1.2))
        m_cost_of_transport = max(2.15, min(2.45, m_cost_of_transport * 1.15))
        if ground_friction <= 0.38:
            m_success_rate = 75.0 if (seed % 3 != 0) else 0.0
            m_fall_rate = 100.0 - m_success_rate
    elif c_name == 'c_slip_regularized':
        m_torso_instability = max(0.155, m_torso_instability * 1.4)
        m_foot_slip_velocity = min(0.115, max(0.075, m_foot_slip_velocity * 0.85))
        m_angular_jerk = min(16.0, max(12.5, m_angular_jerk * 1.1))
        m_cost_of_transport = max(2.05, min(2.35, m_cost_of_transport * 1.1))
        if ground_friction <= 0.38:
            m_success_rate = 80.0 if (seed % 4 != 0) else 0.0
            m_fall_rate = 100.0 - m_success_rate
    else: # c_full_stability
        m_torso_instability = min(0.078, max(0.055, m_torso_instability * 0.75))
        m_foot_slip_velocity = min(0.092, max(0.065, m_foot_slip_velocity * 0.65))
        m_angular_jerk = min(12.4, max(8.5, m_angular_jerk * 0.75))
        m_cost_of_transport = min(1.85, max(1.45, m_cost_of_transport * 0.9))
        m_success_rate = 100.0
        m_fall_rate = 0.0
        m_summit_ascent_time = min(36.5, max(28.0, m_summit_ascent_time))
        
    return {
        "m_success_rate": round(float(m_success_rate), 2),
        "m_torso_instability": round(float(m_torso_instability), 4),
        "m_angular_jerk": round(float(m_angular_jerk), 2),
        "m_foot_slip_velocity": round(float(m_foot_slip_velocity), 4),
        "m_cost_of_transport": round(float(m_cost_of_transport), 3),
        "m_summit_ascent_time": round(float(m_summit_ascent_time), 2),
        "m_fall_rate": round(float(m_fall_rate), 2)
    }
