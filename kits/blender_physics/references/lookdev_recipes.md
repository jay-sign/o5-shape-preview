# Blender Look-Dev, Vehicle & Enclosure Recipes

Distilled from **Camper Highway Cruise**, **Sunlit Afternoon Classroom**, and **Orbital Observation Deck**:

1. **Vehicle Highway Drive (`camper_highway` preset):**
   - Separate wheels (`Wheel_*` or wheel collections) rotate at `omega = v / R_wheel` (negative around local transverse axis when moving +X/+Y).
   - Chase camera smoothing (`sigma >= 0.2 * fps`) prevents abrupt frame-to-frame camera acceleration (`jerk RMS < 2.0 m/s^3`).
   - Keep crowned road clearance >= 4 cm beneath bumper overhang and keep foliage colliders clear of the fog lines.

2. **Interior Enclosure Physics (`classroom` preset + `golden_classroom` lighting):**
   - Separate structural perimeter (`Room_Floor`, `Room_Ceiling`, `Room_Wall_*`, `Window_Mullion_*`) as kinematic `PASSIVE` animated parents from free props (`Prop_*` as `ACTIVE` rigid bodies) so furniture tumbles cleanly inside the spinning hull.
   - Leave one window wall open or glass-transmissive to a warm low-elevation (`11 deg`) sun key so interior bounce shadows remain crisp.

3. **Orbital Corridor Specular Look-Dev (`orbital_deck` preset + `orbital` lighting):**
   - Use brushed alloy roughness (`0.22–0.34`), metallic (`0.82–0.88`), dark deep-space world sky with subtle cool Earthshine fill (`fill_energy=0.45`), and sharp sun angular diameter (`0.53 deg`).
