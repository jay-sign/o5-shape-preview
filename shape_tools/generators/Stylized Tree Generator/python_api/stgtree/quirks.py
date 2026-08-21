"""
Things the original graph does that look like mistakes, and are reproduced anyway.

Reverse-engineering a hand-built graph turns up behaviour no one would design on
purpose.  The rebuild replays it faithfully -- that is the point -- but a caller
reading :mod:`stgtree.params` deserves to know why some parameters do less than
their names promise.  Nothing here is a bug in this package; every entry was read
off the source file and, where the effect is observable, checked against it.

Import-safe: no :mod:`bpy`.

    >>> from stgtree import quirks
    >>> print(quirks.report())
"""
from __future__ import annotations

from dataclasses import dataclass, field

__all__ = ["Quirk", "DANGLING_SEED_NODES", "QUIRKS", "UNREPRODUCIBLE",
           "affects_random_generator", "report"]


@dataclass(frozen=True)
class Quirk:
    #: Short handle.
    key: str
    #: Where in the file it lives.
    where: str
    #: What the graph does.
    what: str
    #: What it means for someone driving the parameters.
    consequence: str
    #: Parameter keys (as in :meth:`~stgtree.params.ParamSet.flat`) affected.
    params: tuple[str, ...] = ()


# --------------------------------------------------------------------------------------
# the dangling seed nodes
# --------------------------------------------------------------------------------------

#: Three ``ShaderNodeMath`` nodes that compute ``Random Generator + <section> Seed``
#: and are wired to nothing.  Each sits in the frame whose displacement or scatter
#: it was evidently meant to drive, next to the identical-looking node that *is*
#: connected in the other frames.  The section's own Seed reaches the noise
#: directly instead, so the master seed never gets added in.
DANGLING_SEED_NODES: dict[str, dict[str, str]] = {
    "Math.020": {
        "tree": "Stylized Tree Generator GN",
        "frame": "MAIN BRANCHES",
        "computes": "Random Generator + Branches Seed",
        "used_instead": "Input_15 (branches.seed) feeds Displace Curve's Seed alone",
    },
    "Math.036": {
        "tree": "Stylized Tree Generator GN",
        "frame": "SECONDARY BRANCHES",
        "computes": "Random Generator + Secondary Branches Seed",
        "used_instead": "Input_24 (secondary_branches.seed) feeds Displace Curve alone",
    },
    "Math.042": {
        "tree": "Stylized Tree Generator GN / Stylized Tree Block GN",
        "frame": "LEAVES / Outer Leaves",
        "computes": "Random Generator + Leaves Seed",
        "used_instead": "Input_39 (leaves.seed) feeds Distribute Points on Faces alone",
    },
}

#: What ``random_generator`` actually reaches, given the above.
RANDOM_GENERATOR_REACHES: tuple[str, ...] = (
    "trunk.disp_seed        -> Displace Curve XY (trunk silhouette)",
    "branches.seed          -> which trunk points sprout, and their yaw/pitch jitter",
    "secondary_branches.seed-> which branch points sprout, yaw/pitch, and scale jitter",
    "leaves.seed            -> Distribute Points on Faces for the cover leaves",
)

#: What it does not reach.
RANDOM_GENERATOR_MISSES: tuple[str, ...] = (
    "main branch displacement  (Math.020 dangling)",
    "secondary branch displacement  (Math.036 dangling)",
    "outer leaf distribution  (Math.042 dangling)",
)


def affects_random_generator(param_key: str) -> bool:
    """
    True when changing ``random_generator`` re-rolls the randomness *param_key*
    seeds.  ``False`` for the three sections the dangling nodes orphaned.
    """
    return param_key in {"trunk.disp_seed", "branches.seed",
                         "secondary_branches.seed", "leaves.seed"}


# --------------------------------------------------------------------------------------
# the rest
# --------------------------------------------------------------------------------------

QUIRKS: tuple[Quirk, ...] = (
    Quirk(
        key="dangling_seeds",
        where="Stylized Tree Generator GN, three Math nodes",
        what="Math.020 / Math.036 / Math.042 add Random Generator to a section seed "
             "and feed nothing.",
        consequence="Changing random_generator alone re-rolls the trunk, the branch "
                    "layout and the cover leaves, but leaves branch and twig "
                    "displacement and the outer leaves exactly where they were. To "
                    "get a fully different tree, change branches.seed, "
                    "secondary_branches.seed and leaves.seed too.",
        params=("random_generator", "branches.seed", "secondary_branches.seed",
                "leaves.seed"),
    ),
    Quirk(
        key="branches_density_is_candidates",
        where="MAIN BRANCHES frame",
        what="Density is the trunk's Resample Curve count, then a Random Value "
             "boolean with probability 0.6 culls points, and Endpoint Selection "
             "arithmetic removes the bottom start_from fraction and the top 5%.",
        consequence="You get roughly 0.6 * density * (0.95 - start_from) branches, "
                    "not density branches. At the default 20 that is about 8.",
        params=("branches.density", "branches.start_from"),
    ),
    Quirk(
        key="secondary_density_uncalled",
        where="SECONDARY BRANCHES frame",
        what="The same pattern, but Random Value.005 has probability 1.",
        consequence="Every candidate point above start_from sprouts a twig, so "
                    "secondary_branches.density behaves much more literally than "
                    "branches.density. Raising it is the fast way to a dense tree.",
        params=("secondary_branches.density",),
    ),
    Quirk(
        key="cast_shadows_deletes",
        where="LEAVES BLOCKS / Shadows sub-frame",
        what="A Switch picks noShadows or opaqueShadows, then Material Selection "
             "finds the noShadows faces and Delete Geometry removes them.",
        consequence="cast_shadows=False does not make the hull invisible to light -- "
                    "it deletes the hull copy outright. The parameter is really "
                    "'keep the shadow caster'. Every shipped tree preset turns it "
                    "off; the canonical demo object turns it on.",
        params=("leaves_blocks.cast_shadows",),
    ),
    Quirk(
        key="display_blocks_default_off",
        where="Switch.001 on Display Blocks",
        what="False routes the canopy hull only into the normal samplers; True also "
             "joins it into the visible output, tagged leavesBlock=1.",
        consequence="The interface default is False, which reads like 'debug view', "
                    "but 7 of the 9 tree presets set it True: the hull is what stops "
                    "you seeing through the canopy between leaf cards. Starting from "
                    "TreeParams() rather than a preset gives a noticeably thinner "
                    "tree.",
        params=("leaves_blocks.display_blocks",),
    ),
    Quirk(
        key="disp_scale_divided_by_height",
        where="TRUNK frame, Displace Curve XY",
        what="Noise Scale is trunk.disp_scale / trunk.height.",
        consequence="The silhouette keeps its character when you scale the tree up, "
                    "which is desirable -- but it means disp_scale is not a "
                    "wavelength in metres and the same value reads differently on a "
                    "1.5 m bush and a 9.5 m birch.",
        params=("trunk.disp_scale", "trunk.height"),
    ),
    Quirk(
        key="leaf_translate_seed_zero",
        where="LEAVES / Cover Leaves, Translate Instances",
        what="Leaf cards are pushed 0.05-0.15 along their local Z with a hardcoded "
             "seed of 0, as is the 0.8-1.2 block scale jitter (Random Value.006).",
        consequence="Two trees with different seeds get the same per-index push and "
                    "the same tip-sphere jitter. Invisible in practice, but it is "
                    "why no seed makes those two effects change.",
    ),
    Quirk(
        key="fake_normals",
        where="the last four nodes before Group Output",
        what="Three vector attributes -- LeavesNormals_GN, LeavesNormalsSmooth_GN, "
             "LeavesNormalsSphere_GN -- are baked onto points by sampling the canopy "
             "hull, an island-simplified hull, and a squashed UV sphere around the "
             "bounding box.",
        consequence="The leaf shaders read these instead of the real normals, so flat "
                    "cards light as one soft volume. They are baked in object space "
                    "and pre-rotated by the object's own rotation, which is why "
                    "rotating an object with the generator *applied* needs the "
                    "separate Object Rotation to Normals modifier.",
    ),
    Quirk(
        key="scatter_stg_unused",
        where="Scatter STG",
        what="A complete 29-node scatterer with a full interface that no object in "
             "the file uses, and whose Join Geometry is fed the same reroute twice.",
        consequence="Shipped but never wired up. Rebuilt for completeness; treat it "
                    "as a bonus tool rather than part of the tree pipeline.",
    ),
)


# --------------------------------------------------------------------------------------
# fidelity
# --------------------------------------------------------------------------------------

@dataclass(frozen=True)
class Gap:
    """Something the rebuild cannot reproduce exactly."""
    key: str
    what: str
    why: str
    impact: str
    workaround: str = ""


#: Read this before trusting the rebuild for anything exacting.
UNREPRODUCIBLE: tuple[Gap, ...] = (
    Gap(
        key="socket_identifiers",
        what="Interface socket identifiers. The source has Input_2, Input_53, "
             "Socket_0; a rebuilt group has Socket_0, Socket_1, Socket_2 in the same "
             "order.",
        why="NodeTreeInterface.new_socket() assigns the identifier and "
            "NodeTreeInterfaceSocket.identifier is read-only. Blender 4.2 produced "
            "Input_NN from the pre-4.0 socket collections; no current API can ask "
            "for a specific identifier.",
        impact="Cosmetic for anyone using this package -- order, names, types, "
               "defaults, ranges and behaviour are identical. It only bites if you "
               "point an *existing* .blend's modifier at a rebuilt group: that "
               "modifier's stored Input_NN values no longer resolve.",
        workaround="stgtree.nodegroups.translate() rekeys source identifiers to live "
                   "ones by interface position, which is verified exact for all 278 "
                   "interface items. The generator does this for you.",
    ),
    Gap(
        key="duplicate_multi_input_link",
        what="Scatter STG has two link slots (multi_input_sort_id 1 and 2) from the "
             "same Reroute output into the same Join Geometry multi-input socket. "
             "The rebuild produces one, so 39 of 40 links.",
        why="NodeLinks.new() identifies a link by its endpoint pair, so asking for "
            "the same pair twice is a no-op. There is no API for a second slot.",
        impact="Confined to Scatter STG, which no object in the file uses. If the "
               "duplicate has any effect it is that the scattered geometry is joined "
               "in twice.",
    ),
    Gap(
        key="repaired_link",
        what="Blender 5.0 reports 'Repairing invalid state in node link from "
             "Group Input.031:Input_60 to Clamp:Value' when it opens the source file.",
        why="A 4.2-era link that the 5.0 validator normalises on load. The rebuild "
            "starts from the repaired state, so the rebuilt graph is the one 5.0 "
            "considers valid -- arguably more correct, but not byte-identical to 4.2.",
        impact="None observed.",
    ),
    Gap(
        key="baked_asset",
        what="STG_presetTreeBlock.001 is a canopy with the generator already applied "
             "-- 5060 verts carrying the baked normal attributes.",
        why="Its parameters are gone; applying a modifier discards them. Nothing in "
            "the file records what they were.",
        impact="It cannot be offered as a preset, only as mesh data. It ships in the "
               "IR as geometry and is listed in stgtree.presets.BAKED_ASSETS.",
        workaround="Approximate it with BlockParams and Object Rotation to Normals.",
    ),
    Gap(
        key="float_noise",
        what="Exact vertex positions across Blender versions.",
        why="Every position comes from Blender's own Noise Texture, Random Value and "
            "Distribute Points on Faces implementations, evaluated by the same "
            "compiled code in both cases -- so on one version they agree, to the "
            "limit described in evaluation_order below. Across versions Blender "
            "reserves the right to change a hash or a distribution.",
        impact="Same Blender version: identical. Different version: the tree has the "
               "same character, different detail. This is true of the original file "
               "too, not something the rebuild introduces.",
    ),
    Gap(
        key="evaluation_order",
        what="A guarantee that one preset's floats depend only on its parameters. "
             "STG_presetBirch.001 evaluates to different vertex positions depending on "
             "what else Blender is evaluating at the same time. Measured in the "
             "*original file*, no rebuild involved: alone in a depsgraph update it is "
             "900851070c5ea513, stable over 6 forced re-evaluations; evaluated in one "
             "update together with the other 11 presets it is de4ac95212e47f60; "
             "re-tagged alone while the other 11 sit cached it is usually "
             "900851070c5ea513 but came out 24e94dfc34d8b58e once in 6. The three "
             "differ by 2.146e-06 across 178 of its 6100 verts, all leaf cards on "
             "leaves03. The other 11 presets give one hash under every one of those "
             "conditions.",
        why="Float addition is not associative and Blender splits geometry-node work "
            "across worker threads, so the order operands accumulate in depends on how "
            "much other work is in flight. Nothing about the graph is involved: the "
            "parameters, the modifier stack and the canopy hull feeding the leaves are "
            "identical, and the hull is bit-identical between source and rebuild "
            "(Delete Geometry.002: 1054/2276/1226, delta 0). Birch happens to sit near "
            "a rounding boundary in Distribute Points on Faces "
            "(distribute_method='RANDOM'), so a different accumulation order moves "
            "those 178 points by one ULP.",
        impact="The rebuild tracks this rather than being defeated by it: measured "
               "under both conditions, the rebuilt Birch gives 900851070c5ea513 alone "
               "and de4ac95212e47f60 batched -- the source's own two hashes, exactly. "
               "So all 12 presets are bit-identical alone and bit-identical batched. "
               "What is not reproducible is the *guarantee*: 'bit for bit' is only "
               "meaningful between evaluations made under the same conditions, and one "
               "preset can shift by 2.1e-06 between conditions on either side.",
        workaround="validate_against_source.py samples both sides identically -- each "
                   "object alone, --repeat times, then all of them in one update -- and "
                   "compares alone with alone and batched with batched. A preset also "
                   "passes on any outcome the original itself produced.",
    ),
    Gap(
        key="ui_only_state",
        what="Editor state: which node was active, view offsets and zoom, the asset "
             "browser catalogue entries and preview thumbnails.",
        why="Not part of the node graph. blendkit records node location, size, "
            "colour, frame parenting, mute and hide -- everything that affects "
            "reading or evaluating the graph -- but not the window it was read in.",
        impact="The rebuilt groups look laid out exactly as the author left them; "
               "they simply are not registered as browsable assets.",
    ),
)


def report() -> str:
    """A printable summary of both lists."""
    out = ["QUIRKS -- faithful reproductions of odd behaviour", ""]
    for q in QUIRKS:
        out.append(f"  {q.key}")
        out.append(f"    where: {q.where}")
        out.append(f"    what:  {q.what}")
        out.append(f"    means: {q.consequence}")
        if q.params:
            out.append(f"    params: {', '.join(q.params)}")
        out.append("")
    out += ["", "NOT REPRODUCIBLE EXACTLY", ""]
    for g in UNREPRODUCIBLE:
        out.append(f"  {g.key}")
        out.append(f"    what:   {g.what}")
        out.append(f"    why:    {g.why}")
        out.append(f"    impact: {g.impact}")
        if g.workaround:
            out.append(f"    fix:    {g.workaround}")
        out.append("")
    return "\n".join(out)
