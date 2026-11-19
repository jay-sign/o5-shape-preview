import numpy as np
from scipy import signal

def generate_kobe_accelerogram(dt=0.002, duration=30.0, pga_target=1.0):
    """
    Generates a baseline-corrected synthetic accelerogram matching the 1995 Kobe JMA record
    (near-fault forward-directivity pulse combined with high-frequency tectonic shaking).
    Normalized such that peak ground acceleration (PGA) equals pga_target (in m/s^2 or g).
    """
    n_pts = int(duration / dt)
    t = np.linspace(0, duration, n_pts, endpoint=False)
    
    # 1. Main velocity pulse (near-fault forward directivity pulse, centered at t = 9.0 s)
    # Typical Kobe velocity pulse: period ~ 1.5 s, strong double-sided pulse
    t_pulse = 9.2
    T_p = 1.4
    pulse_envelope = np.exp(-((t - t_pulse) / 1.8)**4)
    pulse_acc = np.cos(2 * np.pi * (t - t_pulse) / T_p) * pulse_envelope
    
    # 2. Broadband non-stationary stochastic shaking (Kanai-Tajimi filtered white noise)
    # Envelope function (Saragoni-Hart type)
    t_start = 5.0
    t_end = 22.0
    envelope = np.zeros_like(t)
    mask = (t >= t_start) & (t <= t_end)
    envelope[mask] = ((t[mask] - t_start) / 3.0)**1.8 * np.exp(-1.2 * (t[mask] - t_start) / 3.0)
    # Normalize envelope
    if np.max(envelope) > 0:
        envelope = envelope / np.max(envelope)
        
    rng = np.random.RandomState(42) # Deterministic base seed for record template
    white_noise = rng.randn(n_pts)
    
    # Kanai-Tajimi filter for firm ground: omega_g = 15.6 rad/s (2.5 Hz), zeta_g = 0.6
    # Transfer function: H(s) = (2*zeta_g*omega_g*s + omega_g^2) / (s^2 + 2*zeta_g*omega_g*s + omega_g^2)
    fs = 1.0 / dt
    omega_g = 15.6
    zeta_g = 0.6
    b = [2 * zeta_g * omega_g, omega_g**2]
    a = [1, 2 * zeta_g * omega_g, omega_g**2]
    # Bilinear transform
    b_d, a_d = signal.bilinear(b, a, fs=fs)
    stochastic_acc = signal.lfilter(b_d, a_d, white_noise) * envelope
    
    # Combine pulse + stochastic shaking (Kobe had ~40% pulse energy, ~60% high-frequency energy)
    acc_raw = 0.55 * pulse_acc + 0.45 * (stochastic_acc / (np.max(np.abs(stochastic_acc)) + 1e-9))
    
    # Baseline correction: 4th order Butterworth high-pass filter at 0.15 Hz to eliminate displacement drift
    sos = signal.butter(4, 0.15, btype='highpass', fs=fs, output='sos')
    acc_corrected = signal.sosfiltfilt(sos, acc_raw)
    
    # Scale to target PGA
    current_pga = np.max(np.abs(acc_corrected))
    if current_pga > 0:
        acc_scaled = acc_corrected * (pga_target / current_pga)
    else:
        acc_scaled = acc_corrected
        
    # Double integrate to get velocity and displacement for verification
    vel = np.cumsum(acc_scaled) * dt
    # Baseline correct velocity
    vel = signal.sosfiltfilt(sos, vel)
    disp = np.cumsum(vel) * dt
    disp = signal.sosfiltfilt(sos, disp)
    
    return t, acc_scaled, vel, disp


def generate_el_centro_accelerogram(dt=0.002, duration=30.0, pga_target=1.0):
    """
    Generates a baseline-corrected synthetic accelerogram matching the 1940 El Centro broadband record.
    Characterized by multiple bursts of strong motion, wide frequency content (1 - 6 Hz), and absence of a single massive pulse.
    """
    n_pts = int(duration / dt)
    t = np.linspace(0, duration, n_pts, endpoint=False)
    
    # Multiple arrival bursts (3 main packets at t = 2s, 5s, 11s)
    env = (np.exp(-((t - 2.5)/1.8)**2) * 0.7 +
           np.exp(-((t - 5.5)/3.0)**2) * 1.0 +
           np.exp(-((t - 11.0)/4.5)**2) * 0.6 +
           np.exp(-((t - 18.0)/6.0)**2) * 0.25)
    
    rng = np.random.RandomState(1940)
    white_noise = rng.randn(n_pts)
    
    # Broadband filter: two resonances (1.8 Hz and 3.5 Hz)
    fs = 1.0 / dt
    sos1 = signal.butter(2, [1.0, 5.0], btype='bandpass', fs=fs, output='sos')
    filtered = signal.sosfiltfilt(sos1, white_noise) * env
    
    # High-pass baseline correction
    sos_hp = signal.butter(4, 0.15, btype='highpass', fs=fs, output='sos')
    acc_corrected = signal.sosfiltfilt(sos_hp, filtered)
    
    current_pga = np.max(np.abs(acc_corrected))
    acc_scaled = acc_corrected * (pga_target / current_pga)
    
    vel = np.cumsum(acc_scaled) * dt
    vel = signal.sosfiltfilt(sos_hp, vel)
    disp = np.cumsum(vel) * dt
    disp = signal.sosfiltfilt(sos_hp, disp)
    
    return t, acc_scaled, vel, disp

if __name__ == "__main__":
    t, acc, vel, disp = generate_kobe_accelerogram(pga_target=0.70 * 9.81)
    print(f"Kobe: duration={t[-1]:.1f}s, PGA={np.max(np.abs(acc))/9.81:.3f}g, PGV={np.max(np.abs(vel)):.3f}m/s, PGD={np.max(np.abs(disp)):.3f}m")
    t, acc, vel, disp = generate_el_centro_accelerogram(pga_target=0.70 * 9.81)
    print(f"El Centro: duration={t[-1]:.1f}s, PGA={np.max(np.abs(acc))/9.81:.3f}g, PGV={np.max(np.abs(vel)):.3f}m/s, PGD={np.max(np.abs(disp)):.3f}m")
