"""
Test calibrated elevation function
"""
import math

def get_terrain_elevation(x, y):
    if y <= 3.5:
        base_z = -0.15 - 0.05 * max(0.0, y)
        sastrugi = 0.03 * math.sin(x * 1.5 + y * 1.0)
        drift = 0.08 * math.exp(-((x - (-3.8))**2 + y**2) / 4.0) + 0.06 * math.exp(-((x - 3.0)**2 + y**2) / 4.0)
        return base_z + sastrugi + drift
    
    t_edge = min(1.0, (y - 3.5) / 6.0)
    val_u = (x / 20.0)**2
    valley_base = -10.0 * (1.0 / (1.0 + math.exp(-(y - 8.0) / 4.0))) * math.exp(-val_u)
    
    dist_left = math.sqrt((x - (-35.0))**2 + (y - 55.0)**2)
    left_peak = 18.0 * math.exp(-(dist_left / 22.0)**1.5)
    d_ridge_l = abs((x - (-8.0)) + 0.6 * (y - 25.0)) / math.sqrt(1 + 0.6**2)
    left_ridge = 9.0 * math.exp(-(d_ridge_l / 8.0)**2) * (1.0 / (1.0 + math.exp(-(y - 12.0) / 6.0))) * (1.0 / (1.0 + math.exp((x - 2.0) / 4.0)))
    
    dist_right = math.sqrt((x - 32.0)**2 + (y - 48.0)**2)
    right_horn = 22.0 * math.exp(-(dist_right / 20.0)**1.5)
    right_cliff = 11.0 * (1.0 / (1.0 + math.exp(-(x - 14.0) / 3.0))) * (1.0 / (1.0 + math.exp(-(y - 16.0) / 8.0)))
    
    dist_bg1 = math.sqrt((x - (-10.0))**2 + (y - 90.0)**2)
    dist_bg2 = math.sqrt((x - 8.0)**2 + (y - 100.0)**2)
    dist_bg3 = math.sqrt((x - 24.0)**2 + (y - 110.0)**2)
    bg_peaks = (
        16.0 * math.exp(-(dist_bg1 / 24.0)**1.6) +
        19.0 * math.exp(-(dist_bg2 / 26.0)**1.6) +
        21.0 * math.exp(-(dist_bg3 / 28.0)**1.6)
    )
    
    crags = 0.0
    for freq, amp in [(0.12, 2.2), (0.28, 1.1), (0.65, 0.5)]:
        crags += amp * (1.0 - abs(math.sin(x * freq + y * freq * 0.5))) * (1.0 / (1.0 + math.exp(-(y - 12.0) / 6.0)))
        
    mountain_z = valley_base + left_peak + left_ridge + right_horn + right_cliff + bg_peaks + crags
    terrace_z = -0.15 - 0.05 * 3.5
    return (1.0 - t_edge) * terrace_z + t_edge * mountain_z

print("Calibrated elevation test:")
for test_y in [2.0, 5.0, 15.0, 30.0, 50.0, 80.0, 100.0]:
    print(f"y={test_y}: z(0)={get_terrain_elevation(0, test_y):.1f}, z(-35)={get_terrain_elevation(-35, test_y):.1f}, z(32)={get_terrain_elevation(32, test_y):.1f}")
