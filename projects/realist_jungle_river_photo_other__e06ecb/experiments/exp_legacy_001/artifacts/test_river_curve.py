import math

def river_cx(y):
    # Smooth S-curve: at y=+50: cx=32, at y=+20: cx=16, at y=0: cx=5, at y=-20: cx=-4, at y=-50: cx=-10
    # A smooth cubic polynomial:
    # cx(0) = 5.0
    # cx(50) = 32.0 -> 5 + 50*a + 2500*b + 125000*c = 32
    # cx(-50) = -10.0 -> 5 - 50*a + 2500*b - 125000*c = -10
    # Subtracting: 100*a + 250000*c = 42 -> a + 2500*c = 0.42
    # Adding: 10 + 5000*b = 22 -> 5000*b = 12 -> b = 0.0024
    # With c = -0.00002 -> a = 0.42 + 0.05 = 0.47
    return 5.0 + 0.47 * y + 0.0024 * (y**2) - 0.00002 * (y**3)

def river_w(y):
    # Channel width varies between 20m and 28m
    return 22.0 + 3.5 * math.sin(y * 0.07 + 0.5)

def get_banks(y):
    cx = river_cx(y)
    w = river_w(y)
    return cx - w * 0.5, cx + w * 0.5

print("River Geometry Check:")
for y in [-50, -30, -11.5, 0, 20, 50]:
    xl, xr = get_banks(y)
    cx = river_cx(y)
    w = river_w(y)
    print(f"y={y:5.1f}: cx={cx:6.2f}, left_bank={xl:6.2f}, right_bank={xr:6.2f}, width={w:5.2f}")
