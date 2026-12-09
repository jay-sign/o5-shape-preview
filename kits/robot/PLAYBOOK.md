# Robot course kit

1. **Pick the course.** `straight` (a lap), `turns` (S-bend), `slalom` (weave between gates), `ruins` (broken walls, rocks, steps), `debris` (things fall near the path). The user's own arena goes in the project's `references/arena_<name>.json` and is run as `course="<name>"`:
   `{"waypoints": [[x, y], ...], "tolerance": 1.2, "blocks": [{"pos": [x, y], "size": [hx, hy, hz], "yaw": 0.3}], "rocks": [{"pos": [x, y], "size": [rx, ry, rz]}]}` in metres, start at the origin facing +x. A wrong entry is refused with the entry named.
2. **Pick the body.** The bundled humanoid (`humanoid.py`, 21 joints) is built for you; the user does not have to supply one. A user's own robot goes in `references/humanoid_body.xml`: one `<body name="pelvis">` with a `<freejoint>`, a `<site name="head_cam">` and every joint named as in `JOINTS` (`abdomen_y`, `right_hip_y`, `left_knee`, ...). It replaces the bundled body, the actuators stay ours, and a file that does not fit is refused with the missing parts named (the bundled body is used). The trained walk skill was fitted to the bundled body, so a very different body may fall; say so.
3. **Pick the skill.** `skills/walk.json` holds the CMA-ES trained walk (balance feedback, steering through `target_heading`). Retrain with `python -m kits.robot.train_walk <minutes>` after changing the body or courses.
4. **Draft.** `run_course` simulates in about a second. `check_course` says whether the robot finished.
5. **Look.** Render with `quality='fast'`, open a still, adjust speed or course, render once more.
6. **Final.** `quality='cinematic'` for the finished film.

**Camera and length.** Read `film` and `ruins_parkour` via `read_reference`. A `film.json` copy in the project's `references/` overrides the bundled one.

**Open reference entrypoints (`run_script` / `run_experiment`):** `kits.robot.course` (`load_skill`, `build_arena`, `custom_arena`), `kits.robot.humanoid` (`humanoid_xml`, `custom_body`), `kits.robot.controller` (`Walker`), `kits.robot.check` (`check_course`), `kits.robot.story` (`make_checkpoints`, `load_checkpoints`), `kits.robot.parkour` (`Track`, `Rig`, `solve_parkour`, `make_parkour_animation`, `check_pose_qa`), `kits.robot.parkour_scene` (`build_ruins_parkour_scene`), and `kits.robot.mjx_parkour` (`OBS_SIZE`, `build_plant_xml`). Inspect with `inspect_api("kits.robot.course")`.
