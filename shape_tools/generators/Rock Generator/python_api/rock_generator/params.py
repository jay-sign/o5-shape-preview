"""Parameters for the rock generator, as plain dataclasses.

Two levels of knob exist, and the distinction matters:

``RockParams``
    The nine sockets ``Rock_GN`` actually exposes. Setting these is exactly
    what a user does in the modifier panel; nothing can go wrong.

``ScatterParams``
    ``Distribute Rocks`` exposes *only* Geometry — every interesting value
    (point density, how many rock variants to bake, the size range) is an
    interior socket. Those are addressed by node name and socket index, which
    is precise but tied to the tree's internal layout, so every application is
    checked and reported rather than assumed.

Defaults are the values the source .blend actually had on its objects, not the
tree's own socket defaults, so building with no arguments reproduces the file.
"""

from dataclasses import dataclass, field, asdict


@dataclass
class RockParams:
    """The exposed interface of the ``Rock_GN`` node group.

    seed
        Drives every Random Value in the tree. Note that the rock's per-element
        randomness keys off ``Island Count``, which is a single value, so this
        varies the rock as a whole rather than per-vertex.
    cut_distance_min, cut_radius, cut_subdivisions
        The "cut" stage: ico-spheres are Poisson-scattered over the input hull
        (spacing ``cut_distance_min``, size ``cut_radius``, both scaled by
        0.3 x the bounding-box diagonal) and every vertex is snapped to the
        nearest point on their union. This is what carves the concave facets.
        ``cut_subdivisions`` subdivides those spheres; the *input* is separately
        subdivided to level 5 regardless.
    slice_strength, slice_scale, voronoi_scale
        The "slice" stage: displacement along the normal by a Float Curve of a
        DISTANCE_TO_EDGE Voronoi, which produces the flat chipped faces.
    material
        Name of the material to assign. Must already exist.
    """

    seed: int = 6
    cut_distance_min: float = 1.2999999523162842
    cut_subdivisions: int = 1
    cut_radius: float = 2.7200000286102295
    slice_strength: float = 2.0
    slice_scale: tuple = (0.5, 0.5, 1.5)
    voronoi_scale: tuple = (0.5, 0.5, 1.0)
    material: str = "RockGen"

    # field name -> socket name on the Rock_GN interface
    SOCKETS = {
        "seed": "Seed",
        "cut_distance_min": "Cut Instance Distance Min",
        "cut_subdivisions": "Cut Instance Subdivisions",
        "cut_radius": "Cut Instance Radius",
        "slice_strength": "Slice Strength",
        "slice_scale": "Slice Scale",
        "voronoi_scale": "Voronoi Scale",
        "material": "Material",
    }

    def to_socket_values(self, materials=None):
        """Render as {socket name: value}, resolving the material by name."""
        out = {}
        for fname, sock in self.SOCKETS.items():
            val = getattr(self, fname)
            if fname == "material":
                if val is None:
                    continue
                if materials is not None:
                    val = materials.get(val)
                    if val is None:
                        continue
            elif isinstance(val, tuple):
                val = list(val)
            out[sock] = val
        return out

    def replace(self, **kw):
        d = asdict(self)
        d.update(kw)
        return RockParams(**d)


@dataclass
class ScatterParams:
    """Interior knobs of the ``Distribute Rocks`` node group.

    variants
        Repeat-zone iteration count: how many distinct rocks get baked into the
        instance library. Each iteration runs a whole ``Rock_GN`` evaluation, so
        this is the single biggest cost multiplier in the tree.
    point_distance_min / point_density / point_seed
        The Poisson-disk scatter. Actual density is further multiplied by the
        ``density_group`` weight, so ``point_density`` is an upper bound.
    ground_noise_scale / ground_displace
        Noise displacement applied to the ground before scattering.
    scale_min / scale_max
        Per-instance non-uniform scale range.
    tilt / spin
        Per-instance random rotation, in radians: tilt about X/Y, spin about Z.
    density_group
        Vertex group read (via a Named Attribute node) to modulate density.
        This is hand-painted data — see rock_generator.meshes.

    There is deliberately no ``point_density_factor`` field. That socket
    (Distribute Points on Faces input 5) is *linked*, from a muted MULTIPLY node
    that passes the ``density_group`` weight straight through, so Blender ignores
    any literal written to it. Exposing it would be a knob that silently does
    nothing; paint the vertex group instead.
    """

    variants: int = 32
    point_distance_min: float = 3.0
    point_density: float = 10.0
    point_seed: int = 23
    ground_noise_scale: float = 0.10000000149011612
    ground_displace: float = 2.0
    scale_min: tuple = (0.5, 0.5, 0.5)
    scale_max: tuple = (1.0, 1.0, 1.5)
    tilt: float = 0.5239999890327454
    spin: float = 6.28318977355957
    density_group: str = "Group"

    # field name -> (node name, input socket index)
    TARGETS = {
        "variants": ("Repeat Input", 0),
        "point_distance_min": ("Distribute Points on Faces", 2),
        "point_density": ("Distribute Points on Faces", 4),
        "point_seed": ("Distribute Points on Faces", 6),
        "ground_noise_scale": ("Noise Texture", 2),
        "ground_displace": ("Math.009", 1),
        "scale_min": ("Random Value.003", 0),
        "scale_max": ("Random Value.003", 1),
        "density_group": ("Named Attribute", 0),
    }

    # tilt and spin are symmetric ranges, so they drive two sockets each
    RANGE_TARGETS = {
        "tilt": ("Random Value", 2, 3),
        "spin": ("Random Value.001", 2, 3),
    }

    def replace(self, **kw):
        d = asdict(self)
        d.update(kw)
        return ScatterParams(**d)
