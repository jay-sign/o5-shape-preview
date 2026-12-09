"""cityflow: interactive urban traffic simulation on free OpenStreetMap data.

    import cityflow as us
    city = us.City.load("Savona, Italy", radius=1500)      # or us.City.synthetic() offline
    base = city.fork("baseline");  base.assign()
    alt = city.fork("no-bridge");  alt.remove_road(alt.nearest_edge(0, 0)[0]);  alt.assign()
    us.compare(base, alt).save_report("report.html")
"""
from .artifacts import Workspace
from .assignment import AssignmentResult, assign
from .compare import Comparison, compare
from .event import PLANS, EventStudy, Stadium, make_stadium_district, run_event, run_stress, set_stadium, stadium_of
from .micro import MicroResult, simulate
from .model import Building, City, Edge, Node, UrbanSimError
from .osm import diagnose, search_places
from .stadium_page import build_stadium_page
from .templates import KINDS as TEMPLATES
from .video import render_comparison_video, render_video
from .render import CityRenderer, animate, render_png

__all__ = ["City", "Workspace", "compare", "Comparison", "assign", "AssignmentResult", "simulate", "MicroResult",
           "render_png", "animate", "CityRenderer", "UrbanSimError", "Edge", "Node", "Building",
           "launch", "diagnose", "search_places", "TEMPLATES", "render_video", "render_comparison_video",
           "PLANS", "EventStudy", "Stadium", "make_stadium_district", "run_event", "run_stress",
           "set_stadium", "stadium_of", "build_stadium_page"]
__version__ = "0.1.0"


def launch(city=None, workspace="cityflow_workspace"):
    """Open the graphical interface (Tkinter, included with Python)."""
    from .gui import launch as _launch
    return _launch(city, workspace)
