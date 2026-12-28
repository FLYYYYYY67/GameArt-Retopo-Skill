"""Geometry operations for static meshes in a disposable Blender scene."""

import math

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree


def boundary_count(bm):
    adjacent = {}
    for edge in bm.edges:
        if edge.is_boundary:
            for v in edge.verts:
                adjacent.setdefault(v, []).append(edge.other_vert(v))
    if any(len(neighbors) != 2 for neighbors in adjacent.values()):
        return None
    loops = 0
    while adjacent:
        loops += 1
        stack = [next(iter(adjacent))]
        while stack:
            stack.extend(adjacent.pop(stack.pop(), []))
    return loops


def intersections(mesh):
    # Exclude pairs sharing a vertex. Avoid unbounded overlap lists on dense sculpts.
    if len(mesh.loop_triangles) > 50000:
        return None
    tris = [t.vertices[:] for t in mesh.loop_triangles]
    bvh = BVHTree.FromPolygons(
        [v.co[:] for v in mesh.vertices], tris, all_triangles=True
    )
    return sum(i < j and set(tris[i]).isdisjoint(tris[j]) for i, j in bvh.overlap(bvh))


def topology(obj):
    mesh = obj.data
    mesh.calc_loop_triangles()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    try:
        if not mesh.loop_triangles or any(
            not math.isfinite(c) for v in bm.verts for c in v.co
        ):
            raise ValueError(f"Empty or invalid mesh: {obj.name}")
        # Count vertex-connected components, including isolated vertices.
        count = 0
        for v in bm.verts:
            if v.tag:
                continue
            count += 1
            v.tag = True
            stack = [v]
            while stack:
                a = stack.pop()
                for edge in a.link_edges:
                    b = edge.other_vert(a)
                    if not b.tag:
                        stack.append(b)
                        b.tag = True
        angles = [e.calc_face_angle() for e in bm.edges if e.is_manifold]
        flat = sum(a < math.radians(0.2) for a in angles)
        sharp = sum(a > math.radians(35) for a in angles)
        lengths = []
        for t in mesh.loop_triangles:
            a, b, c = (mesh.vertices[i].co for i in t.vertices)
            lengths.append(
                max(
                    (a - b).length_squared,
                    (b - c).length_squared,
                    (c - a).length_squared,
                )
                > 40 * t.area
            )
        return {
            "triangles": len(mesh.loop_triangles),
            "vertices": len(mesh.vertices),
            "quads": sum(len(f.verts) == 4 for f in bm.faces),
            "irregular_valence": sum(len(v.link_edges) != 4 for v in bm.verts)
            if all(len(f.verts) == 4 for f in bm.faces)
            else None,
            "ngons": sum(len(f.verts) > 4 for f in bm.faces),
            "components": count,
            "boundary_loops": boundary_count(bm),
            "intersection_pairs": intersections(mesh),
            "nonmanifold_vertices": sum(not v.is_manifold for v in bm.verts),
            "euler": len(bm.verts) - len(bm.edges) + len(bm.faces),
            "boundary_edges": sum(e.is_boundary for e in bm.edges),
            "loose_vertices": sum(not v.link_edges for v in bm.verts),
            "bad_edges": sum(
                not e.is_boundary and (not e.is_manifold or not e.is_contiguous)
                for e in bm.edges
            ),
            "zero_area": sum(t.area == 0 for t in mesh.loop_triangles),
            "thin_triangles": sum(lengths),
            "sharp_edges": sharp,
            "flat_fraction": flat / max(len(angles), 1),
            "dimensions": list(obj.dimensions),
            "uv": list(mesh.uv_layers.keys()),
        }
    finally:
        bm.free()


def world(obj):
    matrix = obj.matrix_world
    return [matrix @ v.co for v in obj.data.vertices]


def tree(obj):
    obj.data.calc_loop_triangles()
    return BVHTree.FromPolygons(
        world(obj), [t.vertices[:] for t in obj.data.loop_triangles], all_triangles=True
    )


def sample_errors(obj, target, limit=6000):
    mesh = obj.data
    mesh.calc_loop_triangles()
    matrix = obj.matrix_world
    errors = []
    worst = -1
    peak = None
    for index, seq in enumerate((mesh.vertices, mesh.loop_triangles)):
        for i in range(0, len(seq), max(1, math.ceil(len(seq) / limit))):
            item = seq[i]
            local = item.co if index == 0 else None
            if local is None:
                local = sum((mesh.vertices[k].co for k in item.vertices), Vector()) / 3
            point = matrix @ local
            value = target.find_nearest(point)[3]
            if value is None:
                raise ValueError("Cannot measure empty surface")
            if value > worst:
                peak, worst = list(point), value
            errors.append(value)
    return errors, peak


def distance(a, b):
    a_to_b, peak_a = sample_errors(a, tree(b))
    b_to_a, peak_b = sample_errors(b, tree(a))
    values = sorted(a_to_b + b_to_a)
    return {
        "max": values[-1],
        "peak_world": peak_a if max(a_to_b) >= max(b_to_a) else peak_b,
        "p95": values[math.ceil(0.95 * len(values)) - 1],
        "rms": math.sqrt(sum(x * x for x in values) / len(values)),
        "source_to_low": max(a_to_b),
        "low_to_source": max(b_to_a),
        "samples": len(values),
    }


def distribute(cap, sizes, weights, floors):
    """Capped weighted allocation with integer rounding and redistribution."""
    if sum(floors.values()) > cap:
        raise ValueError("Insufficient budget for locked parts and structural minima")
    remaining = min(cap, sum(sizes.values())) - sum(floors.values())
    result = floors.copy()
    while remaining:
        active = [k for k in sizes if result[k] < sizes[k]]
        total = sum(weights[k] for k in active)
        shares = {k: remaining * weights[k] / total for k in active}
        for k in active:
            take = min(remaining, sizes[k] - result[k], int(shares[k]))
            result[k] += take
            remaining -= take
        for k in sorted(active, key=lambda k: -(shares[k] % 1)):
            if not remaining:
                break
            if result[k] < sizes[k]:
                result[k] += 1
                remaining -= 1
    return result


def ring_layout(obj):
    """Trace complete, aligned quad strips around a local-Z loft or hollow sleeve."""
    mesh = obj.data
    if mesh.uv_layers or len(mesh.materials) > 1 or mesh.color_attributes:
        raise ValueError(
            f"{obj.name}: rings require untextured, single-material geometry without UVs or colors"
        )
    bm = bmesh.new()
    bm.from_mesh(mesh)
    try:
        bm.verts.ensure_lookup_table()
        tol = max((v.co - bm.verts[0].co).length for v in bm.verts) * 1e-6

        def level(edge):
            a, b = edge.verts
            return abs(a.co.z - b.co.z) <= tol

        if any(not e.is_manifold or not e.is_contiguous for e in bm.edges):
            raise ValueError("Rings require a closed, consistently wound mesh")
        start = next((e for e in bm.edges if not level(e)), None)
        if not start:
            raise ValueError("No axial edges")
        # Opposite edges of adjacent quads trace one circuit around the section.
        ends = list(start.verts)
        row = []
        edge, face = start, start.link_faces[0]
        while True:
            if len(face.verts) != 4 or edge in row:
                raise ValueError("Expected regular quad strips")
            row.append(edge)
            edge = next(e for e in face.edges if not any(v in e.verts for v in ends))
            face = next(f for f in edge.link_faces if f != face)
            if edge == start:
                break
            ends = list(edge.verts)
        n = len(row)
        if n < 4:
            raise ValueError("Too few spokes")
        a, b = (
            [next(v for v in e.verts if abs(v.co.z - z) <= tol) for e in row]
            for z in (start.verts[0].co.z, start.verts[1].co.z)
        )
        rings = [a, b]
        seen = set(a + b)

        def extend(prev, cur):
            following = []
            for i, v in enumerate(cur):
                neighbors = {e.other_vert(v) for e in v.link_edges}
                expected = {prev[i], cur[i - 1], cur[(i + 1) % n]}
                if not expected <= neighbors or len(neighbors) > 4:
                    raise ValueError("Irregular section")
                following.extend(neighbors - expected)
            if following and len(set(following)) != n:
                raise ValueError("Incomplete section")
            return following

        closed = False
        for _ in range(2):
            while True:
                nxt = extend(*rings[-2:])
                if not nxt:
                    break
                if nxt == rings[0]:
                    closed = True
                    break
                if seen.intersection(nxt):
                    raise ValueError("Twisted strips")
                rings.append(nxt)
                seen.update(nxt)
            if closed:
                break
            rings.reverse()
        expected = n * len(rings) if closed else n * (len(rings) - 1) + 2
        if len(seen) != len(bm.verts) or len(bm.faces) != expected:
            raise ValueError("Use one sleeve or capped loft per object")
        if not closed and sum(len(f.verts) == n for f in bm.faces) < 2:
            raise ValueError("Expected planar caps")
        for section in rings:
            center = sum((v.co for v in section), Vector()) / n
            radii = [(v.co - center).length for v in section]
            expected_edge = 2 * sum(radii) / n * math.sin(math.pi / n)
            if any(
                abs((v.co - section[i - 1].co).length - expected_edge)
                > expected_edge * 0.01
                for i, v in enumerate(section)
            ):
                raise ValueError("Uneven ring spacing")
            if (
                min(radii) <= tol
                or max(radii) > min(radii) * 1.01
                or any(abs(v.co.z - center.z) > tol for v in section)
            ):
                raise ValueError("Expected circular local XY sections")
        return [[v.index for v in section] for section in rings], closed
    except StopIteration as exc:
        raise ValueError("Unsupported ring layout") from exc
    finally:
        bm.free()


def rebuild(obj, layout, target):
    sections, closed = layout
    n = len(sections[0])
    steps = min(n, (target + (0 if closed else 4)) // (2 * len(sections)))
    if steps < 4:
        raise ValueError("Insufficient ring budget")
    coords = []
    for row in sections:
        points = [obj.data.vertices[i].co for i in row]
        center = sum(points, Vector()) / n
        radius = sum((p - center).length for p in points) / n
        first = points[0] - center
        phase = math.atan2(first.y, first.x)
        sign = 1 if first.cross(points[1] - center).z > 0 else -1
        for i in range(steps):
            angle = phase + sign * math.tau * i / steps
            coords.append(
                (
                    center.x + radius * math.cos(angle),
                    center.y + radius * math.sin(angle),
                    center.z,
                )
            )
    faces = []
    for j in range(len(sections) if closed else len(sections) - 1):
        for i in range(steps):
            a, b = j * steps + i, j * steps + (i + 1) % steps
            faces.append((a, b, (b + steps) % len(coords), (a + steps) % len(coords)))
    if not closed:
        faces.extend(
            [
                tuple(reversed(range(steps))),
                tuple(range(len(coords) - steps, len(coords))),
            ]
        )
    mesh = bpy.data.meshes.new(obj.name + "_sections")
    mesh.from_pydata(coords, [], faces)
    for mat in obj.data.materials:
        mesh.materials.append(mat)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bm.to_mesh(mesh)
    bm.free()
    obj.data = mesh


def focus_vertices(obj, zones):
    """Normalized world-aligned coordinates relative to the object's longest extent."""
    if not zones:
        return {}
    points = world(obj)
    lo = Vector(min(v[i] for v in points) for i in range(3))
    hi = Vector(max(v[i] for v in points) for i in range(3))
    center = (lo + hi) * 0.5
    span = max(hi - lo)
    keep = {}
    for x, y, z, r in zones:
        target = center + Vector((x, y, z)) * span
        group = {i: v for i, v in enumerate(points) if (v - target).length <= r * span}
        if not group:
            raise ValueError(f"Protection sphere {(x, y, z, r)} contains no vertices")
        keep.update(group)
    return keep


def check_focus(source, low, zones):
    locked = focus_vertices(source, zones)
    index = KDTree(len(low.data.vertices))
    for i, v in enumerate(world(low)):
        index.insert(v, i)
    index.balance()
    eps = max(1e-7, math.hypot(*source.dimensions) * 1e-5)
    missed = sum(index.find(v)[2] > eps for v in locked.values())
    return {"count": len(locked), "missing": missed}


def simplify(
    obj, target, planar, refine, feature_factor, zones, frozen=(), symmetry=None
):
    """Dissolve flat interiors first. Penalize collapses near creases and borders."""
    if planar:
        bm = bmesh.new()
        bm.from_mesh(obj.data)
        bmesh.ops.dissolve_limit(
            bm,
            angle_limit=math.radians(0.15),
            use_dissolve_boundaries=False,
            delimit={"NORMAL", "MATERIAL", "SEAM", "SHARP", "UV"},
            verts=list(bm.verts),
            edges=list(bm.edges),
        )
        bm.to_mesh(obj.data)
        bm.free()
    obj.data.calc_loop_triangles()
    count = len(obj.data.loop_triangles)
    if count <= target:
        return
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    keep = set()
    for e in bm.edges:
        if (
            not e.is_manifold
            or e.seam
            or e.calc_face_angle() > math.radians(35)
            or e.link_faces[0].material_index != e.link_faces[1].material_index
        ):
            keep.update(v.index for v in e.verts)
    bm.free()
    if refine:
        matrix = obj.matrix_world
        radius = math.hypot(*obj.dimensions) * 0.055
        peaks = [Vector(v) for v in refine]
        keep.update(
            v.index
            for v in obj.data.vertices
            if any((matrix @ v.co - p).length <= radius for p in peaks)
        )
    protected = set(focus_vertices(obj, zones)).union(frozen)
    if keep or protected:
        group = obj.vertex_groups.new(name="RetopoFeatures")
        group_name = group.name
        if keep:
            group.add(list(keep), 0.8, "REPLACE")
        if protected:
            group.add(list(protected), 1.0, "REPLACE")
    mod = obj.modifiers.new("Simplify", "DECIMATE")
    mod.ratio = target / count
    if symmetry:
        mod.use_symmetry = True
        mod.symmetry_axis = symmetry
    if keep or protected:
        mod.vertex_group = group.name
        mod.invert_vertex_group = True
        mod.vertex_group_factor = feature_factor
    bpy.context.view_layer.objects.active = obj
    bpy.ops.object.modifier_apply(modifier=mod.name)
    if (keep or protected) and group_name in obj.vertex_groups:
        obj.vertex_groups.remove(obj.vertex_groups[group_name])


def lock_matches(original, result):
    """Verify vertex order, world positions, polygon loops and UVs on readback."""
    a, b = original.data, result.data
    if (
        len(a.vertices) != len(b.vertices)
        or len(a.polygons) != len(b.polygons)
        or a.uv_layers.keys() != b.uv_layers.keys()
    ):
        return False
    tolerance = max(1e-7, math.hypot(*original.dimensions) * 1e-5)
    if any((p - q).length > tolerance for p, q in zip(world(original), world(result))):
        return False
    if any(p.vertices[:] != q.vertices[:] for p, q in zip(a.polygons, b.polygons)):
        return False
    return all(
        (p.uv - q.uv).length < 1e-6
        for u, v in zip(a.uv_layers, b.uv_layers)
        for p, q in zip(u.data, v.data)
    )


def recommend(obj, stats):
    if stats["quads"] and stats["quads"] + stats["ngons"] == len(obj.data.polygons):
        try:
            ring_layout(obj)
            return "rings"
        except ValueError:
            pass
    return "planar+collapse" if stats["flat_fraction"] > 0.15 else "collapse"
