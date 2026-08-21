"""Attach and drive Geometry Nodes modifiers by socket *name*.

A rebuilt tree does not keep the original file's interface identifiers: Blender
assigns fresh ones (``Socket_0``, ``Socket_1``, ...) in creation order, and the
modifier stores its inputs keyed by exactly those identifiers. Hardcoding an
identifier lifted from the source .blend therefore breaks the moment the
interface is rebuilt — sometimes silently, by writing a float into the socket
that now happens to own that key.

So this module resolves names to identifiers against the *live* tree, every
time, and never trusts a stored identifier.
"""


def input_identifiers(tree):
    """Map exposed input socket name -> identifier, for the live tree."""
    out = {}
    for item in tree.interface.items_tree:
        if item.item_type != "SOCKET" or item.in_out != "INPUT":
            continue
        out[item.name] = item.identifier
    return out


def add_nodes_modifier(ob, tree, values=None, name=None):
    """Add a Geometry Nodes modifier running `tree`, with `values` by name.

    `values` is keyed by the socket's UI name ("Slice Strength"), not by its
    identifier. Unknown names are returned rather than raised, so a caller can
    report drift instead of dying on a renamed socket.
    """
    md = ob.modifiers.new(name or tree.name, "NODES")
    md.node_group = tree
    unknown = set_modifier_inputs(md, tree, values or {})
    return md, unknown


def set_modifier_inputs(md, tree, values):
    """Write `values` (keyed by socket name) onto an existing NODES modifier."""
    ids = input_identifiers(tree)
    unknown = []
    for key, val in values.items():
        ident = ids.get(key)
        if ident is None:
            unknown.append(key)
            continue
        try:
            md[ident] = val
        except Exception:
            # Vector/colour sockets need element-wise assignment when the
            # stored IDProperty is a fixed-length array.
            try:
                for i, comp in enumerate(val):
                    md[ident][i] = comp
            except Exception:
                unknown.append(key)
                continue
        # A socket driven by an attribute ignores its literal value; make sure
        # we are not silently fighting a leftover attribute binding.
        flag = f"{ident}_use_attribute"
        if flag in md:
            try:
                md[flag] = 0
            except Exception:
                pass
    return unknown


def find_node(tree, name):
    """Look up a node by name, tolerating Blender's numeric suffixing."""
    node = tree.nodes.get(name)
    if node is not None:
        return node
    for n in tree.nodes:
        if n.name.split(".")[0] == name.split(".")[0] and n.name == name:
            return n
    return None


def set_node_input(tree, node_name, index, value, report=None):
    """Override one unexposed socket inside a tree.

    Needed because a tree can hide a genuinely useful knob: ``Distribute
    Rocks`` exposes nothing but Geometry, yet its point density, variant count
    and rock size all live on interior sockets. Addressing them by (node name,
    socket index) is exact but brittle by nature, so misses are reported.
    """
    node = find_node(tree, node_name)
    if node is None:
        if report is not None:
            report.append(f"no node {node_name!r} in {tree.name!r}")
        return False
    if index >= len(node.inputs):
        if report is not None:
            report.append(
                f"{tree.name!r}.{node_name!r} has {len(node.inputs)} inputs, "
                f"wanted index {index}")
        return False
    sock = node.inputs[index]
    if sock.is_linked:
        if report is not None:
            report.append(
                f"{tree.name!r}.{node_name!r}[{index}] is linked; "
                f"literal value would be ignored")
        return False
    try:
        sock.default_value = value
    except Exception as exc:
        if report is not None:
            report.append(f"{tree.name!r}.{node_name!r}[{index}]: {exc}")
        return False
    return True
