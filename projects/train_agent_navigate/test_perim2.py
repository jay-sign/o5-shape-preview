gx_steps = [x for x in range(-110, 115, 15)]
gy_steps = [y for y in range(-80, 140, 15)]
perim = []
for x in gx_steps:
    perim.append((x, gy_steps[0]))
for y in gy_steps[1:]:
    perim.append((gx_steps[-1], y))
for x in reversed(gx_steps[:-1]):
    perim.append((x, gy_steps[-1]))
for y in reversed(gy_steps[1:-1]):
    perim.append((gx_steps[0], y))
print("Perimeter vertices count:", len(perim))
print("Are all unique?", len(perim) == len(set(perim)))
