# Robot course kit

1. **Pick the course.** `straight` (a lap), `turns` (S-bend), `slalom` (weave between gates). Add an arena by extending `build_course`.
2. **Pick the body.** The bundled humanoid (`humanoid.py`, 21 joints). A user's own robot in the project's `references/` folder is used through the same controller when its joints match; otherwise adapt `humanoid_xml`.
3. **Pick the skill.** `skills/walk.json` holds the CMA-ES trained walk (balance feedback, steering through `target_heading`). Retrain with `python -m kits.robot.train_walk <minutes>` after changing the body or courses.
4. **Draft.** `run_course` simulates in about a second. `check_course` says whether the robot finished.
5. **Look.** Render with `quality='fast'`, open a still, adjust speed or course, render once more.
6. **Final.** `quality='cinematic'` for the finished film.
