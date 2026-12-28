"""Guided quad density and bounded, bidirectional fitting in world space."""

import numpy as np
from guides import normalized
from mathutils.bvhtree import BVHTree
from patches import (
    colliding,
    cross_normals,
    insert_bands,
    local,
    quad_cosines,
    quad_quality,
)
from topology import tree, world


def warp(points, zones, strength, inverse=False):
    """Invertible radial stretch. For strength < 8 the radial derivative stays positive."""
    for zone in reversed(zones) if inverse else zones:
        delta = points - zone[:3]
        r = np.linalg.norm(delta, axis=1)[:, None]
        width = zone[3] * 1.4

        def gain(d, width=width):
            return 1 + strength / (1 + (d / width) ** 2)

        if inverse:
            lo = np.zeros_like(r)
            hi = r.copy()
            for _ in range(26):
                mid = (lo + hi) / 2
                below = mid * gain(mid) < r
                lo = np.where(below, mid, lo)
                hi = np.where(below, hi, mid)
            points = zone[:3] + delta / gain(hi)
        else:
            points = zone[:3] + delta * gain(r)
    return points


def set_coords(obj, points):
    obj.data.vertices.foreach_set("co", np.asarray(points, dtype="f").ravel())
    obj.data.update()


def stretch(obj, zones, strength):
    pts, center, span = normalized(obj)
    set_coords(obj, warp(pts, zones, strength))
    return center, span


def unstretch(obj, original, zones, strength, bounds):
    center, span = bounds
    coords = (
        warp(np.array([v.co for v in obj.data.vertices]), zones, strength, True) * span
        + center
    )
    high = tree(original)
    target = np.array([high.find_nearest(x)[0] for x in coords])
    # Full projection can bridge opposite sides of a thin ridge. Back off
    # only where a collision occurred, leaving the rest close to the sculpt.
    weights = np.full((len(coords), 1), 0.85)
    for _ in range(5):
        projected = coords + (target - coords) * weights
        set_coords(obj, local(obj, projected))
        bad = colliding(projected, triangles(obj))
        if not bad:
            break
        weights[list(bad)] *= 0.4


def triangles(obj):
    obj.data.calc_loop_triangles()
    return np.array([t.vertices[:] for t in obj.data.loop_triangles], dtype=int)


def safe_step(points, faces, step):
    # Shorten moves that would reverse or collapse an incident triangle.
    normals = cross_normals(points, faces)
    minimum = (normals * normals).sum(axis=1) * 0.24
    for _ in range(6):
        moved = cross_normals(points + step, faces)
        bad = (normals * moved).sum(axis=1) < minimum
        if not bad.any():
            return points + step
        step[np.unique(faces[bad])] *= 0.5
    return points


def fair_step(pts, quads, edges, valence, polish):
    # Pull the two diagonal midpoints toward each other on warped faces.
    # Concentrate smoothing at the offending corners to retain ridges elsewhere.
    weight = np.clip((0.54 - quad_cosines(pts, quads)) * 1.30, 0, 0.72)
    p = pts[quads]
    delta = p.mean(axis=1)[:, None, :] - 0.5 * (p + np.roll(p, 2, axis=1))
    step = np.zeros_like(pts)
    np.add.at(step, quads, delta * weight[:, None, None])
    counts = np.bincount(quads.ravel(), weights=weight.repeat(4), minlength=len(pts))
    step /= np.maximum(counts, 1.0)[:, None]
    accum = np.zeros_like(pts)
    np.add.at(accum, edges, pts[edges[:, ::-1]])
    average = accum / np.maximum(valence, 1)
    step += (average - pts) * (
        0.13 * np.minimum(counts, 0.8)[:, None] + (0 if polish else 0.055)
    )
    return step


def fit(original, obj, steps=7):
    """Reverse samples pull the cage into missed ridges. Forward samples limit drift."""
    if steps:
        source = tree(original)
        sample = world(original)
        sample = sample[:: max(1, (len(sample) + 39999) // 40000)]
        reference = np.array(sample)
    faces = triangles(obj)
    pts = np.array(world(obj))
    edges = np.array([e.vertices[:] for e in obj.data.edges])
    lengths = np.linalg.norm(pts[edges[:, 0]] - pts[edges[:, 1]], axis=1)
    radius = np.full(len(pts), np.inf)
    np.minimum.at(radius, edges.ravel(), lengths.repeat(2))
    quads = np.array([p.vertices[:] for p in obj.data.polygons], dtype=int)
    valence = np.bincount(edges.ravel(), minlength=len(pts))[:, None]
    for iteration in range(steps + 12):
        if iteration < steps:
            low = BVHTree.FromPolygons(pts.tolist(), faces.tolist(), all_triangles=True)
            contacts = [low.find_nearest(q) for q in sample]
            hit = np.array([item[0] for item in contacts])
            ids = faces[[item[2] for item in contacts]]
            # Barycentric weights for each closest point, including edge and corner contacts.
            a, b, c = pts[ids].transpose(1, 0, 2)
            normal = np.cross(b - a, c - a)
            normal /= np.maximum((normal * normal).sum(axis=1)[:, None], 1.0e-40)
            u = (np.cross(b - hit, c - hit) * normal).sum(axis=1)
            v = (np.cross(c - hit, a - hit) * normal).sum(axis=1)
            w = np.clip(np.stack((u, v, 1 - u - v), axis=1), 0, 1)
            difference = reference - hit
            accum = np.zeros_like(pts)
            np.add.at(accum, ids, w[:, :, None] * difference[:, None, :])
            masses = np.bincount(ids.ravel(), weights=w.ravel(), minlength=len(pts))
            reverse = accum / np.maximum(0.5, masses[:, None])
            forward = np.array([source.find_nearest(p)[0] for p in pts]) - pts
            step = 1.07 * reverse + 0.32 * forward
            step += fair_step(pts, quads, edges, valence, False)
        else:
            if iteration >= steps + 4 and np.min(quad_cosines(pts, quads)) > 0.02:
                break
            step = fair_step(pts, quads, edges, valence, True)
        step *= np.minimum(1, 0.26 * radius / (np.linalg.norm(step, axis=1) + 1.0e-20))[
            :, None
        ]
        for trial in range(5):
            candidate = safe_step(pts, faces, step)
            set_coords(obj, local(obj, candidate))
            actual = triangles(obj)
            bad = colliding(candidate, actual)
            if not bad:
                pts, faces = candidate, actual
                break
            step[list(bad)] *= 0.4 if trial < 3 else 0
    set_coords(obj, local(obj, pts))


class RemeshFailure(RuntimeError):
    """An individual solver run failed and can be retried on a fresh copy."""


def quadriflow(original, obj, target, seed, zones, strength, labels):
    """Optional density warp, quad remesh, strip insertion and projection."""
    import bpy

    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()
    if zones:
        bounds = stretch(obj, zones, strength)
        # Leave space for perimeter faces, never grow a strip beyond the cap.
        reserve = min(
            target // 5, int((1.75 if labels else 0.8) * len(zones) * np.sqrt(target))
        )
        count = max(6, (target - reserve) // 2)
    else:
        count = target // 2
    try:
        result = bpy.ops.object.quadriflow_remesh(
            use_mesh_symmetry=False,
            target_faces=count,
            seed=seed,
            preserve_attributes=False,
        )
    except RuntimeError as exc:
        raise RemeshFailure(str(exc)) from exc
    if (
        "FINISHED" not in result
        or not obj.data.polygons
        or any(len(f.vertices) != 4 for f in obj.data.polygons)
    ):
        raise RemeshFailure("QuadriFlow failed to produce an all-quad mesh")
    obj.data.materials.clear()
    obj.vertex_groups.clear()
    if not zones:
        # Clean up locally folded corners without pulling toward feature guides.
        folds = quad_quality(obj)["folded_quads"]
        if folds and len(obj.data.polygons) <= 25000:
            fit(original, obj, steps=0)
        return {"folded_before_repair": folds}
    if len(obj.data.polygons) > 25000:
        raise RemeshFailure("Guided fitting requires at most 50,000 output triangles")
    unstretch(obj, original, zones, strength, bounds)
    bands = insert_bands(obj, original, zones, bounds, target, labels)
    fit(original, obj)
    for item in bands:
        i = item["guide"]
        item["label"] = labels[i] if labels else f"guide_{i + 1:02d}"
        for layer, loop in enumerate(item["loops"], 1):
            group = obj.vertex_groups.new(name=f"Band_{item['label']}_{layer:02d}")
            group.add(loop, 1.0, "REPLACE")
    return {"bands": bands, "base_quad_target": count}
