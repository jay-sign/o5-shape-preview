"""
The generator's parameters, as readable Python.

The original node groups expose their inputs as ``Input_2``, ``Input_13``,
``Socket_0`` ... and the human labels are *not* unique: ``Width`` names three
different sockets, ``Density`` three, ``Seed`` three, and ``Length``,
``Size``, ``Start From``, ``Angle Offset``, ``Resolution Width`` and
``Disp. Strength`` two each.  The file predates Blender's interface panels, so
the author separated sections with unnamed String sockets whose default value is
the section title ('TRUNK', 'BRANCHES', ...).

Reading those headers back gives every socket an unambiguous dotted key --
``trunk.width`` vs ``branches.width`` -- and that is what this module exposes:
one dataclass per section, nested in :class:`TreeParams` or
:class:`BlockParams`.  :meth:`TreeParams.to_overrides` converts back to the
``Input_NN`` form a Geometry Nodes modifier wants.

    >>> p = TreeParams()
    >>> p.trunk.height = 9.5
    >>> p.to_overrides()["Input_2"]
    9.5

Defaults below are the node groups' own interface defaults;
:func:`check_defaults` asserts that against the baked schema.
"""
from __future__ import annotations

import dataclasses
from dataclasses import dataclass, field, fields
from typing import Any, ClassVar, Iterator

from . import data_io

# --------------------------------------------------------------------------------------
# plumbing
# --------------------------------------------------------------------------------------

_COERCE = {
    "NodeSocketFloat": float,
    "NodeSocketFloatFactor": float,
    "NodeSocketFloatDistance": float,
    "NodeSocketFloatAngle": float,
    "NodeSocketInt": int,
    "NodeSocketBool": bool,
    "NodeSocketVector": tuple,
    "NodeSocketString": str,
}


def _plain(value: Any) -> Any:
    """
    Unwrap the IR's portable ID reference form.

    The extracted data stores datablock links as
    ``{"__id__": "materials", "name": "leaves03"}``; this API deals in plain
    names and lets the generator resolve them, so squash them on the way in.
    """
    if isinstance(value, dict) and "__id__" in value:
        return value.get("name")
    return value


class ParamGroup:
    """A section of the interface.  Subclasses set :attr:`SECTION`."""

    SECTION: ClassVar[str] = ""

    def items(self) -> Iterator[tuple[str, Any]]:
        for f in fields(self):  # type: ignore[arg-type]
            yield f"{self.SECTION}.{f.name}", getattr(self, f.name)

    def replace(self, **kwargs) -> "ParamGroup":
        return dataclasses.replace(self, **kwargs)  # type: ignore[type-var]


class ParamSet:
    """
    A whole parameter set for one generator node group.

    Subclasses set :attr:`TREE` to the node group name.  Fields whose value is a
    :class:`ParamGroup` are sections; everything else is a top-level (unsectioned)
    input.
    """

    TREE: ClassVar[str] = ""

    # -- flat view ---------------------------------------------------------------
    def flat(self) -> dict[str, Any]:
        """``{'trunk.height': 9.5, 'random_generator': 0, ...}``"""
        out: dict[str, Any] = {}
        for f in fields(self):  # type: ignore[arg-type]
            v = getattr(self, f.name)
            if isinstance(v, ParamGroup):
                out.update(dict(v.items()))
            else:
                out[f.name] = v
        return out

    def to_overrides(self) -> dict[str, Any]:
        """
        ``{'Input_2': 9.5, ...}`` -- keyed by socket identifier, values coerced to
        the socket's type.  Material inputs come back as plain names; resolving
        those to datablocks is the generator's job.
        """
        by_key = data_io.schema_by_key(self.TREE)
        out: dict[str, Any] = {}
        for key, value in self.flat().items():
            f = by_key.get(key)
            if f is None:
                raise KeyError(f"{type(self).__name__}: {key!r} is not a socket of "
                               f"{self.TREE!r}")
            value = _plain(value)
            if value is None:
                continue
            fn = _COERCE.get(f["socket_type"])
            out[f["identifier"]] = fn(value) if fn else value
        return out

    # -- construction ------------------------------------------------------------
    @classmethod
    def from_flat(cls, mapping: dict[str, Any], *, strict: bool = True):
        """Build from dotted keys, as produced by :meth:`flat`."""
        groups: dict[str, dict[str, Any]] = {}
        top: dict[str, Any] = {}
        for key, value in mapping.items():
            value = _plain(value)
            if "." in key:
                sec, name = key.split(".", 1)
                groups.setdefault(sec, {})[name] = value
            else:
                top[key] = value

        inst = cls()  # type: ignore[call-arg]
        section_of = {f.name for f in fields(cls)}  # type: ignore[arg-type]
        unknown_sections = set(groups) - {
            getattr(getattr(inst, n), "SECTION", None) for n in section_of}
        if unknown_sections and strict:
            raise KeyError(f"{cls.__name__}: unknown section(s) "
                           f"{sorted(unknown_sections)}")
        for name in section_of:
            cur = getattr(inst, name)
            if not isinstance(cur, ParamGroup) or cur.SECTION not in groups:
                continue
            supplied = groups[cur.SECTION]
            unknown = set(supplied) - {g.name for g in fields(cur)}
            if unknown and strict:
                raise KeyError(f"{cls.__name__}.{name}: unknown {sorted(unknown)}")
            setattr(inst, name, dataclasses.replace(
                cur, **{k: v for k, v in supplied.items() if k not in unknown}))
        for key, value in top.items():
            if hasattr(inst, key):
                setattr(inst, key, value)
            elif strict:
                raise KeyError(f"{cls.__name__}: unknown parameter {key!r}")
        return inst

    def with_(self, **dotted: Any):
        """
        A copy with dotted keys overridden::

            params.with_(**{"trunk.height": 9.5, "leaves.density": 40})

        Bare names are accepted when unambiguous across sections, so
        ``with_(height=9.5)`` works but ``with_(width=2)`` raises.
        """
        flat = self.flat()
        for key, value in dotted.items():
            if key in flat:
                flat[key] = value
                continue
            matches = [k for k in flat if k.rsplit(".", 1)[-1] == key]
            if len(matches) == 1:
                flat[matches[0]] = value
            elif not matches:
                raise KeyError(f"{type(self).__name__}: unknown parameter {key!r}")
            else:
                raise KeyError(f"{type(self).__name__}: {key!r} is ambiguous, "
                               f"say one of {sorted(matches)}")
        return type(self).from_flat(flat)

    # -- validation --------------------------------------------------------------
    def out_of_range(self) -> list[str]:
        """
        Parameters outside the range the original UI enforced.

        Nothing clamps these -- Blender itself only clamps in the UI, and a
        modifier set from Python happily takes out-of-range values -- so this is
        advisory.  Going outside is often how the interesting shapes happen.
        """
        by_key = data_io.schema_by_key(self.TREE)
        bad = []
        for key, value in self.flat().items():
            f = by_key.get(key)
            if f is None or not isinstance(value, (int, float)) or isinstance(value, bool):
                continue
            lo, hi = f.get("min"), f.get("max")
            if lo is not None and value < lo - 1e-9:
                bad.append(f"{key}={value} < min {lo}")
            if hi is not None and value > hi + 1e-9:
                bad.append(f"{key}={value} > max {hi}")
        return bad


# --------------------------------------------------------------------------------------
# Stylized Tree Generator GN -- 36 parameters in 6 sections
# --------------------------------------------------------------------------------------

@dataclass
class Trunk(ParamGroup):
    """The single curve everything else hangs off."""
    SECTION: ClassVar[str] = "trunk"

    #: Length of the generating Curve Line, before displacement, in metres.
    height: float = 5.0
    #: Radius multiplier at the base; tapers to 0.1x at the tip.
    width: float = 3.0
    #: Resample count along the trunk -- also the number of branch candidates.
    resolution_height: int = 20
    #: Profile segments around the trunk.
    resolution_width: int = 8
    #: How far the noise pushes the trunk sideways.
    disp_strength: float = 3.0
    #: Noise wavelength; divided by height inside the graph, so the silhouette
    #: keeps its character as the tree gets taller.
    disp_scale: float = 2.5
    disp_seed: float = 0.0
    #: Radial flare at the foot of the trunk (a root buttress).
    base_scale: float = 0.3
    #: How far up the flare reaches.
    base_position: float = 0.6


@dataclass
class Branches(ParamGroup):
    """Primary branches, instanced on resampled trunk points."""
    SECTION: ClassVar[str] = "branches"

    #: Trunk resample count -- candidate positions, not the branch count.  Only
    #: ~60% survive the Random Value cull, and the top 5% are excluded.
    density: int = 20
    #: Fraction of trunk height below which no branches grow.
    start_from: float = 0.3
    length: float = 2.0
    #: Scales the trunk-derived radius.
    width: float = 0.6
    resolution_length: int = 10
    resolution_width: int = 4
    disp_strength: float = 2.0
    #: Added to the pitch, so negative droops and positive lifts.
    angle_offset: float = 0.0
    #: Selection/rotation seed.  Note it is *also* the displacement seed, and the
    #: master Random Generator does not reach that displacement -- see
    #: :data:`stgtree.quirks.DANGLING_SEED_NODES`.
    seed: int = 0


@dataclass
class SecondaryBranches(ParamGroup):
    """Twigs on the primary branches.  Nothing is culled here."""
    SECTION: ClassVar[str] = "secondary_branches"

    density: int = 6
    start_from: float = 0.3
    length: float = 1.0
    angle_offset: float = 0.0
    seed: int = 0


@dataclass
class LeafBlocks(ParamGroup):
    """
    The canopy hull: icospheres on every branch tip, remeshed into one surface.

    This is the load-bearing idea of the whole asset.  Leaf cards are scattered
    on this hull, and all three fake-normal fields are sampled from it.
    """
    SECTION: ClassVar[str] = "leaves_blocks"

    #: Add the hull itself to the output as visible geometry, tagged
    #: ``leavesBlock=1``.  Every shipped tree preset turns this *on*: the hull
    #: fills the gaps between leaf cards so you cannot see through the canopy.
    display_blocks: bool = False
    #: Off *deletes* the separate shadow-casting copy of the hull; on keeps it
    #: with the ``opaqueShadows`` material.  Every tree preset ships it off.
    cast_shadows: bool = True
    #: Icosphere radius at the tips, before the height profile scales it.
    size: float = 0.8
    #: Squashes the hull horizontally; 1.0 is round.
    width: float = 1.0
    #: Volume grid resolution for the remesh.  The one parameter that really
    #: costs time.
    resolution: int = 20


@dataclass
class Leaves(ParamGroup):
    """Textured cards scattered over the hull."""
    SECTION: ClassVar[str] = "leaves"

    #: Points per square metre of hull surface.
    density: float = 10.0
    size: float = 2.0
    seed: int = 0
    #: A second, sparser pass of cards standing perpendicular to the surface,
    #: which breaks up the silhouette.
    add_outer_leaves: bool = True
    outer_offset: float = 2.5


@dataclass
class TreeParams(ParamSet):
    """Every input of ``Stylized Tree Generator GN``."""
    TREE: ClassVar[str] = data_io.TREE_GROUP

    #: Master seed.  Feeds trunk displacement, branch selection and rotation,
    #: secondary selection/rotation/scale, and cover-leaf scatter -- but three
    #: disconnected Math nodes mean it does *not* reach branch displacement,
    #: secondary displacement, or the outer-leaf scatter.
    random_generator: int = 0
    leaves_material: str = "leaves01"
    trunk_material: str = "tree_stylizedBark01"

    trunk: Trunk = field(default_factory=Trunk)
    branches: Branches = field(default_factory=Branches)
    secondary_branches: SecondaryBranches = field(default_factory=SecondaryBranches)
    leaves_blocks: LeafBlocks = field(default_factory=LeafBlocks)
    leaves: Leaves = field(default_factory=Leaves)


# --------------------------------------------------------------------------------------
# Stylized Tree Block GN -- the bush/canopy-chunk variant, no trunk or branches
# --------------------------------------------------------------------------------------

@dataclass
class LeafBlock(ParamGroup):
    """The hull, built from the object's own base mesh instead of branch tips."""
    SECTION: ClassVar[str] = "leaves_block"

    display_blocks: bool = False
    cast_shadows: bool = True
    #: Subdivides the incoming base mesh before displacing it.
    subdivisions: int = 0
    scale: float = 1.0
    disp_strength: float = 1.0
    disp_scale: float = 2.0
    disp_seed: float = 0.0


@dataclass
class BlockLeaves(ParamGroup):
    """As :class:`Leaves`, plus a separate density for the outer pass."""
    SECTION: ClassVar[str] = "leaves"

    #: Menu Switch index selecting one of ten leaf texture variants.
    material: int = 1
    density: float = 25.0
    size: float = 1.2
    seed: int = 0
    add_outer_leaves: bool = True
    outer_density: float = 1.0
    outer_offset: float = 2.5


@dataclass
class BlockParams(ParamSet):
    """Every input of ``Stylized Tree Block GN`` (bushes, canopy chunks)."""
    TREE: ClassVar[str] = data_io.BLOCK_GROUP

    random_generator: int = 0
    leaves_material: str = "leaves01"
    leaves_block: LeafBlock = field(default_factory=LeafBlock)
    leaves: BlockLeaves = field(default_factory=BlockLeaves)


# --------------------------------------------------------------------------------------
# the two standalone helper assets
# --------------------------------------------------------------------------------------

@dataclass
class WindParams(ParamSet):
    """``Add Wind Leaves`` -- animates leaf cards; needs a scene frame to change."""
    TREE: ClassVar[str] = data_io.WIND_GROUP

    wind_scale: float = 2.5
    wind_speed: float = 1.0
    big_wind_multiplier: float = 1.0
    small_wind_multiplier: float = 1.0


@dataclass
class ScatterParams(ParamSet):
    """``Scatter STG`` -- distributes finished trees over a surface."""
    TREE: ClassVar[str] = data_io.SCATTER_GROUP

    assets_collection: Any = None
    display_base_mesh: bool = True
    base_material: Any = None
    density: float = 10.0
    distance_min: float = 2.0
    density_mask: float = 0.0
    scatter_seed: int = 0
    rotation_random: float = 1.0
    scale_random: float = 1.0
    assets_seed: int = 0


# --------------------------------------------------------------------------------------

PARAM_SETS: dict[str, type[ParamSet]] = {
    data_io.TREE_GROUP: TreeParams,
    data_io.BLOCK_GROUP: BlockParams,
    data_io.WIND_GROUP: WindParams,
    data_io.SCATTER_GROUP: ScatterParams,
}


def check_defaults() -> list[str]:
    """
    Compare the dataclass defaults above against the baked interface defaults.

    Returns a list of mismatches; empty means the hand-written API agrees with
    the file it was extracted from.  Used by the test suite.
    """
    problems = []
    for tree, cls in PARAM_SETS.items():
        try:
            by_key = data_io.schema_by_key(tree)
        except KeyError:
            continue
        mine = cls().flat()  # type: ignore[call-arg]
        for key, f in by_key.items():
            if key not in mine:
                problems.append(f"{tree}: {key} missing from {cls.__name__}")
                continue
            want, got = f.get("default"), mine[key]
            if isinstance(want, dict):            # an ID reference
                want = want.get("name")
            if isinstance(want, list):
                want = tuple(want)
                got = tuple(got) if got is not None else got
            if isinstance(want, float) or isinstance(got, float):
                if want is None or got is None:
                    if want != got:
                        problems.append(f"{tree}: {key} default {got!r} != {want!r}")
                elif abs(float(want) - float(got)) > 1e-6:
                    problems.append(f"{tree}: {key} default {got!r} != {want!r}")
            elif want != got:
                problems.append(f"{tree}: {key} default {got!r} != {want!r}")
        for key in mine:
            if key not in by_key:
                problems.append(f"{tree}: {cls.__name__}.{key} is not a socket")
    return problems
