"""Print the semantic details that are not part of generic RNA properties.

This is intended for human review alongside ``audit_blend.py``.  It keeps the
data in Blender's own socket ordering and reports color-ramp/curve definitions
that must be recreated explicitly in Python.
"""

from __future__ import annotations

import bpy
import sys


def value(socket):
    try:
        return socket.default_value[:]
    except (AttributeError, TypeError):
        try:
            return socket.default_value
        except AttributeError:
            return None


def socket_text(socket):
    links = []
    for link in socket.links:
        other_node = link.from_node if socket.is_output else link.to_node
        other_socket = link.from_socket if socket.is_output else link.to_socket
        links.append(f"{other_node.name}.{other_socket.name}[{other_socket.identifier}]")
    return (
        f"  {socket.name}[{socket.identifier}] {socket.bl_idname} "
        f"enabled={socket.enabled} default={value(socket)!r} links={links}"
    )


def print_tree(tree):
    print(f"\n=== {tree.name} ({tree.bl_idname}) ===")
    print("INTERFACE")
    for item in tree.interface.items_tree:
        if item.item_type == "SOCKET":
            print(
                f"  {item.in_out} {item.name}[{item.identifier}] {item.socket_type} "
                f"default={getattr(item, 'default_value', None)!r} "
                f"min={getattr(item, 'min_value', None)!r} max={getattr(item, 'max_value', None)!r}"
            )
    for node in tree.nodes:
        print(f"\nNODE {node.name!r}: {node.bl_idname}")
        for attribute in ("operation", "blend_type", "data_type", "noise_dimensions", "noise_type", "normalize", "domain", "interpolation", "projection", "projection_blend", "vector_type", "space", "invert", "clamp", "clamp_factor", "use_clamp", "distribution"):
            if hasattr(node, attribute):
                print(f"  {attribute}={getattr(node, attribute)!r}")
        if hasattr(node, "node_tree") and node.node_tree:
            print(f"  node_tree={node.node_tree.name!r}")
        if hasattr(node, "image") and node.image:
            print(f"  image={node.image.name!r} packed={node.image.packed_file is not None}")
        if hasattr(node, "color_ramp"):
            ramp = node.color_ramp
            print(f"  color_ramp interpolation={ramp.interpolation!r} hue_interpolation={ramp.hue_interpolation!r}")
            for element in ramp.elements:
                print(f"    element position={element.position:.9g} color={tuple(element.color)!r}")
        if hasattr(node, "mapping"):
            for curve_index, curve in enumerate(node.mapping.curves):
                points = [tuple(point.location) for point in curve.points]
                print(f"  curve[{curve_index}] extend={getattr(curve, 'extend', None)!r} points={points!r}")
        print(" INPUTS")
        for socket in node.inputs:
            print(socket_text(socket))
        print(" OUTPUTS")
        for socket in node.outputs:
            print(socket_text(socket))


def main():
    requested_trees = (
        sys.argv[sys.argv.index("--") + 1 :]
        if "--" in sys.argv
        else tuple(tree.name for tree in bpy.data.node_groups)
    )
    for tree_name in requested_trees:
        tree = bpy.data.node_groups.get(tree_name)
        if tree:
            print_tree(tree)
    terrain = bpy.data.objects.get("terrain")
    if terrain:
        print("\n=== SOURCE OBJECT EVALUATION ===")
        print(f"modifiers={[ (mod.name, mod.type, getattr(mod.node_group, 'name', None)) for mod in terrain.modifiers ]}")
        depsgraph = bpy.context.evaluated_depsgraph_get()
        evaluated = terrain.evaluated_get(depsgraph)
        mesh = evaluated.to_mesh()
        try:
            coords = [vertex.co[:] for vertex in mesh.vertices]
            print(f"evaluated vertices={len(mesh.vertices)} edges={len(mesh.edges)} polygons={len(mesh.polygons)}")
            if coords:
                print(f"bounds_min={tuple(min(c[i] for c in coords) for i in range(3))}")
                print(f"bounds_max={tuple(max(c[i] for c in coords) for i in range(3))}")
        finally:
            evaluated.to_mesh_clear()


if __name__ == "__main__":
    main()
