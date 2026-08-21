"""Headless smoke test for the standalone Cloud Generator reconstruction.

Run from the repository root:
    blender --background --factory-startup --python python_api/validate_cloud_generator.py
"""

from pathlib import Path
import sys

import bpy

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from python_api.cloud_generator import (  # noqa: E402
    CloudParameters,
    add_cloud_modifier,
)


def main() -> None:
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.mesh.primitive_monkey_add(location=(0.0, 0.0, 0.0))
    source = bpy.context.active_object
    source.name = "Cloud Source (Validation)"

    parameters = CloudParameters(
        density=3500.0,
        noise_displacement_scale=0.16,
        global_offset_strength=0.5899999737739563,
    )
    modifier = add_cloud_modifier(source, parameters)
    group = modifier.node_group

    assert group is not None
    assert len(group.nodes) == 20, f"Expected 20 nodes, found {len(group.nodes)}"
    assert len(group.links) == 25, f"Expected 25 links, found {len(group.links)}"
    assert group.nodes["Mesh to Volume"].bl_idname == "GeometryNodeMeshToVolume"
    assert group.nodes["Points to Volume"].bl_idname == "GeometryNodePointsToVolume"
    assert group.nodes["Set Material"].inputs["Material"].default_value is not None

    # The two original UI sockets were never linked; retain that characteristic.
    input_node = group.nodes["Group Input"]
    linked_outputs = {link.from_socket.name for link in group.links if link.from_node == input_node}
    assert "Legacy Density 2 (inactive)" not in linked_outputs
    assert "Legacy Scale 2 (inactive)" not in linked_outputs

    # Interface-id assignment is what makes the API robust to Socket_# changes.
    assert modifier[next(item.identifier for item in group.interface.items_tree
                         if item.item_type == "SOCKET" and item.name == "Density")] == 3500.0
    bpy.context.view_layer.update()
    # Force dependency-graph evaluation of the generated Geometry Nodes tree.
    # The final geometry set is a volume, so this mesh extraction is only a
    # smoke test for evaluation rather than a representation of that output.
    depsgraph = bpy.context.evaluated_depsgraph_get()
    evaluated = source.evaluated_get(depsgraph)
    evaluation_mesh = bpy.data.meshes.new_from_object(evaluated, depsgraph=depsgraph)
    assert evaluation_mesh is not None
    bpy.data.meshes.remove(evaluation_mesh)
    print(
        "PASS: created source-independent cloud system "
        f"({len(group.nodes)} nodes, {len(group.links)} links) on {source.name!r}."
    )


if __name__ == "__main__":
    main()
