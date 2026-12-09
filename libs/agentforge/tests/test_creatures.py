import subprocess
import numpy as np

from agentforge.evolve.creatures import evolve_creatures, make_course
from agentforge.evolve.creature_page import build_creature_page


def test_evolution_page(tmp_path):
    c = make_course(3, 0.3)
    s = evolve_creatures(generations=3, population=10, seed=1, duration=4.0, course=c, top_k=3, workers=1)
    assert len(s.generations) == 3 and s.replays
    out = build_creature_page(s, tmp_path / "e.html")
    html = out.read_text()
    assert "/*APP*/" not in html and "THREE" in html
    js = tmp_path / "a.js"
    js.write_text(html.split('<script>')[-1].split('</script>')[0])
