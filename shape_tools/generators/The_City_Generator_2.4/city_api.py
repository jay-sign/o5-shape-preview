"""
city_api.py — a plain-Python API for The City Generator 2.4.

The add-on ships a geometry-nodes group whose 150-odd inputs are addressed as
``modifier["Socket_137"]``, and whose per-block controls are only reachable by
selecting faces in Edit Mode and clicking operator buttons.  This module wraps
all of that in named parameters and index-based selections.

Instead of this::

    mod = obj.modifiers["City_Generator_2.0"]
    mod["Socket_9"] = 18.0
    mod["Socket_12"] = 3
    mod["Socket_112"] = 4
    mod["Socket_113"] = 30

you write::

    from city_api import City

    city = City.grid(blocks=(5, 5), block_size=70)
    city.streets(width=18, lanes=3)
    city.buildings(floors=(4, 30))
    city.reseed(7)
    print(city.stats())

Quickstart
----------
::

    from city_api import City

    city = City()                                   # 3x3 blocks, assets loaded
    city.streets(width=20, lanes=3, parking_lane_chance=0.8)
    city.buildings(floors=(6, 40), seed=12)
    city.trees(spacing=8, scale=(0.7, 1.4))
    city.traffic(cars=200, speed=(0.3, 0.8), headlights=True)

    # per-block control, by index or predicate -- no Edit Mode needed
    city.set_floors(lambda i, c: c.length < 90, floors=45)   # towers in the middle
    city.make_park(faces=[0, 4])
    city.delete_buildings(faces=[7])

    city.night(street_lights=True, emission=3.0)
    city.windows(light_chance=0.8, curtains=0.4)

    print(city.stats())
    city.save("my_city.blend")

Discovery
---------
Every underlying socket is reachable by name; nothing is hidden::

    City.params(group="roofs")          # list a group's parameters
    City.params(search="seed")          # find parameters
    city.describe()                     # current values
    city.set(roof_asset_density=0.4)    # any parameter, by name
    city.get("street_width")

Notes
-----
* ``load_assets()`` appends the node group from the add-on's 565 MB .blend the
  first time it is needed.  Expect ~20 s and a large memory footprint; it is
  cached for the rest of the session.
* Geometry-nodes modifier inputs are strictly typed.  Passing ``lanes=3.0`` to
  raw Blender raises ``TypeError``; here values are coerced and range-clamped,
  and collections/materials/objects may be given by name or as datablocks.
* This module only needs ``bpy``.  It works inside Blender and equally well in
  a standalone ``pip install bpy`` script; the add-on does not need to be
  registered.
"""

from __future__ import annotations

import difflib
import os
import random
import warnings
from dataclasses import dataclass
from typing import Any, Callable, Iterable, Sequence

import bpy

__all__ = [
    "City",
    "load_assets",
    "grid_layout",
    "outline_layout",
    "windows",
    "emission_strength",
    "car_colors",
    "street_light_colors",
    "available_collections",
    "available_materials",
    "PARAMS",
    "MARKS",
    "KEEP",
]


# --------------------------------------------------------------------------- #
# Add-on data
# --------------------------------------------------------------------------- #

ADDON_DIR = os.path.dirname(os.path.abspath(__file__))
BLEND_FILE = os.path.join(ADDON_DIR, "City_Generator2.0.blend")
NODE_GROUP = "City_Generator_2.0"
ASSET_COLLECTION = "City_Gen_2.0_Assets"
DEMO_OBJECT = "City_Generator_2.0_Object"


class _Keep:
    """Sentinel: 'leave this parameter alone'.

    Distinct from ``None``, which explicitly clears a collection/material/object
    socket.
    """

    __slots__ = ()

    def __repr__(self) -> str:  # pragma: no cover - cosmetic
        return "KEEP"


KEEP = _Keep()


# --------------------------------------------------------------------------- #
# Parameter table
#
# Generated from the node group's own interface, so socket ids, kinds, defaults
# and ranges match the .blend exactly.  ``label`` is the name Blender shows.
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Param:
    """One geometry-nodes input, addressable by a readable name."""

    socket: str
    kind: str  # BOOL | INT | FLOAT | COLLECTION | MATERIAL | OBJECT
    default: Any
    min: float | None
    max: float | None
    group: str
    label: str


P = Param

PARAMS: dict[str, Param] = {
    "layout_edit":                    P('Socket_8',   'BOOL',      False,                                            None,    None, 'output',         'layout edit mode'),
    "buildings_enabled":              P('Socket_142', 'BOOL',      True,                                             None,    None, 'toggles',        'Buildings'),
    "streets_enabled":                P('Socket_143', 'BOOL',      True,                                             None,    None, 'toggles',        'Streets'),
    "traffic_enabled":                P('Socket_144', 'BOOL',      True,                                             None,    None, 'toggles',        'Traffic '),
    "buildings_only_mode":            P('Socket_145', 'BOOL',      False,                                            None,    None, 'output',         'Buildings Generation Mode'),
    "street_material":                P('Socket_57',  'MATERIAL',  'CityGen_Streets',                                None,    None, 'streets',        'Street Material'),
    "street_uv_scale":                P('Socket_58',  'FLOAT',     25.0,                                          -10000.0, 10000.0, 'streets',        'UV Scale'),
    "street_width":                   P('Socket_9',   'FLOAT',     15.0,                                             None,    None, 'streets',        'Street Width'),
    "lanes":                          P('Socket_12',  'INT',       2,                                                   1,    None, 'streets',        'Lane Amount'),
    "sidewalk_width":                 P('Socket_16',  'FLOAT',     8.0,                                           -10000.0, 10000.0, 'streets',        'Side Walk Scale'),
    "parking_lane_chance":            P('Socket_20',  'FLOAT',     0.5,                                               0.0,     1.0, 'streets',        'Parking Lanes Probability'),
    "street_seed":                    P('Socket_21',  'INT',       1,                                              -10000,   10000, 'streets',        'Seed'),
    "corner_radius":                  P('Socket_22',  'FLOAT',     3.0,                                               0.0,    None, 'streets',        'Corner Radius'),
    "sidewalk_height":                P('Socket_23',  'FLOAT',     0.05,                                             None,    None, 'sidewalks',      'Side walk Height'),
    "curb_width":                     P('Socket_24',  'FLOAT',     0.1,                                               0.0,    None, 'sidewalks',      'Curb Width'),
    "curb_height":                    P('Socket_25',  'FLOAT',     0.1,                                           -10000.0, 10000.0, 'sidewalks',      'Curb Height'),
    "decal_collection":               P('Socket_26',  'COLLECTION', 'decals',                                         None,    None, 'streets',        'Decal Collection'),
    "decal_spacing":                  P('Socket_27',  'FLOAT',     3.29,                                              0.0,    None, 'streets',        'Decal Distance Min'),
    "crosswalk_material":             P('Socket_29',  'MATERIAL',  'CityGen_lanes_secondary_color',                  None,    None, 'crosswalks',     'Crosswalk Material'),
    "crosswalk_length":               P('Socket_30',  'FLOAT',     4.0,                                               0.0,    None, 'crosswalks',     'Crosswalk Length'),
    "crosswalk_stripe_width":         P('Socket_31',  'FLOAT',     0.7,                                              0.01,    None, 'crosswalks',     'Crosswalk Width'),
    "crosswalk_stripe_gap":           P('Socket_32',  'FLOAT',     0.4,                                               0.0,    None, 'crosswalks',     'Crosswalk Width Scale'),
    "lane_marking_distance":          P('Socket_35',  'FLOAT',     1.5,                                           -10000.0, 10000.0, 'markings',       'Lane Distance'),
    "lane_marking_width":             P('Socket_36',  'FLOAT',     0.1,                                               0.0,    None, 'markings',       'Marking Radius'),
    "dashed_line_chance":             P('Socket_37',  'FLOAT',     0.5,                                               0.0,     1.0, 'markings',       'Dashed Lines Probability'),
    "dashed_line_seed":               P('Socket_38',  'INT',       1,                                              -10000,   10000, 'markings',       'Dashed Lines Seed'),
    "dashed_line_length":             P('Socket_39',  'FLOAT',     1.5,                                              0.01,    None, 'markings',       'Dashed Lines Length'),
    "stop_line_width":                P('Socket_40',  'FLOAT',     0.3,                                           -10000.0, 10000.0, 'markings',       'Stop Line Width'),
    "direction_sign_collection":      P('Socket_41',  'COLLECTION', 'traffic signs',                                  None,    None, 'markings',       'Direction Signs Collection'),
    "direction_sign_material":        P('Socket_42',  'MATERIAL',  'CityGen_lanes_white',                            None,    None, 'markings',       'Direction Signs Material'),
    "side_lane_min":                  P('Socket_44',  'FLOAT',     0.2,                                              None,    None, 'markings',       'Side Lanes Min'),
    "side_lane_max":                  P('Socket_45',  'FLOAT',     0.3,                                              None,    None, 'markings',       'Side Lanes Max'),
    "side_lane_seed":                 P('Socket_46',  'INT',       1,                                              -10000,   10000, 'markings',       'Seed'),
    "diagonal_line_spacing":          P('Socket_47',  'FLOAT',     4.0,                                           -10000.0, 10000.0, 'markings',       'Diagonal Lines Distance'),
    "bike_lane_chance":               P('Socket_48',  'FLOAT',     0.5,                                               0.0,     1.0, 'markings',       'Bike Lane Probability'),
    "bike_lane_seed":                 P('Socket_49',  'INT',       1,                                              -10000,   10000, 'markings',       'Bike Lane Seed'),
    "bike_lane_material":             P('Socket_50',  'MATERIAL',  'CityGenbasic dark green',                        None,    None, 'markings',       'Bike Lane Material'),
    "parked_car_spacing":             P('Socket_51',  'FLOAT',     6.0,                                              0.01,    None, 'parking',        'Parking Cars Distance'),
    "parked_car_delete_chance":       P('Socket_52',  'FLOAT',     0.1,                                               0.0,     1.0, 'parking',        'Delete Cars Probability'),
    "parked_car_delete_seed":         P('Socket_53',  'INT',       1,                                              -10000,   10000, 'parking',        'Delete Cars Seed'),
    "intersection_grid_material":     P('Socket_54',  'MATERIAL',  'CityGen_lanes_secondary_color',                  None,    None, 'intersections',  'Intersection Grid Material'),
    "intersection_grid_radius":       P('Socket_55',  'FLOAT',     0.05,                                          -10000.0, 10000.0, 'intersections',  'Intersection Grid Additional Radius'),
    "intersection_grid_subdiv":       P('Socket_56',  'INT',       2,                                                   0,       6, 'intersections',  'Intersection Grid SubDiv Level'),
    "sidewalk_material":              P('Socket_59',  'MATERIAL',  'CityGenside walks',                              None,    None, 'sidewalks',      'Side Walk Material'),
    "sidewalk_uv_scale":              P('Socket_60',  'FLOAT',     5.0,                                           -10000.0, 10000.0, 'sidewalks',      'UV Scale'),
    "street_light_collection":        P('Socket_62',  'COLLECTION', 'Street Lights',                                  None,    None, 'street_lights',  'Street Light Collection'),
    "street_light_spot":              P('Socket_63',  'OBJECT',    'Street Lamp Spot Light',                         None,    None, 'street_lights',  'Spot Light'),
    "street_lights":                  P('Socket_64',  'BOOL',      False,                                            None,    None, 'street_lights',  'Street Lights'),
    "street_lights_optimised":        P('Socket_65',  'BOOL',      False,                                            None,    None, 'street_lights',  'Optimised Street Lighting'),
    "street_light_corner_distance":   P('Socket_66',  'FLOAT',     8.0,                                           -10000.0, 10000.0, 'street_lights',  'Street Lights Corner Distance'),
    "street_light_spacing":           P('Socket_67',  'FLOAT',     10.0,                                            0.001,    None, 'street_lights',  'Street Lights Distance'),
    "street_light_placement":         P('Socket_68',  'FLOAT',     -1.0,                                          -10000.0, 10000.0, 'street_lights',  'Street Lights Placement'),
    "sidewalk_asset_collection":      P('Socket_69',  'COLLECTION', 'Universal side walk assets ',                    None,    None, 'sidewalks',      'Side Walk Collection'),
    "sidewalk_asset_collection_alt":  P('Socket_70',  'COLLECTION', 'Asian side walk assets ',                        None,    None, 'sidewalks',      'Secondary Side Walk Collection'),
    "use_alt_sidewalk_assets":        P('Socket_71',  'BOOL',      False,                                            None,    None, 'sidewalks',      'Use Secondary Assets'),
    "alt_sidewalk_asset_chance":      P('Socket_72',  'FLOAT',     0.5,                                               0.0,     1.0, 'sidewalks',      'Probability'),
    "sidewalk_asset_spacing":         P('Socket_73',  'FLOAT',     6.0,                                           -10000.0, 10000.0, 'sidewalks',      'Asset Distance'),
    "sidewalk_asset_edge_selection":  P('Socket_74',  'FLOAT',     1.0,                                               0.0,     1.0, 'sidewalks',      'Edge selection'),
    "railing_collection":             P('Socket_75',  'COLLECTION', 'railings',                                       None,    None, 'railings',       'Railings'),
    "railing_corner_distance":        P('Socket_76',  'FLOAT',     5.0,                                               0.0,    None, 'railings',       'Corner Distance'),
    "railing_length":                 P('Socket_77',  'FLOAT',     1.5,                                             0.001,    None, 'railings',       'Length'),
    "railing_edge_selection":         P('Socket_78',  'FLOAT',     0.5,                                               0.0,     1.0, 'railings',       'Edge Selection'),
    "railing_seed":                   P('Socket_79',  'INT',       1,                                              -10000,   10000, 'railings',       'Seed'),
    "railing_delete_chance":          P('Socket_80',  'FLOAT',     0.05,                                              0.0,     1.0, 'railings',       'Delete Elements'),
    "railing_delete_seed":            P('Socket_81',  'INT',       1,                                              -10000,   10000, 'railings',       'Seed'),
    "traffic_light_collection":       P('Socket_82',  'COLLECTION', 'traffic lights',                                 None,    None, 'traffic_lights', 'Traffic Light Collection'),
    "traffic_light_chance":           P('Socket_83',  'FLOAT',     0.5,                                               0.0,     1.0, 'traffic_lights', 'Instance Probability'),
    "traffic_light_seed":             P('Socket_84',  'INT',       1,                                              -10000,   10000, 'traffic_lights', 'Seed'),
    "traffic_light_corner_placement": P('Socket_85',  'FLOAT',     3.0,                                           -10000.0, 10000.0, 'traffic_lights', 'Corner Placement'),
    "tree_collection":                P('Socket_166', 'COLLECTION', 'trees',                                          None,    None, 'street_trees',   'Tree Collection'),
    "tree_corner_distance":           P('Socket_169', 'FLOAT',     6.0,                                              None,    None, 'street_trees',   'Tree Corner Distance'),
    "tree_position":                  P('Socket_170', 'FLOAT',     3.0,                                           -10000.0, 10000.0, 'street_trees',   'Tree Position'),
    "tree_face_chance":               P('Socket_185', 'FLOAT',     0.5,                                               0.0,     1.0, 'street_trees',   'Tree Random Face Probability'),
    "tree_face_seed":                 P('Socket_186', 'INT',       0,                                              -10000,   10000, 'street_trees',   'Seed'),
    "tree_edge_chance":               P('Socket_167', 'FLOAT',     0.5,                                               0.0,     1.0, 'street_trees',   'Tree Random Edge Probability'),
    "tree_edge_seed":                 P('Socket_168', 'INT',       1,                                              -10000,   10000, 'street_trees',   'Seed'),
    "tree_spacing":                   P('Socket_171', 'FLOAT',     7.0,                                             0.001,    None, 'street_trees',   'Tree Distance'),
    "tree_density":                   P('Socket_172', 'FLOAT',     1.0,                                               0.0,     1.0, 'street_trees',   'Tree Density Factor'),
    "tree_density_seed":              P('Socket_173', 'INT',       1,                                              -10000,   10000, 'street_trees',   'Seed'),
    "tree_scale_min":                 P('Socket_182', 'FLOAT',     0.6,                                              None,    None, 'street_trees',   'Tree Min Scale'),
    "tree_scale_max":                 P('Socket_183', 'FLOAT',     1.0,                                              None,    None, 'street_trees',   'Tree Max Scale'),
    "tree_scale_seed":                P('Socket_184', 'INT',       1,                                                None,    None, 'street_trees',   'Seed'),
    "show_traffic_paths":             P('Socket_89',  'BOOL',      True,                                             None,    None, 'traffic',        'Show Paths'),
    "traffic_path_count":             P('Socket_90',  'INT',       50,                                               None,    None, 'traffic',        'Path Amount'),
    "traffic_path_seed":              P('Socket_91',  'INT',       1,                                                   0,    None, 'traffic',        'Seed'),
    "car_spacing":                    P('Socket_94',  'FLOAT',     4.0,                                               0.0,    None, 'traffic',        'Car Distance Min'),
    "car_intersection_distance":      P('Socket_95',  'FLOAT',     15.0,                                          -10000.0, 10000.0, 'traffic',        'Intersection Distance'),
    "car_delete_chance":              P('Socket_96',  'FLOAT',     0.2,                                               0.0,     1.0, 'traffic',        'Delete Cars Probability'),
    "car_speed_min":                  P('Socket_98',  'FLOAT',     0.4,                                              None,    None, 'traffic',        'Min Speed'),
    "car_speed_max":                  P('Socket_99',  'FLOAT',     0.6,                                              None,    None, 'traffic',        'Max Speed'),
    "car_speed_seed":                 P('Socket_100', 'INT',       1,                                              -10000,   10000, 'traffic',        'Seed'),
    "car_headlights":                 P('Socket_101', 'BOOL',      False,                                            None,    None, 'traffic',        'car headlights'),
    "car_collection":                 P('Socket_102', 'COLLECTION', 'car model',                                      None,    None, 'traffic',        'car model'),
    "car_front_wheel_collection":     P('Socket_103', 'COLLECTION', 'front wheels',                                   None,    None, 'traffic',        'front wheels'),
    "car_back_wheel_collection":      P('Socket_104', 'COLLECTION', 'back wheels',                                    None,    None, 'traffic',        'back wheels'),
    "car_light_collection":           P('Socket_105', 'COLLECTION', 'car light',                                      None,    None, 'traffic',        'car lights'),
    "low_poly_car":                   P('Socket_110', 'OBJECT',    'Low poly car ',                                  None,    None, 'traffic',        'Low Poly Car'),
    "car_instance_seed":              P('Socket_106', 'INT',       1,                                              -10000,   10000, 'traffic',        'Instance Seed'),
    "car_scale_min":                  P('Socket_107', 'FLOAT',     0.9,                                              None,    None, 'traffic',        'Min scale'),
    "car_scale_max":                  P('Socket_108', 'FLOAT',     1.0,                                              None,    None, 'traffic',        'Max scale'),
    "car_scale_seed":                 P('Socket_109', 'INT',       1,                                              -10000,   10000, 'traffic',        'Scale Seed'),
    "floors_min":                     P('Socket_112', 'INT',       5,                                             -100000,  100000, 'buildings',      'Building Height Min'),
    "floors_max":                     P('Socket_113', 'INT',       25,                                            -100000,  100000, 'buildings',      'Building Height Max'),
    "floors_seed":                    P('Socket_114', 'INT',       1,                                              -10000,   10000, 'buildings',      'Seed'),
    "building_asset_seed":            P('Socket_115', 'INT',       1,                                              -10000,   10000, 'buildings',      'Asset Seed'),
    "facade_layer_seed":              P('Socket_116', 'INT',       1,                                              -10000,   10000, 'facades',        'Asset Layer Seed'),
    "facade_order":                   P('Socket_117', 'FLOAT',     0.5,                                               0.0,     1.0, 'facades',        'Horizontal | Vertical Order'),
    "facade_order_seed":              P('Socket_118', 'INT',       1,                                              -10000,   10000, 'facades',        'Seed'),
    "mask_top_bottom_floors":         P('Socket_119', 'INT',       1,                                                None,    None, 'facades',        'Mask Top Bottom Flores'),
    "alt_building_style":             P('Socket_120', 'BOOL',      False,                                            None,    None, 'buildings',      'Switch Asset Type'),
    "randomise_floor_plan":           P('Socket_122', 'BOOL',      False,                                            None,    None, 'floor_plan',     'Randomise Shape'),
    "floor_plan_chance":              P('Socket_123', 'FLOAT',     0.5,                                               0.0,     1.0, 'floor_plan',     'Probability'),
    "floor_plan_seed":                P('Socket_124', 'INT',       1,                                              -10000,   10000, 'floor_plan',     'Seed'),
    "floor_plan_subdiv":              P('Socket_125', 'INT',       1,                                                   0,       6, 'floor_plan',     'SubDiv Level'),
    "floor_plan_offset":              P('Socket_126', 'FLOAT',     2.0,                                              None,    None, 'floor_plan',     'Offset Scale'),
    "fire_escape_collection":         P('Socket_128', 'COLLECTION', '07_Fire Escapes',                                None,    None, 'building_extras', 'Fire Escapes Collection'),
    "fire_escape_chance":             P('Socket_129', 'FLOAT',     0.5,                                               0.0,     1.0, 'building_extras', 'Probability'),
    "fire_escape_seed":               P('Socket_130', 'INT',       1,                                              -10000,   10000, 'building_extras', 'Seed'),
    "flag_sign_collection":           P('Socket_131', 'COLLECTION', '05 Asian Flag Signs',                            None,    None, 'building_extras', 'Asian Flag Signs'),
    "flag_sign_chance":               P('Socket_132', 'FLOAT',     0.5,                                               0.0,     1.0, 'building_extras', 'Probability'),
    "flag_sign_seed":                 P('Socket_133', 'INT',       1,                                              -10000,   10000, 'building_extras', 'Seed'),
    "flag_sign_floor_max":            P('Socket_134', 'INT',       3,                                             -100000,  100000, 'building_extras', 'Floor Max'),
    "flag_sign_floor_seed":           P('Socket_135', 'INT',       1,                                              -10000,   10000, 'building_extras', 'Seed'),
    "flag_sign_scale_seed":           P('Socket_136', 'INT',       1,                                              -10000,   10000, 'building_extras', 'scale Seed'),
    "flag_sign_position_seed":        P('Socket_137', 'INT',       1,                                              -10000,   10000, 'building_extras', 'Position Seed'),
    "scaffolding_collection":         P('Socket_138', 'COLLECTION', 'Scaffolding',                                    None,    None, 'building_extras', 'Collection'),
    "scaffolding_edge_selection":     P('Socket_139', 'FLOAT',     0.5,                                               0.0,     1.0, 'building_extras', 'select edges'),
    "scaffolding_seed":               P('Socket_140', 'INT',       0,                                              -10000,   10000, 'building_extras', 'Seed'),
    "roof_material_1":                P('Socket_147', 'MATERIAL',  'CityGenroof.001',                                None,    None, 'roofs',          'Roof Material'),
    "roof_material_2":                P('Socket_148', 'MATERIAL',  'CityGenroof.002',                                None,    None, 'roofs',          'Roof Material'),
    "roof_material_3":                P('Socket_149', 'MATERIAL',  'CityGenroof.003',                                None,    None, 'roofs',          'Roof Material'),
    "roof_material_seed":             P('Socket_164', 'INT',       1,                                              -10000,   10000, 'roofs',          'Seed'),
    "roof_asset_spacing":             P('Socket_174', 'FLOAT',     3.0,                                               0.0,    None, 'roofs',          'Distance Min'),
    "roof_asset_density":             P('Socket_175', 'FLOAT',     1.0,                                               0.0,     1.0, 'roofs',          'Density Factor'),
    "roof_asset_edge_distance":       P('Socket_176', 'FLOAT',     2.0,                                           -10000.0, 10000.0, 'roofs',          'Distance from edge'),
    "roof_asset_scale_min":           P('Socket_177', 'FLOAT',     0.5,                                              None,    None, 'roofs',          'Scale Min'),
    "roof_asset_scale_max":           P('Socket_178', 'FLOAT',     1.5,                                              None,    None, 'roofs',          'Scale Max'),
    "roof_asset_seed":                P('Socket_179', 'INT',       0,                                              -10000,   10000, 'roofs',          'Seed'),
    "roof_asset_collection":          P('Socket_180', 'COLLECTION', '05 US Roof assets',                              None,    None, 'roofs',          'Asset Type 1'),
    "roof_asset_collection_alt":      P('Socket_181', 'COLLECTION', '04 Asian Roof assets',                           None,    None, 'roofs',          'Asset Type 2'),
    "park_path_subdiv":               P('Socket_154', 'INT',       3,                                                   0,       6, 'parks',          'Path Subdivision'),
    "park_path_seed":                 P('Socket_155', 'INT',       3,                                                   0,    None, 'parks',          'Path Seed'),
    "park_path_iterations":           P('Socket_156', 'INT',       2,                                                   0,    None, 'parks',          'Path Iterations'),
    "park_path_width":                P('Socket_157', 'FLOAT',     2.0,                                               0.0,    None, 'parks',          'Path Radius'),
    "park_tree_spacing":              P('Socket_158', 'FLOAT',     3.0,                                               0.0,    None, 'parks',          'Tree Distance Min'),
    "park_tree_density":              P('Socket_159', 'FLOAT',     1.0,                                               0.0,     1.0, 'parks',          'Tree Density Factor'),
    "park_tree_seed":                 P('Socket_160', 'INT',       0,                                                None,    None, 'parks',          'Tree Seed'),
    "park_tree_scale_min":            P('Socket_161', 'FLOAT',     0.4,                                              None,    None, 'parks',          'Min Scale'),
    "park_tree_scale_max":            P('Socket_162', 'FLOAT',     1.0,                                              None,    None, 'parks',          'Max Scale'),
    "output_building_footprints":     P('Socket_163', 'BOOL',      False,                                            None,    None, 'output',         'Get Building Base Plan'),
    "realize_instances":              P('Socket_165', 'BOOL',      False,                                            None,    None, 'output',         'Realize Instances'),
    "output_real_mesh":               P('Socket_187', 'BOOL',      True,                                             None,    None, 'output',         'Real Mesh'),
    "output_instances":               P('Socket_188', 'BOOL',      True,                                             None,    None, 'output',         'Instances'),
}

del P

#: Every seed parameter, reshuffled together by :meth:`City.reseed`.
SEED_PARAMS: tuple[str, ...] = tuple(n for n in PARAMS if n.endswith("_seed"))

_ID_KINDS = frozenset({"COLLECTION", "MATERIAL", "OBJECT"})


# --------------------------------------------------------------------------- #
# Per-block marks (mesh attributes the node group reads)
#
# The add-on writes these from Edit Mode, one selection at a time.  Here they
# are painted by index, slice or predicate.
# --------------------------------------------------------------------------- #


@dataclass(frozen=True)
class Mark:
    """A mesh attribute the node group reads per face / edge / vertex."""

    attribute: str
    type: str  # INT | FLOAT
    domain: str  # FACE | EDGE | POINT
    doc: str


MARKS: dict[str, Mark] = {
    "floors":             Mark("Custom_Height",                    "INT",   "FACE",  "Per-block floor count; 0 falls back to the global range"),
    "delete_building":    Mark("Delete Building",                  "INT",   "FACE",  "1 leaves the block empty"),
    "park":               Mark("assign Park",                      "INT",   "FACE",  "1 turns the block into a park"),
    "modern":             Mark("modern building",                  "INT",   "FACE",  "1 forces the modern asset set"),
    "low_poly":           Mark("low poly",                         "INT",   "FACE",  "1 swaps in low-poly geometry"),
    "facade_asset":       Mark("custom Facade Asset index",        "INT",   "FACE",  "Pick a specific facade asset by index"),
    "ground_floor_asset": Mark("custom Ground Floor Asset index",  "INT",   "FACE",  "Pick a specific ground-floor asset by index"),
    "zshape_amount":      Mark("Zshape Amount",                    "INT",   "FACE",  "Number of setbacks in the building silhouette"),
    "zshape_height":      Mark("Zshape Height",                    "INT",   "FACE",  "Floors between setbacks"),
    "zshape_insert":      Mark("Zshape insert",                    "FLOAT", "FACE",  "How far each setback steps in"),
    "bus_lane":           Mark("add bus lane",                     "INT",   "EDGE",  "1 marks the street edge as a bus lane"),
    "no_street_trees":    Mark("delete Trees from Edge",           "INT",   "EDGE",  "1 removes street trees along the edge"),
    "intersection_grid":  Mark("add intersection grid",            "INT",   "POINT", "1 adds a grid at the intersection"),
    "no_crosswalk":       Mark("delete cross walk",                "INT",   "POINT", "1 removes the crosswalk at the intersection"),
}

_DOMAIN_ATTR = {"FACE": "polygons", "EDGE": "edges", "POINT": "vertices"}


# --------------------------------------------------------------------------- #
# Materials driven outside the node group
# --------------------------------------------------------------------------- #

INTERIOR_SHADERS = (
    "CityGen_Interior_Room_Shader",
    "CityGen_Interior_Office_Shader",
    "CityGen_Interior_Store_Shader",
)

EMISSION_MATERIALS = (
    "CityGen_Red_Emission",
    "CityGen_Green_Emission",
    "CityGen_Blue_Emission",
    "CityGenLamp_Emission",
    "CityGen_Yellow_Emission",
)

# Input index on the "Group" node inside each interior shader.
_INTERIOR_INPUTS = {
    "room_seed": 0,
    "shutters": 1,
    "curtains": 2,
    "curtain_seed": 3,
    "hue_variation": 4,
    "hue": 5,
    "emission": 6,
    "light_chance": 7,
    "seed": 8,
}

# The add-on mirrors these on the Scene and re-applies them on every frame
# change.  Writing both keeps values from being reverted when it is registered.
_INTERIOR_SCENE_PROPS = {
    "room_seed": "room_seed",
    "shutters": "close_roller_shutter",
    "curtains": "close_curtains",
    "curtain_seed": "curtain_shutter_seed",
    "hue_variation": "randomise_hue",
    "hue": "change_hue",
    "emission": "emission_strength",
    "light_chance": "light_probability",
    "seed": "seed",
}


# --------------------------------------------------------------------------- #
# Value handling
# --------------------------------------------------------------------------- #


def _suggest(name: str, options: Iterable[str]) -> str:
    close = difflib.get_close_matches(name, list(options), n=3, cutoff=0.4)
    return f" Did you mean: {', '.join(close)}?" if close else ""


def _store_for(kind: str):
    if kind == "COLLECTION":
        return bpy.data.collections, bpy.types.Collection
    if kind == "MATERIAL":
        return bpy.data.materials, bpy.types.Material
    return bpy.data.objects, bpy.types.Object


def _resolve_datablock(kind: str, value: Any, name: str):
    """Accept a datablock, or its name (tolerating case and stray whitespace).

    Several of the add-on's collections ship with a trailing space in their
    name -- ``"Universal side walk assets "`` -- so exact-match-only lookups are
    a trap.
    """
    store, rna = _store_for(kind)
    if value is None:
        return None
    if isinstance(value, rna):
        return value
    if not isinstance(value, str):
        raise TypeError(
            f"{name}: expected a {rna.__name__} or a name, got {type(value).__name__}"
        )
    if value in store:
        return store[value]
    wanted = value.strip().casefold()
    for block in store:
        if block.name.strip().casefold() == wanted:
            return block
    raise KeyError(
        f"{name}: no {kind.lower()} named {value!r}."
        f"{_suggest(value, (b.name for b in store))}"
        " (call load_assets() first if the add-on data is not in this file)"
    )


def _clamp(value, param: Param, name: str):
    out = value
    if param.min is not None and out < param.min:
        out = type(value)(param.min)
    if param.max is not None and out > param.max:
        out = type(value)(param.max)
    if out != value:
        warnings.warn(
            f"{name}={value!r} is outside {param.min}..{param.max}; clamped to {out!r}",
            stacklevel=4,
        )
    return out


def _coerce(param: Param, value: Any, name: str):
    """Turn a friendly value into exactly the type the IDProperty demands.

    Geometry-nodes modifier inputs reject mismatched types outright -- assigning
    ``3.0`` to an Int socket raises ``TypeError`` -- so coercion happens here
    rather than surfacing as a confusing Blender error.
    """
    if param.kind in _ID_KINDS:
        return _resolve_datablock(param.kind, value, name)

    if param.kind == "BOOL":
        if isinstance(value, str):
            raise TypeError(f"{name}: expected True/False, got the string {value!r}")
        return bool(value)

    try:
        number = float(value)
    except (TypeError, ValueError):
        raise TypeError(f"{name}: expected a number, got {value!r}") from None

    if param.kind == "INT":
        rounded = int(round(number))
        if not isinstance(value, bool) and rounded != number:
            warnings.warn(
                f"{name} takes whole numbers; {value!r} rounded to {rounded}",
                stacklevel=4,
            )
        return _clamp(rounded, param, name)

    return _clamp(number, param, name)


def _pair(value: Any, name: str) -> tuple[Any, Any]:
    """``(lo, hi)`` from a 2-sequence, or ``(v, v)`` from a single value."""
    if isinstance(value, (tuple, list)):
        if len(value) != 2:
            raise ValueError(f"{name}: expected (min, max) or a single value")
        return value[0], value[1]
    return value, value


def _srgb_to_linear(c: float) -> float:
    return c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4


def _rgba(color: Any) -> tuple[float, float, float, float]:
    """Colour to linear RGBA.

    Hex strings (``"#e0491b"``) and 0-255 integer triples are read as sRGB and
    converted; float triples are taken as linear and passed through, matching
    what Blender stores on a colour ramp.
    """
    if isinstance(color, str):
        text = color.lstrip("#")
        if len(text) not in (6, 8):
            raise ValueError(f"expected #rrggbb or #rrggbbaa, got {color!r}")
        vals = [int(text[i : i + 2], 16) / 255.0 for i in range(0, len(text), 2)]
        rgb = [_srgb_to_linear(v) for v in vals[:3]]
        return (*rgb, vals[3] if len(vals) == 4 else 1.0)

    vals = list(color)
    if len(vals) not in (3, 4):
        raise ValueError(f"expected 3 or 4 components, got {color!r}")
    if any(isinstance(v, int) and v > 1 for v in vals):
        rgb = [_srgb_to_linear(v / 255.0) for v in vals[:3]]
        alpha = vals[3] / 255.0 if len(vals) == 4 else 1.0
        return (*rgb, alpha)
    return (*[float(v) for v in vals[:3]], float(vals[3]) if len(vals) == 4 else 1.0)


# --------------------------------------------------------------------------- #
# Loading the add-on's data
# --------------------------------------------------------------------------- #


def _find_layer_collection(layer_collection, name: str):
    if layer_collection.name == name:
        return layer_collection
    for child in layer_collection.children:
        found = _find_layer_collection(child, name)
        if found is not None:
            return found
    return None


def load_assets(*, reload: bool = False, hide_assets: bool = True, tidy: bool = True):
    """Append the City Generator node group and its asset library.

    Cached: later calls are free once the node group is in the file.

    Args:
        reload: Append again even if the node group is already present.
        hide_assets: Exclude the raw asset collection from the view layer, so
            the source models do not show up in the viewport or renders. This
            mirrors what the add-on's Import button does.
        tidy: Remove the add-on's bundled demo object, which arrives as a
            dependency and otherwise logs dependency-cycle warnings on every
            depsgraph evaluation. Only ever removes an object this call
            appended, never one already in the file.

    Returns:
        The ``City_Generator_2.0`` node group.
    """
    existing = bpy.data.node_groups.get(NODE_GROUP)
    if existing is not None and not reload:
        return existing

    if not os.path.exists(BLEND_FILE):
        raise FileNotFoundError(
            f"{BLEND_FILE} not found. Keep city_api.py next to the add-on's .blend."
        )

    before = set(bpy.data.objects.keys())
    bpy.ops.wm.append(
        directory=os.path.join(BLEND_FILE, "NodeTree"),
        filename=NODE_GROUP,
        autoselect=False,
    )

    node_group = bpy.data.node_groups.get(NODE_GROUP)
    if node_group is None:
        raise RuntimeError(f"appending {NODE_GROUP!r} from {BLEND_FILE} produced nothing")

    if hide_assets:
        layer = _find_layer_collection(bpy.context.view_layer.layer_collection, ASSET_COLLECTION)
        if layer is not None:
            layer.exclude = True
            bpy.context.view_layer.update()

    if tidy and DEMO_OBJECT in (set(bpy.data.objects.keys()) - before):
        bpy.data.objects.remove(bpy.data.objects[DEMO_OBJECT])

    return node_group


def available_collections(contains: str = "") -> list[str]:
    """Asset collection names, for parameters that take a collection."""
    return sorted(c.name for c in bpy.data.collections if contains.casefold() in c.name.casefold())


def available_materials(contains: str = "CityGen") -> list[str]:
    """Asset material names, for parameters that take a material."""
    return sorted(m.name for m in bpy.data.materials if contains.casefold() in m.name.casefold())


# --------------------------------------------------------------------------- #
# Layouts
#
# The node group turns a flat mesh into a city: faces become blocks, edges
# become streets, vertices become intersections.
# --------------------------------------------------------------------------- #


def grid_layout(
    blocks: int | tuple[int, int] = (3, 3),
    block_size: float | tuple[float, float] = 80.0,
    *,
    jitter: float = 0.0,
    seed: int = 1,
    name: str = "City_Layout",
    location: Sequence[float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    """A rectangular street grid.

    Args:
        blocks: Block count as ``n`` or ``(x, y)``.
        block_size: Block size in metres as ``s`` or ``(x, y)``.
        jitter: 0-1; randomly offsets interior intersections for a less
            mechanical layout. 0 keeps the grid perfectly regular.
        seed: Seed for ``jitter``.
        name: Name for the new mesh object.
        location: Where to place the object.
    """
    nx, ny = (int(v) for v in _pair(blocks, "blocks"))
    sx, sy = (float(v) for v in _pair(block_size, "block_size"))
    if nx < 1 or ny < 1:
        raise ValueError("blocks must be at least 1 in each direction")

    rng = random.Random(seed)
    width, height = nx * sx, ny * sy
    verts = []
    for iy in range(ny + 1):
        for ix in range(nx + 1):
            x = ix * sx - width / 2.0
            y = iy * sy - height / 2.0
            if jitter and 0 < ix < nx and 0 < iy < ny:
                x += rng.uniform(-jitter, jitter) * sx * 0.5
                y += rng.uniform(-jitter, jitter) * sy * 0.5
            verts.append((x, y, 0.0))

    stride = nx + 1
    faces = []
    for iy in range(ny):
        for ix in range(nx):
            a = iy * stride + ix
            faces.append((a, a + 1, a + stride + 1, a + stride))

    return _mesh_object(name, verts, faces, location)


def outline_layout(
    points: Iterable[Sequence[float]],
    *,
    name: str = "City_Layout",
    location: Sequence[float] = (0.0, 0.0, 0.0),
) -> bpy.types.Object:
    """A single block from a 2D or 3D outline.

    Args:
        points: Boundary points in order, as ``(x, y)`` or ``(x, y, z)``. Do not
            repeat the first point.
    """
    verts = []
    for point in points:
        vals = list(point)
        if len(vals) == 2:
            vals.append(0.0)
        verts.append(tuple(float(v) for v in vals[:3]))
    if len(verts) < 3:
        raise ValueError("an outline needs at least 3 points")
    return _mesh_object(name, verts, [tuple(range(len(verts)))], location)


def _mesh_object(name, verts, faces, location) -> bpy.types.Object:
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(list(verts), [], list(faces))
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    obj.location = tuple(location)
    bpy.context.scene.collection.objects.link(obj)
    return obj


# --------------------------------------------------------------------------- #
# City
# --------------------------------------------------------------------------- #

Faces = Any  # None | "all" | int | Iterable[int] | slice | Callable


class City:
    """A city, driven by named parameters.

    Every method that changes something returns ``self``, so calls chain::

        City.grid(blocks=(4, 4)).streets(width=18).buildings(floors=(3, 20))

    The underlying object is always available as :attr:`object`, and any of the
    153 node-group inputs can be set by name with :meth:`set` -- the grouped
    methods below are a convenience, not a restriction.
    """

    # -- construction ------------------------------------------------------ #

    def __init__(
        self,
        obj: bpy.types.Object | str | None = None,
        *,
        name: str = "City",
        blocks: int | tuple[int, int] = (3, 3),
        block_size: float | tuple[float, float] = 80.0,
        jitter: float = 0.0,
        seed: int = 1,
        load: bool = True,
        **params: Any,
    ):
        """Wrap an object, or build a default grid layout.

        Args:
            obj: An existing mesh object or its name. If omitted, a grid layout
                is created from ``blocks`` / ``block_size`` / ``jitter``.
            name: Name for the created layout object.
            load: Append the add-on's assets if they are not loaded yet.
            **params: Any parameter names from :data:`PARAMS`, applied at once.
        """
        if load:
            load_assets()

        if obj is None:
            obj = grid_layout(blocks, block_size, jitter=jitter, seed=seed, name=name)
        elif isinstance(obj, str):
            found = bpy.data.objects.get(obj)
            if found is None:
                raise KeyError(f"no object named {obj!r}.{_suggest(obj, bpy.data.objects.keys())}")
            obj = found
        if obj.type != "MESH":
            raise TypeError(f"{obj.name!r} is a {obj.type} object; the layout must be a mesh")

        self.object = obj
        self._ensure_modifier()
        if params:
            self.set(**params)

    @classmethod
    def grid(
        cls,
        blocks: int | tuple[int, int] = (3, 3),
        block_size: float | tuple[float, float] = 80.0,
        *,
        jitter: float = 0.0,
        seed: int = 1,
        name: str = "City",
        **params: Any,
    ) -> "City":
        """A city on a street grid.

        ::

            City.grid(blocks=(6, 4), block_size=70, jitter=0.2, street_width=20)
        """
        return cls(
            grid_layout(blocks, block_size, jitter=jitter, seed=seed, name=name), **params
        )

    @classmethod
    def outline(cls, points: Iterable[Sequence[float]], *, name: str = "City", **params: Any) -> "City":
        """A single city block from an outline."""
        return cls(outline_layout(points, name=name), **params)

    @classmethod
    def wrap(cls, obj: bpy.types.Object | str, **params: Any) -> "City":
        """Drive an existing mesh, adding the modifier if it is missing."""
        return cls(obj, **params)

    def _ensure_modifier(self) -> bpy.types.Modifier:
        mod = self.object.modifiers.get(NODE_GROUP)
        if mod is None:
            mod = self.object.modifiers.new(type="NODES", name=NODE_GROUP)
            mod.node_group = load_assets()
        elif mod.node_group is None:
            mod.node_group = load_assets()
        return mod

    # -- core parameter access --------------------------------------------- #

    @property
    def modifier(self) -> bpy.types.Modifier:
        """The geometry-nodes modifier carrying the parameters."""
        return self._ensure_modifier()

    @property
    def mesh(self) -> bpy.types.Mesh:
        """The layout mesh: faces are blocks, edges streets, vertices junctions."""
        return self.object.data

    def set(self, **params: Any) -> "City":
        """Set any parameters by name.

        Values are coerced to the socket's type and clamped to its range, and
        collections/materials/objects may be given as datablocks or names::

            city.set(street_width=22, lanes=4, roof_asset_collection="05 US Roof assets")
        """
        mod = self.modifier
        for name, value in params.items():
            param = PARAMS.get(name)
            if param is None:
                raise KeyError(f"unknown parameter {name!r}.{_suggest(name, PARAMS)}")
            if value is KEEP:
                continue
            mod[param.socket] = _coerce(param, value, name)
        self.update()
        return self

    def get(self, name: str) -> Any:
        """Read one parameter's current value."""
        param = PARAMS.get(name)
        if param is None:
            raise KeyError(f"unknown parameter {name!r}.{_suggest(name, PARAMS)}")
        mod = self.modifier
        return mod[param.socket] if param.socket in mod else param.default

    def values(self, group: str | None = None) -> dict[str, Any]:
        """Current values, optionally limited to one group."""
        return {
            name: self.get(name)
            for name, param in PARAMS.items()
            if group is None or param.group == group
        }

    def _set_pairs(self, pairs: Iterable[tuple[str, Any]], extra: dict[str, Any]) -> "City":
        updates = {name: value for name, value in pairs if value is not KEEP}
        updates.update(extra)
        return self.set(**updates) if updates else self

    def update(self) -> "City":
        """Push changes into the dependency graph.

        Writing a modifier IDProperty does not flag the object as changed, so
        this is called for you after every setter -- reach for it only if you
        edit ``city.modifier[...]`` by hand.
        """
        self.object.update_tag()
        bpy.context.view_layer.update()
        return self

    def reset(self, group: str | None = None) -> "City":
        """Restore parameters to the node group's defaults."""
        self.set(
            **{
                name: param.default
                for name, param in PARAMS.items()
                if group is None or param.group == group
            }
        )
        return self

    def reseed(self, seed: int = 1, *, group: str | None = None) -> "City":
        """Reshuffle every random seed at once.

        The node group exposes about forty separate seeds. This derives all of
        them from one number, so ``city.reseed(5)`` gives a completely different
        city with the same settings, reproducibly.

        Args:
            seed: Master seed.
            group: Only reseed one group, e.g. ``"buildings"``.
        """
        rng = random.Random(seed)
        updates = {}
        for name in SEED_PARAMS:
            param = PARAMS[name]
            if group is not None and param.group != group:
                continue
            low = int(param.min) if param.min is not None else 0
            high = int(param.max) if param.max is not None else 10000
            updates[name] = rng.randint(max(low, 0), max(min(high, 10000), 1))
        return self.set(**updates)

    # -- streets ----------------------------------------------------------- #

    def streets(
        self,
        *,
        width: Any = KEEP,
        lanes: Any = KEEP,
        sidewalk_width: Any = KEEP,
        parking_lane_chance: Any = KEEP,
        corner_radius: Any = KEEP,
        material: Any = KEEP,
        uv_scale: Any = KEEP,
        decals: Any = KEEP,
        decal_spacing: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Road width, lane count and kerbside layout.

        ::

            city.streets(width=20, lanes=3, sidewalk_width=6, parking_lane_chance=0.8)
        """
        return self._set_pairs(
            [
                ("street_width", width),
                ("lanes", lanes),
                ("sidewalk_width", sidewalk_width),
                ("parking_lane_chance", parking_lane_chance),
                ("corner_radius", corner_radius),
                ("street_material", material),
                ("street_uv_scale", uv_scale),
                ("decal_collection", decals),
                ("decal_spacing", decal_spacing),
                ("street_seed", seed),
            ],
            extra,
        )

    def sidewalks(
        self,
        *,
        height: Any = KEEP,
        curb_width: Any = KEEP,
        curb_height: Any = KEEP,
        material: Any = KEEP,
        uv_scale: Any = KEEP,
        assets: Any = KEEP,
        alt_assets: Any = KEEP,
        use_alt: Any = KEEP,
        alt_chance: Any = KEEP,
        asset_spacing: Any = KEEP,
        edge_selection: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Kerbs, and the props scattered along the pavement.

        ``assets`` / ``alt_assets`` take collections such as
        ``"Universal side walk assets "`` or ``"Asian side walk assets "``; set
        ``use_alt=True`` to mix the second set in at ``alt_chance``.
        """
        return self._set_pairs(
            [
                ("sidewalk_height", height),
                ("curb_width", curb_width),
                ("curb_height", curb_height),
                ("sidewalk_material", material),
                ("sidewalk_uv_scale", uv_scale),
                ("sidewalk_asset_collection", assets),
                ("sidewalk_asset_collection_alt", alt_assets),
                ("use_alt_sidewalk_assets", use_alt),
                ("alt_sidewalk_asset_chance", alt_chance),
                ("sidewalk_asset_spacing", asset_spacing),
                ("sidewalk_asset_edge_selection", edge_selection),
            ],
            extra,
        )

    def markings(
        self,
        *,
        lane_distance: Any = KEEP,
        width: Any = KEEP,
        dashed_chance: Any = KEEP,
        dashed_length: Any = KEEP,
        stop_line_width: Any = KEEP,
        side_lanes: Any = KEEP,
        diagonal_spacing: Any = KEEP,
        signs: Any = KEEP,
        sign_material: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Painted road markings. ``side_lanes`` takes ``(min, max)``."""
        pairs = []
        if side_lanes is not KEEP:
            low, high = _pair(side_lanes, "side_lanes")
            pairs += [("side_lane_min", low), ("side_lane_max", high)]
        pairs += [
            ("lane_marking_distance", lane_distance),
            ("lane_marking_width", width),
            ("dashed_line_chance", dashed_chance),
            ("dashed_line_length", dashed_length),
            ("stop_line_width", stop_line_width),
            ("diagonal_line_spacing", diagonal_spacing),
            ("direction_sign_collection", signs),
            ("direction_sign_material", sign_material),
            ("dashed_line_seed", seed),
            ("side_lane_seed", seed),
        ]
        return self._set_pairs(pairs, extra)

    def crosswalks(
        self,
        *,
        length: Any = KEEP,
        stripe_width: Any = KEEP,
        stripe_gap: Any = KEEP,
        material: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Zebra crossings. Remove individual ones with :meth:`no_crosswalk`."""
        return self._set_pairs(
            [
                ("crosswalk_length", length),
                ("crosswalk_stripe_width", stripe_width),
                ("crosswalk_stripe_gap", stripe_gap),
                ("crosswalk_material", material),
            ],
            extra,
        )

    def bike_lanes(self, *, chance: Any = KEEP, material: Any = KEEP, seed: Any = KEEP, **extra: Any) -> "City":
        """Per-street chance of a painted bike lane."""
        return self._set_pairs(
            [("bike_lane_chance", chance), ("bike_lane_material", material), ("bike_lane_seed", seed)],
            extra,
        )

    def parked_cars(
        self, *, spacing: Any = KEEP, gaps: Any = KEEP, seed: Any = KEEP, **extra: Any
    ) -> "City":
        """Cars along the kerb. ``gaps`` is the 0-1 chance of an empty space."""
        return self._set_pairs(
            [
                ("parked_car_spacing", spacing),
                ("parked_car_delete_chance", gaps),
                ("parked_car_delete_seed", seed),
            ],
            extra,
        )

    def intersections(
        self, *, grid_radius: Any = KEEP, grid_subdiv: Any = KEEP, material: Any = KEEP, **extra: Any
    ) -> "City":
        """Junction detail. Enable per-junction with :meth:`add_intersection_grid`."""
        return self._set_pairs(
            [
                ("intersection_grid_radius", grid_radius),
                ("intersection_grid_subdiv", grid_subdiv),
                ("intersection_grid_material", material),
            ],
            extra,
        )

    def street_lights(
        self,
        *,
        enabled: Any = KEEP,
        spacing: Any = KEEP,
        corner_distance: Any = KEEP,
        placement: Any = KEEP,
        optimised: Any = KEEP,
        collection: Any = KEEP,
        spot: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Street lamps.

        ``enabled`` switches on the actual light sources -- off by default,
        since they are only wanted for night renders. ``optimised=True`` uses
        the Cycles-friendly setup.
        """
        return self._set_pairs(
            [
                ("street_lights", enabled),
                ("street_light_spacing", spacing),
                ("street_light_corner_distance", corner_distance),
                ("street_light_placement", placement),
                ("street_lights_optimised", optimised),
                ("street_light_collection", collection),
                ("street_light_spot", spot),
            ],
            extra,
        )

    def traffic_lights(
        self,
        *,
        chance: Any = KEEP,
        corner_placement: Any = KEEP,
        collection: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Signals at junctions."""
        return self._set_pairs(
            [
                ("traffic_light_chance", chance),
                ("traffic_light_corner_placement", corner_placement),
                ("traffic_light_collection", collection),
                ("traffic_light_seed", seed),
            ],
            extra,
        )

    def railings(
        self,
        *,
        collection: Any = KEEP,
        length: Any = KEEP,
        corner_distance: Any = KEEP,
        edge_selection: Any = KEEP,
        gaps: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Pavement railings. ``edge_selection`` is the 0-1 share of edges used."""
        return self._set_pairs(
            [
                ("railing_collection", collection),
                ("railing_length", length),
                ("railing_corner_distance", corner_distance),
                ("railing_edge_selection", edge_selection),
                ("railing_delete_chance", gaps),
                ("railing_seed", seed),
                ("railing_delete_seed", seed),
            ],
            extra,
        )

    def trees(
        self,
        *,
        spacing: Any = KEEP,
        density: Any = KEEP,
        scale: Any = KEEP,
        position: Any = KEEP,
        corner_distance: Any = KEEP,
        street_chance: Any = KEEP,
        block_chance: Any = KEEP,
        collection: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Street trees. ``scale`` takes ``(min, max)``.

        ``street_chance`` and ``block_chance`` are the 0-1 chances of trees
        along a given street edge and around a given block.
        """
        pairs = []
        if scale is not KEEP:
            low, high = _pair(scale, "scale")
            pairs += [("tree_scale_min", low), ("tree_scale_max", high)]
        pairs += [
            ("tree_spacing", spacing),
            ("tree_density", density),
            ("tree_position", position),
            ("tree_corner_distance", corner_distance),
            ("tree_edge_chance", street_chance),
            ("tree_face_chance", block_chance),
            ("tree_collection", collection),
            ("tree_edge_seed", seed),
            ("tree_face_seed", seed),
            ("tree_scale_seed", seed),
            ("tree_density_seed", seed),
        ]
        return self._set_pairs(pairs, extra)

    # -- buildings --------------------------------------------------------- #

    def buildings(
        self,
        *,
        floors: Any = KEEP,
        seed: Any = KEEP,
        asset_seed: Any = KEEP,
        alt_style: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Building height and asset choice.

        ``floors`` takes ``(min, max)`` or a single storey count. ``alt_style``
        switches the node group to its second facade library -- the only
        building-library control the group exposes; the per-block
        :meth:`make_modern` mark selects the modern set for chosen blocks.

        ::

            city.buildings(floors=(4, 30), seed=9)
        """
        pairs = []
        if floors is not KEEP:
            low, high = _pair(floors, "floors")
            pairs += [("floors_min", low), ("floors_max", high)]
        pairs += [
            ("floors_seed", seed),
            ("building_asset_seed", asset_seed),
            ("alt_building_style", alt_style),
        ]
        return self._set_pairs(pairs, extra)

    def facades(
        self,
        *,
        order: Any = KEEP,
        mask_top_bottom: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """How facade assets are distributed over a building's floors.

        ``order`` slides from horizontal banding (0) to vertical (1).
        """
        return self._set_pairs(
            [
                ("facade_order", order),
                ("mask_top_bottom_floors", mask_top_bottom),
                ("facade_layer_seed", seed),
                ("facade_order_seed", seed),
            ],
            extra,
        )

    def floor_plans(
        self,
        *,
        randomise: Any = KEEP,
        chance: Any = KEEP,
        subdiv: Any = KEEP,
        offset: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Break up rectangular footprints. Needs ``randomise=True`` to apply."""
        return self._set_pairs(
            [
                ("randomise_floor_plan", randomise),
                ("floor_plan_chance", chance),
                ("floor_plan_subdiv", subdiv),
                ("floor_plan_offset", offset),
                ("floor_plan_seed", seed),
            ],
            extra,
        )

    def building_extras(
        self,
        *,
        fire_escape_chance: Any = KEEP,
        fire_escapes: Any = KEEP,
        flag_chance: Any = KEEP,
        flags: Any = KEEP,
        flag_floor_max: Any = KEEP,
        scaffolding: Any = KEEP,
        scaffolding_edges: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Fire escapes, hanging signs and scaffolding."""
        return self._set_pairs(
            [
                ("fire_escape_chance", fire_escape_chance),
                ("fire_escape_collection", fire_escapes),
                ("flag_sign_chance", flag_chance),
                ("flag_sign_collection", flags),
                ("flag_sign_floor_max", flag_floor_max),
                ("scaffolding_collection", scaffolding),
                ("scaffolding_edge_selection", scaffolding_edges),
                ("fire_escape_seed", seed),
                ("flag_sign_seed", seed),
                ("flag_sign_floor_seed", seed),
                ("flag_sign_scale_seed", seed),
                ("flag_sign_position_seed", seed),
                ("scaffolding_seed", seed),
            ],
            extra,
        )

    def roofs(
        self,
        *,
        assets: Any = KEEP,
        alt_assets: Any = KEEP,
        spacing: Any = KEEP,
        density: Any = KEEP,
        edge_distance: Any = KEEP,
        scale: Any = KEEP,
        materials: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Rooftop clutter. ``scale`` takes ``(min, max)``.

        ``materials`` takes up to three materials, picked per building.
        """
        pairs = []
        if scale is not KEEP:
            low, high = _pair(scale, "scale")
            pairs += [("roof_asset_scale_min", low), ("roof_asset_scale_max", high)]
        if materials is not KEEP:
            mats = list(materials) if isinstance(materials, (list, tuple)) else [materials]
            for index, mat in enumerate(mats[:3], start=1):
                pairs.append((f"roof_material_{index}", mat))
        pairs += [
            ("roof_asset_collection", assets),
            ("roof_asset_collection_alt", alt_assets),
            ("roof_asset_spacing", spacing),
            ("roof_asset_density", density),
            ("roof_asset_edge_distance", edge_distance),
            ("roof_asset_seed", seed),
            ("roof_material_seed", seed),
        ]
        return self._set_pairs(pairs, extra)

    # -- parks and traffic ------------------------------------------------- #

    def parks(
        self,
        *,
        path_width: Any = KEEP,
        path_subdiv: Any = KEEP,
        path_iterations: Any = KEEP,
        tree_spacing: Any = KEEP,
        tree_density: Any = KEEP,
        tree_scale: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Park layout. Choose which blocks are parks with :meth:`make_park`.

        ``tree_scale`` takes ``(min, max)``.
        """
        pairs = []
        if tree_scale is not KEEP:
            low, high = _pair(tree_scale, "tree_scale")
            pairs += [("park_tree_scale_min", low), ("park_tree_scale_max", high)]
        pairs += [
            ("park_path_width", path_width),
            ("park_path_subdiv", path_subdiv),
            ("park_path_iterations", path_iterations),
            ("park_tree_spacing", tree_spacing),
            ("park_tree_density", tree_density),
            ("park_path_seed", seed),
            ("park_tree_seed", seed),
        ]
        return self._set_pairs(pairs, extra)

    def traffic(
        self,
        *,
        enabled: Any = KEEP,
        cars: Any = KEEP,
        speed: Any = KEEP,
        scale: Any = KEEP,
        spacing: Any = KEEP,
        gaps: Any = KEEP,
        intersection_distance: Any = KEEP,
        headlights: Any = KEEP,
        show_paths: Any = KEEP,
        car_collection: Any = KEEP,
        seed: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """Moving traffic. ``speed`` and ``scale`` take ``(min, max)``.

        ``cars`` sets the number of traffic paths; ``gaps`` is the 0-1 chance of
        dropping a car. Cars only move once frames advance -- call
        :meth:`bake_traffic` to cache the motion, or :meth:`advance_to_frame`
        for a single later frame.

        ::

            city.traffic(cars=120, speed=(0.3, 0.8), headlights=True)
        """
        pairs = []
        if speed is not KEEP:
            low, high = _pair(speed, "speed")
            pairs += [("car_speed_min", low), ("car_speed_max", high)]
        if scale is not KEEP:
            low, high = _pair(scale, "scale")
            pairs += [("car_scale_min", low), ("car_scale_max", high)]
        pairs += [
            ("traffic_enabled", enabled),
            ("traffic_path_count", cars),
            ("car_spacing", spacing),
            ("car_delete_chance", gaps),
            ("car_intersection_distance", intersection_distance),
            ("car_headlights", headlights),
            ("show_traffic_paths", show_paths),
            ("car_collection", car_collection),
            ("traffic_path_seed", seed),
            ("car_speed_seed", seed),
            ("car_instance_seed", seed),
            ("car_scale_seed", seed),
        ]
        return self._set_pairs(pairs, extra)

    # -- lighting ---------------------------------------------------------- #

    def night(
        self,
        *,
        street_lights: Any = KEEP,
        optimised: Any = KEEP,
        spot: Any = KEEP,
        headlights: Any = KEEP,
        emission: float | None = None,
        **extra: Any,
    ) -> "City":
        """Set up a night look.

        ``emission`` scales the shared CityGen emission materials, which are
        global to the .blend rather than per-city.

        ::

            city.night(street_lights=True, headlights=True, emission=3.0)
        """
        if emission is not None:
            emission_strength(emission)
        return self._set_pairs(
            [
                ("street_lights", street_lights),
                ("street_lights_optimised", optimised),
                ("street_light_spot", spot),
                ("car_headlights", headlights),
            ],
            extra,
        )

    def windows(self, **kwargs: Any) -> "City":
        """Lit windows and interiors -- see :func:`windows`.

        ::

            city.windows(light_chance=0.8, emission=4.0, curtains=0.5)
        """
        windows(**kwargs)
        return self

    def enable(
        self, *, buildings: Any = KEEP, streets: Any = KEEP, traffic: Any = KEEP, **extra: Any
    ) -> "City":
        """Turn whole systems on or off, e.g. to preview streets alone."""
        return self._set_pairs(
            [
                ("buildings_enabled", buildings),
                ("streets_enabled", streets),
                ("traffic_enabled", traffic),
            ],
            extra,
        )

    def output(
        self,
        *,
        real_mesh: Any = KEEP,
        instances: Any = KEEP,
        realize: Any = KEEP,
        footprints: Any = KEEP,
        layout_edit: Any = KEEP,
        **extra: Any,
    ) -> "City":
        """What the modifier emits.

        ``realize=True`` converts instances into real geometry inside the node
        tree, which is very heavy -- tens of millions of vertices even for a
        small grid. Prefer leaving instances alone unless an exporter needs
        real meshes.
        """
        return self._set_pairs(
            [
                ("output_real_mesh", real_mesh),
                ("output_instances", instances),
                ("realize_instances", realize),
                ("output_building_footprints", footprints),
                ("layout_edit", layout_edit),
            ],
            extra,
        )

    # -- per-block marks --------------------------------------------------- #

    def _position_getter(self, domain: str):
        """A position for each element, so predicates can select by location.

        Faces report their centre and vertices their coordinate; edges have no
        centre of their own, so their midpoint is computed.
        """
        if domain == "FACE":
            return lambda element: element.center
        if domain == "POINT":
            return lambda element: element.co
        vertices = self.mesh.vertices
        return lambda element: (
            vertices[element.vertices[0]].co + vertices[element.vertices[1]].co
        ) / 2.0

    def _indices(self, domain: str, selection: Faces) -> list[int]:
        """Resolve a selection into element indices on ``domain``."""
        elements = getattr(self.mesh, _DOMAIN_ATTR[domain])
        count = len(elements)

        if selection is None or (isinstance(selection, str) and selection == "all"):
            return list(range(count))
        if isinstance(selection, str):
            raise ValueError(f"unknown selection {selection!r}; use 'all', indices or a function")
        if isinstance(selection, slice):
            return list(range(count))[selection]
        if isinstance(selection, int):
            selection = [selection]
        if callable(selection):
            position = self._position_getter(domain)
            return [
                element.index
                for element in elements
                if _call_predicate(selection, element.index, position(element))
            ]

        out = []
        for index in selection:
            index = int(index)
            if not -count <= index < count:
                raise IndexError(
                    f"index {index} is out of range; the layout has {count} "
                    f"{_DOMAIN_ATTR[domain]}"
                )
            out.append(index % count)
        return out

    def mark(self, key: str, selection: Faces = "all", value: Any = 1) -> "City":
        """Write one of the node group's per-element marks.

        ``selection`` accepts indices, ``"all"``, a slice, or a predicate
        ``fn(index, position)`` -- so the Edit Mode click-through becomes::

            city.mark("park", [0, 3, 8])
            city.mark("floors", lambda i, p: p.length < 100, value=40)

        See :data:`MARKS` for the available keys; the named helpers below are
        usually clearer.
        """
        spec = MARKS.get(key)
        if spec is None:
            raise KeyError(f"unknown mark {key!r}.{_suggest(key, MARKS)}")

        mesh = self.mesh
        attribute = mesh.attributes.get(spec.attribute)
        if attribute is not None and (
            attribute.data_type != spec.type or attribute.domain != spec.domain
        ):
            mesh.attributes.remove(attribute)
            attribute = None
        if attribute is None:
            mesh.attributes.new(name=spec.attribute, type=spec.type, domain=spec.domain)
        attribute = mesh.attributes[spec.attribute]

        typed = int(value) if spec.type == "INT" else float(value)
        for index in self._indices(spec.domain, selection):
            attribute.data[index].value = typed
        return self.update()

    def clear_marks(self, *keys: str) -> "City":
        """Remove painted marks; with no arguments, remove all of them."""
        mesh = self.mesh
        for key in keys or tuple(MARKS):
            spec = MARKS[key]
            attribute = mesh.attributes.get(spec.attribute)
            if attribute is not None:
                mesh.attributes.remove(attribute)
        return self.update()

    def set_floors(self, faces: Faces, floors: int) -> "City":
        """Override storey count on chosen blocks.

        ::

            city.set_floors([0, 1, 2], 45)                       # by index
            city.set_floors(lambda i, p: p.x > 0, floors=8)      # by position
        """
        return self.mark("floors", faces, floors)

    def delete_buildings(self, faces: Faces, delete: bool = True) -> "City":
        """Leave the chosen blocks empty."""
        return self.mark("delete_building", faces, int(delete))

    def make_park(self, faces: Faces, park: bool = True) -> "City":
        """Turn the chosen blocks into parks -- shape them with :meth:`parks`."""
        return self.mark("park", faces, int(park))

    def make_modern(self, faces: Faces, modern: bool = True) -> "City":
        """Use the modern building set on the chosen blocks."""
        return self.mark("modern", faces, int(modern))

    def make_low_poly(self, faces: Faces, low_poly: bool = True) -> "City":
        """Swap in low-poly buildings, for distant blocks."""
        return self.mark("low_poly", faces, int(low_poly))

    def set_facade_asset(self, faces: Faces, index: int) -> "City":
        """Force a specific facade asset index on the chosen blocks."""
        return self.mark("facade_asset", faces, index)

    def set_ground_floor_asset(self, faces: Faces, index: int) -> "City":
        """Force a specific ground-floor asset index on the chosen blocks."""
        return self.mark("ground_floor_asset", faces, index)

    def set_zshape(
        self, faces: Faces, *, amount: Any = KEEP, height: Any = KEEP, insert: Any = KEEP
    ) -> "City":
        """Step buildings back as they rise, for a tiered silhouette.

        ::

            city.set_zshape([4], amount=3, height=6, insert=0.4)
        """
        for key, value in (
            ("zshape_amount", amount),
            ("zshape_height", height),
            ("zshape_insert", insert),
        ):
            if value is not KEEP:
                self.mark(key, faces, value)
        return self

    def add_bus_lane(self, edges: Faces, add: bool = True) -> "City":
        """Mark street edges as bus lanes."""
        return self.mark("bus_lane", edges, int(add))

    def remove_street_trees(self, edges: Faces, remove: bool = True) -> "City":
        """Strip street trees from the chosen edges."""
        return self.mark("no_street_trees", edges, int(remove))

    def add_intersection_grid(self, points: Faces, add: bool = True) -> "City":
        """Add the junction grid at the chosen vertices."""
        return self.mark("intersection_grid", points, int(add))

    def no_crosswalk(self, points: Faces, remove: bool = True) -> "City":
        """Remove crossings at the chosen junction vertices."""
        return self.mark("no_crosswalk", points, int(remove))

    # -- inspection -------------------------------------------------------- #

    def stats(self) -> dict[str, int]:
        """Evaluated geometry counts, handy as a smoke test.

        Returns ``blocks``/``streets``/``junctions`` from the layout, plus the
        evaluated ``vertices``, ``faces`` and ``instances``.
        """
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = self.object.evaluated_get(depsgraph)
        vertices = faces = 0
        try:
            mesh = evaluated.to_mesh()
        except RuntimeError:
            mesh = None
        if mesh is not None:
            vertices, faces = len(mesh.vertices), len(mesh.polygons)
            evaluated.to_mesh_clear()
        instances = sum(
            1
            for inst in depsgraph.object_instances
            if inst.is_instance and inst.parent and inst.parent.original == self.object
        )
        return {
            "blocks": len(self.mesh.polygons),
            "streets": len(self.mesh.edges),
            "junctions": len(self.mesh.vertices),
            "vertices": vertices,
            "faces": faces,
            "instances": instances,
        }

    @classmethod
    def params(cls, group: str | None = None, search: str = "", show: bool = True) -> list[str]:
        """List parameters, to discover what can be set.

        ::

            City.params(group="roofs")
            City.params(search="seed")
        """
        needle = search.casefold()
        rows = [
            (param.group, name, param)
            for name, param in PARAMS.items()
            if (group is None or param.group == group)
            and (not needle or needle in name.casefold() or needle in param.label.casefold())
        ]
        rows.sort(key=lambda row: (row[0], row[1]))
        if show:
            width = max((len(name) for _, name, _ in rows), default=0)
            current = None
            for group_name, name, param in rows:
                if group_name != current:
                    current = group_name
                    print(f"\n[{group_name}]")
                span = ""
                if param.min is not None or param.max is not None:
                    span = f"  {param.min}..{param.max}"
                print(f"  {name:<{width}}  {param.kind:<10} = {param.default!r}{span}")
            print()
        return [name for _, name, _ in rows]

    @classmethod
    def groups(cls) -> list[str]:
        """Parameter group names."""
        return sorted({param.group for param in PARAMS.values()})

    def describe(self, group: str | None = None) -> None:
        """Print current values, marking anything changed from the default."""
        current = None
        for name, param in PARAMS.items():
            if group is not None and param.group != group:
                continue
            if param.group != current:
                current = param.group
                print(f"\n[{param.group}]")
            value = self.get(name)
            if hasattr(value, "name"):
                value = value.name
            default = param.default
            changed = "*" if value != default else " "
            print(f" {changed} {name:<32} {value!r}")
        print("\n  * = changed from default")

    def __repr__(self) -> str:
        mesh = self.mesh
        return (
            f"<City {self.object.name!r} blocks={len(mesh.polygons)} "
            f"floors={self.get('floors_min')}..{self.get('floors_max')} "
            f"street_width={self.get('street_width')}>"
        )

    # -- output ------------------------------------------------------------ #

    def _make_active(self) -> None:
        view_layer = bpy.context.view_layer
        for obj in list(bpy.context.selected_objects):
            obj.select_set(False)
        self.object.select_set(True)
        view_layer.objects.active = self.object

    def bake_to_mesh(self, name: str | None = None, *, realize: bool = True) -> bpy.types.Object:
        """Convert the generated city into a real mesh object.

        The original stays editable; a duplicate is converted.

        Args:
            name: Name for the new object.
            realize: Turn the instanced assets -- buildings, props, cars -- into
                real geometry. This is on by default because it is almost never
                what you want to skip: Blender's convert operator discards
                geometry-nodes instances, so ``realize=False`` yields the
                streets and pavements only. Realizing is expensive; a single
                block runs to millions of vertices and a 3x3 grid to tens of
                millions, so bake the smallest layout you can.

        Returns:
            The new mesh object.
        """
        source = self.object
        duplicate = source.copy()
        duplicate.data = source.data.copy()
        duplicate.name = name or f"{source.name}_mesh"
        (source.users_collection or (bpy.context.scene.collection,))[0].objects.link(duplicate)

        if realize:
            # The duplicate carries its own copy of the modifier properties, so
            # this does not disturb the original city.
            duplicate.modifiers[NODE_GROUP][PARAMS["realize_instances"].socket] = True
            duplicate.update_tag()
            bpy.context.view_layer.update()

        for obj in list(bpy.context.selected_objects):
            obj.select_set(False)
        duplicate.select_set(True)
        bpy.context.view_layer.objects.active = duplicate
        bpy.ops.object.convert(target="MESH")
        return duplicate

    def separate_buildings(self, name: str = "CityGen Buildings") -> "City":
        """Split buildings into their own object, for independent control.

        Streets stay on this city; the returned city drives only the buildings,
        from a frozen copy of the block footprints. Re-running this after layout
        changes needs a fresh split, since the footprints are baked in.

        Returns:
            A :class:`City` wrapping the new buildings object.
        """
        source = self.object
        source_mod = self.modifier

        # Emit footprints so the applied duplicate keeps the block plan.
        self.set(output_building_footprints=True)

        duplicate = source.copy()
        duplicate.data = source.data.copy()
        duplicate.name = name
        (source.users_collection or (bpy.context.scene.collection,))[0].objects.link(duplicate)

        for obj in list(bpy.context.selected_objects):
            obj.select_set(False)
        duplicate.select_set(True)
        bpy.context.view_layer.objects.active = duplicate
        bpy.ops.object.modifier_apply(modifier=duplicate.modifiers[NODE_GROUP].name)

        new_mod = duplicate.modifiers.new(name=NODE_GROUP, type="NODES")
        new_mod.node_group = source_mod.node_group
        for key in source_mod.keys():
            try:
                new_mod[key] = source_mod[key]
            except (TypeError, AttributeError):
                pass

        self.set(output_building_footprints=False, buildings_enabled=False)
        buildings = City(duplicate, load=False)
        buildings.set(output_building_footprints=False, buildings_only_mode=True)

        # Nudge the original so the viewport reflects the split immediately.
        source_mod.show_viewport = False
        bpy.context.view_layer.update()
        source_mod.show_viewport = True
        self.update()
        return buildings

    def bake_traffic(self, start: int | None = None, end: int | None = None) -> "City":
        """Bake the traffic simulation so cars can be scrubbed and rendered.

        Cars are driven by a simulation zone, which only advances when frames
        are played in order. Baking caches every frame, which is what makes
        rendering and scrubbing out of order correct.

        Args:
            start: First frame; defaults to the scene's current start.
            end: Last frame; defaults to the scene's current end.
        """
        scene = bpy.context.scene
        if start is not None:
            scene.frame_start = int(start)
        if end is not None:
            scene.frame_end = int(end)
        self._make_active()
        result = bpy.ops.object.simulation_nodes_cache_bake(selected=True)
        if "FINISHED" not in result:
            raise RuntimeError(
                f"baking traffic on {self.object.name!r} returned {set(result)}; "
                "check that traffic is enabled"
            )
        return self

    def clear_traffic_bake(self) -> "City":
        """Discard the baked simulation."""
        self._make_active()
        result = bpy.ops.object.simulation_nodes_cache_delete(selected=True)
        if "FINISHED" not in result:
            raise RuntimeError(f"clearing the traffic bake returned {set(result)}")
        return self

    def advance_to_frame(self, frame: int, *, start: int | None = None) -> "City":
        """Step the traffic simulation forward to ``frame`` without baking.

        A simulation zone only moves when frames are visited in order, so this
        walks frame by frame and evaluates each one. Calling
        ``scene.frame_set(120)`` on its own leaves the cars exactly where they
        were -- verified: the car positions do not budge.

        Use this for a one-off look at a later frame; use :meth:`bake_traffic`
        when frames will be visited out of order.
        """
        scene = bpy.context.scene
        first = int(start) if start is not None else scene.frame_start
        target = int(frame)
        if target < first:
            raise ValueError(f"frame {target} is before the start frame {first}")
        view_layer = bpy.context.view_layer
        for current in range(first, target + 1):
            scene.frame_set(current)
            view_layer.update()
        return self

    def save(self, path: str) -> str:
        """Save the whole .blend. Returns the absolute path written."""
        target = os.path.abspath(path)
        bpy.ops.wm.save_as_mainfile(filepath=target)
        return target

    def export(self, path: str, **options: Any) -> str:
        """Export the scene by file extension (``.glb``/``.gltf``, ``.obj``, ``.fbx``).

        Instanced assets are realised by the exporters, so files get large fast;
        consider :meth:`make_low_poly` or a smaller layout first.
        """
        target = os.path.abspath(path)
        extension = os.path.splitext(target)[1].casefold()
        self._make_active()
        if extension in (".glb", ".gltf"):
            if not hasattr(bpy.ops.export_scene, "gltf"):
                raise RuntimeError(
                    "the glTF exporter is not available; enable the 'io_scene_gltf2' add-on"
                )
            bpy.ops.export_scene.gltf(filepath=target, **options)
        elif extension == ".obj":
            bpy.ops.wm.obj_export(filepath=target, **options)
        elif extension == ".fbx":
            if not hasattr(bpy.ops.export_scene, "fbx"):
                raise RuntimeError(
                    "the FBX exporter is not available; enable the 'io_scene_fbx' add-on"
                )
            bpy.ops.export_scene.fbx(filepath=target, **options)
        else:
            raise ValueError(f"unsupported export format {extension!r}; use .glb, .gltf, .obj or .fbx")
        return target


def _call_predicate(function: Callable, index: int, position) -> Any:
    """Call a selection predicate as ``fn(index, position)`` or ``fn(position)``."""
    try:
        return function(index, position)
    except TypeError:
        return function(position)


# --------------------------------------------------------------------------- #
# Shared materials
#
# These live on the .blend's materials rather than the node group, so they apply
# to every city in the file.
# --------------------------------------------------------------------------- #


def windows(
    *,
    light_chance: float | None = None,
    emission: float | None = None,
    seed: float | None = None,
    room_seed: float | None = None,
    curtains: float | None = None,
    shutters: float | None = None,
    curtain_seed: float | None = None,
    hue_variation: float | None = None,
    hue: float | None = None,
) -> None:
    """Set up the interior parallax shaders seen through windows.

    Args:
        light_chance: 0-1 share of windows that are lit.
        emission: Brightness of lit rooms.
        curtains: 0-1, how far curtains are drawn.
        shutters: 0-1, how far roller shutters are closed.
        hue_variation: 0-1 spread of interior colour.
        hue: -1..1 hue shift.
        seed, room_seed, curtain_seed: Vary the random picks.

    ::

        windows(light_chance=0.8, emission=4.0, curtains=0.4)
    """
    values = {
        key: value
        for key, value in (
            ("light_chance", light_chance),
            ("emission", emission),
            ("seed", seed),
            ("room_seed", room_seed),
            ("curtains", curtains),
            ("shutters", shutters),
            ("curtain_seed", curtain_seed),
            ("hue_variation", hue_variation),
            ("hue", hue),
        )
        if value is not None
    }
    if not values:
        return

    missing = []
    for material_name in INTERIOR_SHADERS:
        material = bpy.data.materials.get(material_name)
        if material is None or material.node_tree is None:
            missing.append(material_name)
            continue
        node = material.node_tree.nodes.get("Group")
        if node is None:
            missing.append(material_name)
            continue
        for key, value in values.items():
            node.inputs[_INTERIOR_INPUTS[key]].default_value = float(value)
    if len(missing) == len(INTERIOR_SHADERS):
        raise RuntimeError("interior shaders not found; call load_assets() first")

    # Mirror onto the Scene properties too: when the add-on is registered its
    # frame-change handler pushes those into these same nodes, which would
    # otherwise revert whatever was set here on the next frame.
    scene = bpy.context.scene
    for key, value in values.items():
        prop = _INTERIOR_SCENE_PROPS[key]
        if hasattr(scene, prop):
            try:
                setattr(scene, prop, float(value))
            except (TypeError, ValueError):
                pass


def emission_strength(strength: float) -> None:
    """Scale every CityGen emission material -- signs, lamps and neon."""
    found = False
    for material_name in EMISSION_MATERIALS:
        material = bpy.data.materials.get(material_name)
        if material is None or material.node_tree is None:
            continue
        node = material.node_tree.nodes.get("Emission")
        if node is None:
            continue
        node.inputs["Strength"].default_value = float(strength)
        found = True
    if not found:
        raise RuntimeError("emission materials not found; call load_assets() first")

    scene = bpy.context.scene
    if hasattr(scene, "global_emission_strength"):
        try:
            scene.global_emission_strength = float(strength)
        except (TypeError, ValueError):
            pass


def _set_ramp(ramp, colors: Sequence[Any], interpolation: str | None = None) -> None:
    parsed = [_rgba(color) for color in colors]
    if not parsed:
        raise ValueError("need at least one colour")
    if interpolation is not None:
        ramp.interpolation = interpolation

    elements = ramp.elements
    while len(elements) > 1:
        elements.remove(elements[-1])
    elements[0].position = 0.0
    elements[0].color = parsed[0]
    # Even bands, so each colour is picked equally often.
    for index, color in enumerate(parsed[1:], start=1):
        element = elements.new(index / len(parsed))
        element.color = color


def _color_ramp_node(node_tree):
    for node in node_tree.nodes:
        if node.type == "VALTORGB":
            return node
    return None


def car_colors(*colors: Any) -> None:
    """Set the palette cars are randomly painted from.

    Accepts hex strings or RGB tuples::

        car_colors("#b3121b", "#1c2a5e", "#d9d9d9", "#101010")
    """
    palette = list(colors[0]) if len(colors) == 1 and isinstance(colors[0], (list, tuple)) else list(colors)
    material = bpy.data.materials.get("CityGen car material")
    node = _color_ramp_node(material.node_tree) if material and material.node_tree else None
    if node is None:
        raise RuntimeError("'CityGen car material' colour ramp not found; call load_assets() first")
    _set_ramp(node.color_ramp, palette, interpolation="CONSTANT")


def street_light_colors(*colors: Any) -> None:
    """Set the palette street lamps are randomly tinted from.

    ::

        street_light_colors("#ffd9a0", "#fff4e0")
    """
    palette = list(colors[0]) if len(colors) == 1 and isinstance(colors[0], (list, tuple)) else list(colors)
    node_tree = bpy.data.node_groups.get("street light color")
    node = _color_ramp_node(node_tree) if node_tree else None
    if node is None:
        raise RuntimeError("'street light color' colour ramp not found; call load_assets() first")
    _set_ramp(node.color_ramp, palette, interpolation="CONSTANT")


# --------------------------------------------------------------------------- #

if __name__ == "__main__":
    # A small end-to-end example: run with Blender's Python, or with `bpy`
    # installed, from this directory.
    city = City.grid(blocks=(4, 4), block_size=70, jitter=0.15, name="Demo_City")

    city.streets(width=18, lanes=3, parking_lane_chance=0.7, sidewalk_width=6)
    city.buildings(floors=(4, 28), seed=9)
    city.trees(spacing=9, scale=(0.7, 1.3), street_chance=0.7)
    city.roofs(density=0.8, scale=(0.5, 1.2))
    city.traffic(cars=80, speed=(0.3, 0.8), headlights=True)

    # Towers in the middle, a park corner, one empty lot.
    city.set_floors(lambda index, position: position.length < 80, floors=40)
    city.make_park(faces=[0, 1])
    city.delete_buildings(faces=[15])
    city.add_bus_lane(edges=range(4))

    city.night(street_lights=True, emission=2.5)
    city.windows(light_chance=0.75, emission=3.0, curtains=0.4)
    car_colors("#b3121b", "#1c2a5e", "#d9d9d9", "#101010", "#c9a227")

    print(city)
    for key, value in city.stats().items():
        print(f"  {key:<10} {value:>10,}")
