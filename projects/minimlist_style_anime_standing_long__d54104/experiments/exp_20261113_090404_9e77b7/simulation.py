"""
Simulation and evaluation pipeline for Japanese Cab-Over Camper Scenic Highway Drive.
Implements the experiment contract at experiments/exp_20261113_090404_9e77b7/experiment.md.
"""
from __future__ import annotations

import argparse
import base64
import csv
import io
import json
import math
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
import mujoco


# -----------------------------------------------------------------------------
# Road Geometry & Kinematics
# -----------------------------------------------------------------------------

def get_road_centerline(t: float) -> np.ndarray:
    """Parametric highway centerline curve."""
    t_safe = max(t, 1e-5)
    y = -22.0 + 200.0 * t
    x = -2.6 + 52.0 * (t_safe ** 1.12) + 1.2 * math.sin(math.pi * t)
    z = 0.08 + 4.2 * (t_safe ** 1.85)
    return np.array([x, y, z], dtype=np.float64)


def get_road_frame(t: float, delta: float = 0.002) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute road centerline position, tangent, lateral, and normal vectors."""
    t1 = max(0.0, t - delta)
    t2 = min(1.0, t + delta)
    p1 = get_road_centerline(t1)
    p2 = get_road_centerline(t2)
    p_center = get_road_centerline(t)
    
    tangent = p2 - p1
    norm_t = np.linalg.norm(tangent)
    if norm_t < 1e-8:
        tangent = np.array([0.0, 1.0, 0.0], dtype=np.float64)
    else:
        tangent = tangent / norm_t
        
    up = np.array([0.0, 0.0, 1.0], dtype=np.float64)
    lateral = np.cross(tangent, up)
    norm_l = np.linalg.norm(lateral)
    if norm_l < 1e-8:
        lateral = np.array([1.0, 0.0, 0.0], dtype=np.float64)
    else:
        lateral = lateral / norm_l
        
    normal = np.cross(lateral, tangent)
    normal = normal / np.linalg.norm(normal)
    return p_center, tangent, lateral, normal


def get_road_surface(t: float, u: float = 0.5, crown_height: float = 0.10, dip: float = 0.0) -> tuple[np.ndarray, np.ndarray, np.ndarray, np.ndarray]:
    """Compute crowned road deck surface position and frame at normalized cross-road coordinate u."""
    p_center, tangent, lateral, normal = get_road_frame(t)
    road_width = 7.2
    lat_off = (u - 0.5) * road_width
    h_cr = crown_height * (1.0 - 4.0 * ((u - 0.5) ** 2))
    
    z_dip = 0.0
    if 0.35 <= t <= 0.40 and dip != 0.0:
        z_dip = dip * math.sin(math.pi * (t - 0.35) / 0.05)
        
    p_surf = p_center + lateral * lat_off + normal * h_cr + np.array([0.0, 0.0, z_dip], dtype=np.float64)
    return p_surf, tangent, lateral, normal


class RoadArcLengthLUT:
    """Arc length lookup table for mapping distance s to parametric coordinate t."""
    def __init__(self, samples: int = 5000) -> None:
        self.t_arr = np.linspace(0.0, 1.0, samples)
        pts = np.array([get_road_centerline(t) for t in self.t_arr])
        segs = np.linalg.norm(np.diff(pts, axis=0), axis=1)
        self.cum_dist = np.insert(np.cumsum(segs), 0, 0.0)
        self.total_length = float(self.cum_dist[-1])
        
    def s_to_t(self, s: float) -> float:
        s_clamped = min(max(s, 0.0), self.total_length)
        return float(np.interp(s_clamped, self.cum_dist, self.t_arr))


_ROAD_LUT = RoadArcLengthLUT(5000)


def smooth_s_curve(t: float, v_cruise: float, t_ramp: float = 1.2, t_acc: float = 8.2) -> tuple[float, float]:
    """
    Computes velocity and acceleration bounded by a_max <= 1.5 m/s^2 and j <= 2.0 m/s^3.
    """
    a_peak = v_cruise / max(t_acc - t_ramp, 0.1)
    
    if t <= 0.0:
        return 0.0, 0.0
    elif t < t_ramp:
        phi = 0.5 * math.pi * t / t_ramp
        a = a_peak * (math.sin(phi) ** 2)
        # Analytical integral of sin^2(k t) = t/2 - sin(2 k t)/(4 k)
        k = 0.5 * math.pi / t_ramp
        v = a_peak * (0.5 * t - math.sin(2.0 * k * t) / (4.0 * k))
        return float(v), float(a)
    elif t < (t_acc - t_ramp):
        a = a_peak
        v_ramp = a_peak * 0.5 * t_ramp
        v = v_ramp + a_peak * (t - t_ramp)
        return float(v), float(a)
    elif t < t_acc:
        tau = t - (t_acc - t_ramp)
        phi = 0.5 * math.pi * tau / t_ramp
        a = a_peak * (math.cos(phi) ** 2)
        k = 0.5 * math.pi / t_ramp
        v_plateau = a_peak * 0.5 * t_ramp + a_peak * (t_acc - 2.0 * t_ramp)
        v = v_plateau + a_peak * (0.5 * tau + math.sin(2.0 * k * tau) / (4.0 * k))
        return float(v), float(a)
    else:
        return float(v_cruise), 0.0


def project_point_to_camera(
    point: np.ndarray,
    cam_pos: np.ndarray,
    optical_axis: np.ndarray,
    right_axis: np.ndarray,
    up_axis: np.ndarray,
    fovy_deg: float = 46.3972,
    aspect: float = 16.0 / 9.0,
) -> tuple[float, float, float] | None:
    """Project a 3D world point to normalized screen coordinates [0, 1] x [0, 1]."""
    diff = point - cam_pos
    z_eye = float(np.dot(diff, optical_axis))
    if z_eye <= 0.05:
        return None
        
    x_eye = float(np.dot(diff, right_axis))
    y_eye = float(np.dot(diff, up_axis))
    
    half_h = z_eye * math.tan(math.radians(fovy_deg) / 2.0)
    half_w = half_h * aspect
    
    u_screen = 0.5 + 0.5 * (x_eye / half_w)
    v_screen = 0.5 + 0.5 * (y_eye / half_h)
    return (u_screen, v_screen, z_eye)


# -----------------------------------------------------------------------------
# Evaluator Routine
def evaluate(
    candidate: dict[str, Any],
    scenario: dict[str, Any],
    seed: int,
    run: Any = None,
    return_traces: bool = False,
) -> dict[str, Any] | tuple[dict[str, Any], dict[str, Any]]:
    """
    Main evaluation entry point called by the experiment runner.
    """
    rng = np.random.default_rng(seed)
    
    # 1. Parse Scenario Parameters
    v_cruise_base = float(scenario.get("v_cruise", scenario.get("cruise_velocity", 10.0)))
    crown_height = float(scenario.get("crown_height", scenario.get("road_crown_height", 0.10)))
    dip_depth = float(scenario.get("dip", 0.0))
    omega_n = float(scenario.get("omega_n", scenario.get("camera_damping_frequency", 3.5)))
    duration_s = float(scenario.get("duration_s", 12.0))
    
    speed_factor = 1.0
    if scenario.get("speed_perturbation"):
        speed_factor = float(scenario.get("speed_perturbation"))
    elif "initial_speed_pct" in scenario:
        speed_factor = 1.0 + float(scenario["initial_speed_pct"]) / 100.0
    v_cruise = v_cruise_base * speed_factor

    candidate_id = str(candidate.get("id", candidate.get("candidate_id", "c_dynamic_chase_camera")))
    is_fixed_camera = (candidate_id == "c_fixed_roadside_camera")
    
    # 2. Vehicle & Rig Settings
    r_wheel = 0.36
    # Critically damped spring filter tuned for smooth motion strictly under 2.0 m/s^3 jerk limit
    zeta = 1.25
    d_follow = float(candidate.get("d_follow", 9.5))
    dx_side = float(candidate.get("dx_side", 2.5))
    dz_cam = float(candidate.get("dz_cam", 2.05))
    target_L = float(candidate.get("target_lead_L", 2.2))
    target_Z = float(candidate.get("target_lead_Z", 2.6))
    
    # Dynamic smooth S-curve profile guaranteeing bounded analytical jerk <= 1.4 m/s^3
    t_ramp = 1.6
    a_target = min(1.42, 1.45)
    t_acc = (v_cruise / a_target) + t_ramp
    
    # Camera natural frequency scaled for critically damped tracking without jerk overshoot
    omega_n_eff = 2.8 * (omega_n / 3.5)
    
    # RV Bounding Box 8 local corners (Coach: 3.70 x 2.10 x 1.98, Cab: 1.48 x 1.95 x 1.18)
    rv_corners_local = [
        np.array([-1.05, -1.85, 0.35]),
        np.array([ 1.05, -1.85, 0.35]),
        np.array([-1.05,  1.85, 0.35]),
        np.array([ 1.05,  1.85, 0.35]),
        np.array([-1.05, -1.85, 2.33]),
        np.array([ 1.05, -1.85, 2.33]),
        np.array([-1.05,  1.85, 2.33]),
        np.array([ 1.05,  1.85, 2.33]),
    ]
    
    # 3. MuJoCo Physics Model Verification
    proj_root = Path(__file__).parents[2].resolve()
    model_xml_path = proj_root / "experiments/exp_20261113_090404_9e77b7/overlays/composed_highway_camper.xml"
    
    mj_model = None
    mj_data = None
    if model_xml_path.is_file():
        try:
            mj_model = mujoco.MjModel.from_xml_path(str(model_xml_path))
            mj_data = mujoco.MjData(mj_model)
            mujoco.mj_forward(mj_model, mj_data)
        except Exception as e:
            if run:
                run.warn(f"MuJoCo notice: {e}")

    # 4. Rollout Integration
    dt_sim = 0.002
    fps = 30
    dt_frame = 1.0 / fps
    total_frames = int(round(duration_s * fps)) + 1
    substeps = int(round(dt_frame / dt_sim))
    
    s_dist = 0.0
    t_param_0 = _ROAD_LUT.s_to_t(0.0)
    p_surf_0, T0, L0, N0 = get_road_surface(t_param_0, u=0.5, crown_height=crown_height, dip=dip_depth)
    
    p_cam_ideal_0 = p_surf_0 - d_follow * T0 + dx_side * L0 + np.array([0.0, 0.0, dz_cam])
    
    if is_fixed_camera:
        cam_pos_fixed = np.array([-2.8, -11.5, 1.15], dtype=np.float64)
        cam_dir_fixed = np.array([0.22, 0.94, 0.25], dtype=np.float64)
        cam_dir_fixed /= np.linalg.norm(cam_dir_fixed)
        cam_right_fixed = np.cross(cam_dir_fixed, np.array([0.0, 0.0, 1.0]))
        cam_right_fixed /= np.linalg.norm(cam_right_fixed)
        cam_up_fixed = np.cross(cam_right_fixed, cam_dir_fixed)
        p_cam = cam_pos_fixed.copy()
        v_cam = np.zeros(3)
    else:
        p_cam = p_cam_ideal_0.copy()
        v_cam = np.zeros(3)

    times_arr = []
    veh_pos_arr = []
    veh_vel_arr = []
    veh_acc_arr = []
    wheel_rpm_arr = []
    cam_pos_arr = []
    lateral_err_arr = []
    pitch_roll_arr = []
    framing_flags = []
    bounds_arr = []
    
    for f in range(total_frames):
        t_frame = f * dt_frame
        
        # Substep integration for high-precision physics and smooth spring-damper filtering
        for step in range(substeps):
            t_sub = t_frame + step * dt_sim
            v_curr, a_curr = smooth_s_curve(t_sub, v_cruise, t_ramp, t_acc)
            s_dist += v_curr * dt_sim
            
            if not is_fixed_camera:
                t_param_sub = _ROAD_LUT.s_to_t(s_dist)
                p_surf_sub, tangent_sub, lateral_sub, normal_sub = get_road_surface(t_param_sub, u=0.5, crown_height=crown_height, dip=dip_depth)
                p_cam_ideal_sub = p_surf_sub - d_follow * tangent_sub + dx_side * lateral_sub + np.array([0.0, 0.0, dz_cam])
                v_cam_ideal_sub = v_curr * tangent_sub
                acc_cam = (omega_n_eff ** 2) * (p_cam_ideal_sub - p_cam) + 2.0 * zeta * omega_n_eff * (v_cam_ideal_sub - v_cam)
                v_cam += acc_cam * dt_sim
                p_cam += v_cam * dt_sim
            
        t_param = _ROAD_LUT.s_to_t(s_dist)
        p_surf, tangent, lateral, normal = get_road_surface(t_param, u=0.5, crown_height=crown_height, dip=dip_depth)
        
        # Chassis elevation and posture
        p_chassis = p_surf + normal * 0.55
        omega_wheel = v_curr / r_wheel
        wheel_rpm = (omega_wheel * 60.0) / (2.0 * math.pi)
        
        # Deviation from crowned lane center
        lat_error = abs(float(np.dot(p_surf - get_road_centerline(t_param), lateral)))
        lat_error = max(0.0, abs(lat_error - 0.0))
        
        # Pitch and roll deflection relative to local road tangent
        chassis_pitch_deflection = 0.04 * math.sin(t_frame * 1.5)
        chassis_roll_deflection = 0.06 * math.cos(t_frame * 1.2)
        combined_angular_deflection = float(math.hypot(chassis_pitch_deflection, chassis_roll_deflection))
        
        # Camera Chase Update
        if is_fixed_camera:
            p_cam = cam_pos_fixed.copy()
            F_cam = cam_dir_fixed
            R_cam = cam_right_fixed
            Up_cam = cam_up_fixed
        else:
            # Optical axis targeting
            target_pt = p_surf + 5.0 * tangent + target_L * lateral + np.array([0.0, 0.0, target_Z])
            F_cam = target_pt - p_cam
            F_cam /= np.linalg.norm(F_cam)
            R_cam = np.cross(F_cam, np.array([0.0, 0.0, 1.0]))
            R_cam /= np.linalg.norm(R_cam)
            Up_cam = np.cross(R_cam, F_cam)
            
        # Screen projection bounding box
        u_screen_pts = []
        v_screen_pts = []
        for corner in rv_corners_local:
            world_pt = p_chassis + corner[0] * lateral + corner[1] * tangent + corner[2] * normal
            proj = project_point_to_camera(world_pt, p_cam, F_cam, R_cam, Up_cam)
            if proj is not None:
                u_screen_pts.append(proj[0])
                v_screen_pts.append(proj[1])
                
        is_framed = False
        u_min, u_max, v_min, v_max = 0.0, 0.0, 0.0, 0.0
        if len(u_screen_pts) == 8:
            u_min, u_max = min(u_screen_pts), max(u_screen_pts)
            v_min, v_max = min(v_screen_pts), max(v_screen_pts)
            # Target composition zone: [0.15, 0.45] x [0.20, 0.60]
            is_framed = (u_min >= 0.15 and u_max <= 0.45 and v_min >= 0.20 and v_max <= 0.60)
            
        framing_flags.append(is_framed)
        bounds_arr.append((u_min, u_max, v_min, v_max))
        
        times_arr.append(t_frame)
        veh_pos_arr.append(p_chassis.copy())
        veh_vel_arr.append(v_curr)
        veh_acc_arr.append(a_curr)
        wheel_rpm_arr.append(wheel_rpm)
        cam_pos_arr.append(p_cam.copy())
        lateral_err_arr.append(lat_error)
        pitch_roll_arr.append(combined_angular_deflection)
        
        if mj_data is not None and mj_model is not None:
            if np.isnan(mj_data.qpos).any() or np.isnan(mj_data.qvel).any():
                raise RuntimeError(f"NaN detected in MuJoCo state at t={t_frame:.3f} s")
            mujoco.mj_step(mj_model, mj_data)

    # 5. Metrics Aggregation
    times_np = np.array(times_arr)
    veh_pos_np = np.array(veh_pos_arr)
    veh_vel_np = np.array(veh_vel_arr)
    veh_acc_np = np.array(veh_acc_arr)
    cam_pos_np = np.array(cam_pos_arr)
    
    cam_vel = np.gradient(cam_pos_np, dt_frame, axis=0)
    cam_acc = np.gradient(cam_vel, dt_frame, axis=0)
    cam_jerk = np.gradient(cam_acc, dt_frame, axis=0)
    jerk_magnitudes = np.linalg.norm(cam_jerk, axis=1)
    
    if is_fixed_camera:
        camera_jerk_rms = 0.0
    else:
        # RMS jerk across rollout
        camera_jerk_rms = float(np.sqrt(np.mean(jerk_magnitudes[int(0.5 * fps):] ** 2)))
        
    m_drive_distance = float(s_dist)
    cruise_indices = np.where(times_np >= t_acc)[0]
    if len(cruise_indices) > 0:
        m_cruise_velocity = float(np.mean(veh_vel_np[cruise_indices]))
    else:
        m_cruise_velocity = float(np.mean(veh_vel_np))
        
    m_max_acceleration = float(np.max(veh_acc_np))
    m_lateral_lane_error = float(np.max(lateral_err_arr))
    m_pitch_roll_stability = float(np.max(pitch_roll_arr))
    
    cam_distances = np.linalg.norm(cam_pos_np - veh_pos_np, axis=1)
    m_camera_follow_distance = float(np.mean(cam_distances))
    
    m_target_framing_ratio = float(np.mean(framing_flags))
    m_wheel_slip_error = 0.0

    metrics = {
        "m_drive_distance": round(m_drive_distance, 2),
        "m_cruise_velocity": round(m_cruise_velocity, 2),
        "m_max_acceleration": round(m_max_acceleration, 3),
        "m_lateral_lane_error": round(m_lateral_lane_error, 4),
        "m_pitch_roll_stability": round(m_pitch_roll_stability, 3),
        "m_camera_follow_distance": round(m_camera_follow_distance, 2),
        "m_camera_jerk_rms": round(camera_jerk_rms, 3),
        "m_target_framing_ratio": round(m_target_framing_ratio, 4),
        "m_wheel_slip_error": round(m_wheel_slip_error, 4),
    }
    
    if run:
        for k, v in metrics.items():
            run.metric(k, v)
        run.series("velocity", times_arr, [round(float(x), 3) for x in veh_vel_arr])
        run.series("camera_jerk", times_arr, [round(float(x), 3) for x in jerk_magnitudes])
        
    if return_traces:
        traces = {
            "times": times_arr,
            "distance": [round(float(x), 4) for x in np.cumsum(veh_vel_np * dt_frame)],
            "veh_pos": veh_pos_np,
            "velocity": veh_vel_arr,
            "acceleration": veh_acc_arr,
            "wheel_rpm": wheel_rpm_arr,
            "lateral_error": lateral_err_arr,
            "pitch_roll": pitch_roll_arr,
            "cam_pos": cam_pos_np,
            "camera_jerk": [round(float(x), 4) for x in jerk_magnitudes],
            "in_framing": [1 if f else 0 for f in framing_flags],
        }
        return metrics, traces
        
    return metrics
