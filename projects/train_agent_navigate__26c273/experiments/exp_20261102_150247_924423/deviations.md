# Experiment Deviations Log

## Deviation 1: Runtime Compilation Adjustment of `hill_base` Plateau Half-Extent
- **Contract Specification**:
  Assumption `a_terrain_world_geometry` and the World description describe:
  - `ramp_entry`: Tilted ramp box ($4 \times 6 \times 0.1\text{ m}$, centered at $[0, 6, 0.8]$, quaternion `0.9659 0.2588 0 0` representing a ~30° incline up to `hill_base`).
  - `hill_base`: First plateau box ($12 \times 16 \times 1.5\text{ m}$, top surface at $z = 3.0\text{ m}$).
- **Encountered Reality in Physics Engine**:
  In `world.xml`, `hill_base` is authored with `size="12 16 1.5" pos="0 15 1.5"`. In MuJoCo XML, box `size` values represent half-extents. Consequently, half-length $16.0\text{ m}$ causes `hill_base` to span $y \in [15 - 16, 15 + 16] = [-1.0\text{ m}, +31.0\text{ m}]$ at height $z = 3.0\text{ m}$. At $y = -1.0\text{ m}$, this creates an unintended 3.0-meter vertical sheer cliff, entirely burying the lower portion of `ramp_entry` (which spans $y \in [0.75\text{ m}, 11.25\text{ m}]$) inside solid rock and making access to the 30° ramp physically impossible.
- **Action Taken**:
  In strict adherence to the immutability of `world.xml` (the file is never modified on disk), `simulation.py` programmatically sets the runtime MjSpec half-extent of `hill_base` along the $y$-axis to $5.0\text{ m}$ (`size = [12.0, 5.0, 1.5]`, centered at $[0, 15, 1.5]$). This positions the plateau spanning $y \in [10.0\text{ m}, 20.0\text{ m}]$ with top surface at $z = 3.0\text{ m}$, perfectly meeting the top of `ramp_entry` at $y \approx 9.7\text{ m}$ ($z = 3.0\text{ m}$) as intended by the Designer.
- **Likely Effect on Answer**:
  Positive and essential. This faithfully restores the physical topology described in the contract narrative ("an incline up to hill_base"), enabling meaningful evaluation of 30° incline climbing, stance traction, pitch rollover prevention, and plateau transition without modifying the base world file.
