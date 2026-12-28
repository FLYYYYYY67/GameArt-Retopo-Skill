"""Preconditions and readback tests for regional edits and local-axis symmetry."""

import math

from mathutils.kdtree import KDTree
from topology import focus_vertices, tree, world


def indexed(points):
    lookup = KDTree(len(points))
    for i, p in enumerate(points):
        lookup.insert(p, i)
    lookup.balance()
    return lookup


def exterior(obj, zones):
    """Freeze faces that touch the exterior, including their inside seam vertices."""
    inside = set(focus_vertices(obj, zones))
    outside = set(range(len(obj.data.vertices))) - inside
    adjacent = [f for f in obj.data.polygons if any(i in outside for i in f.vertices)]
    frozen = outside.copy()
    for face in adjacent:
        frozen.update(face.vertices)
    if not adjacent or len(frozen) == len(obj.data.vertices):
        raise ValueError("--local requires both an editable interior and an exterior")
    return outside, adjacent, frozen


def exterior_check(source, low, zones):
    """Match oriented faces and UV corners independently of FBX vertex numbering."""
    outside, faces, frozen = exterior(source, zones)
    a, b = source.data, low.data
    result = {
        "checked_faces": len(faces),
        "checked_vertices": len(frozen),
        "uv_layers": list(a.uv_layers.keys()),
        "verified": False,
    }
    if a.uv_layers.keys() != b.uv_layers.keys():
        return result
    pts = world(source)
    lookup = indexed(world(low))
    eps = max(1e-7, math.hypot(*source.dimensions) * 1.0e-5)
    remap = {}
    for i in frozen:
        _, j, dist = lookup.find(pts[i])
        if dist > eps:
            return result
        remap[i] = j
    # Ambiguous coincident vertices cannot serve as proof of an unchanged seam.
    if len(set(remap.values())) != len(remap):
        return result
    locked = {remap[i] for i in outside}
    current = {}
    for f in b.polygons:
        if any(i in locked for i in f.vertices):
            current[frozenset(f.vertices)] = f
    if len(current) != len(faces):
        return result
    for f in faces:
        ids = [remap[i] for i in f.vertices]
        other = current.pop(frozenset(ids), None)
        if other is None or f.material_index != other.material_index:
            return result
        order = list(other.vertices)
        start = order.index(ids[0])
        if ids != order[start:] + order[:start]:
            return result
        for u, v in zip(a.uv_layers, b.uv_layers):
            for k in range(len(ids)):
                original = u.data[f.loop_start + k].uv
                actual = v.data[other.loop_start + (start + k) % len(ids)].uv
                if (original - actual).length > 1.0e-6:
                    return result
    result["verified"] = True
    return result


def cycle(ids):
    start = ids.index(min(ids))
    return tuple(ids[start:] + ids[:start])


def symmetry_check(obj, axis):
    """Verify reflection through the local origin, including reversed face winding."""
    points = [v.co.copy() for v in obj.data.vertices]
    lookup = indexed(points)
    dim = "XYZ".index(axis)
    span = max(max(p[k] for p in points) - min(p[k] for p in points) for k in range(3))
    eps = span * 1.0e-5
    mapping = []
    worst = 0
    for p in points:
        p[dim] *= -1
        _, j, dist = lookup.find(p)
        mapping.append(j)
        worst = max(dist, worst)
    reciprocal = all(mapping[j] == i for i, j in enumerate(mapping))
    faces = {cycle(list(f.vertices)) for f in obj.data.polygons}
    missing = sum(cycle([mapping[i] for i in reversed(f)]) not in faces for f in faces)
    return {
        "axis": axis,
        "tolerance_local": eps,
        "max_offset_local": worst,
        "reciprocal": reciprocal,
        "unmatched_faces": missing,
        "verified": reciprocal and worst <= eps and not missing,
    }


def guide_error(source, low, zones):
    """Source vertices inside the union, measured against the low surface."""
    target = tree(low)
    errors = sorted(
        target.find_nearest(v)[3] for v in focus_vertices(source, zones).values()
    )
    return {
        "samples": len(errors),
        "p95": errors[math.ceil(0.95 * len(errors)) - 1],
        "max": errors[-1],
    }


def restore_exterior(source, obj, zones):
    """Dissolve only the diagonals that Blender inserted inside frozen polygons."""
    import bmesh

    _, faces, frozen = exterior(source, zones)
    pts = world(source)
    lookup = indexed(world(obj))
    eps = max(1.0e-7, math.hypot(*source.dimensions) * 1.0e-5)
    remap = {}
    for i in frozen:
        _, j, dist = lookup.find(pts[i])
        if dist > eps or j in remap:
            return
        remap[j] = i
    # Adjacent polygon corners must keep all the original boundary edges.
    incident = {}
    for f in faces:
        if len(f.vertices) < 4:
            continue
        for v in f.vertices:
            incident.setdefault(v, set()).add(f.index)
    source_edges = {tuple(sorted(e.vertices)) for e in source.data.edges}
    bm = bmesh.new()
    try:
        bm.from_mesh(obj.data)
        remove = []
        for edge in bm.edges:
            if not edge.is_manifold:
                continue
            a, b = (remap.get(v.index) for v in edge.verts)
            if (
                a not in incident
                or b not in incident
                or tuple(sorted((a, b))) in source_edges
            ):
                continue
            if incident[a].intersection(incident[b]):
                remove.append(edge)
        if remove:
            bmesh.ops.dissolve_edges(
                bm, edges=remove, use_verts=False, use_face_split=False
            )
            bm.to_mesh(obj.data)
            obj.data.update()
    finally:
        bm.free()


def rebuild_symmetry(obj, axis, flip):
    """Retry only on preverified symmetric inputs, bisecting a copy at local zero."""
    import bpy

    k = "XYZ".index(axis)
    xyz = [i == k for i in range(3)]
    mod = obj.modifiers.new("Rebuild symmetric half", "MIRROR")
    mod.use_axis = xyz
    mod.use_bisect_axis = xyz
    mod.use_bisect_flip_axis = [flip and value for value in xyz]
    span = max(v.co[k] for v in obj.data.vertices) - min(
        v.co[k] for v in obj.data.vertices
    )
    mod.merge_threshold = span * 1.0e-5
    mod.bisect_threshold = span * 1.0e-5
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
