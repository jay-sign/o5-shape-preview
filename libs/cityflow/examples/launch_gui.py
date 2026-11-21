import pathlib, sys
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))  # run without installing
import cityflow as us
us.launch()          # search a place, or press "Demo city"
