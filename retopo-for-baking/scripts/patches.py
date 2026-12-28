"""Build and validate concentric quad patches on a closed cage."""

from itertools import pairwise

import numpy as np
from mathutils.bvhtree import BVHTree
from topology import tree, world


def local(obj, points):
    mat = np.asarray(obj.matrix_world.inverted())
    return points @ mat[:3, :3].T + mat[:3, 3]


def cross_normals(points, faces):
    a, b, c = points[faces].transpose(1, 0, 2)
    return np.cross(b - a, c - a)


def quad_cosines(pts, faces):
    """Worst cosine of a quad corner normal with the mean face normal."""
    p = pts[faces]
    edges = np.roll(p, -1, axis=1) - p
    corners = np.cross(edges, np.roll(edges, -1, axis=1))
    face = corners.mean(axis=1)
    face /= np.maximum(np.linalg.norm(face, axis=1)[:, None], 1.0e-20)
    corners /= np.maximum(np.linalg.norm(corners, axis=2)[:, :, None], 1.0e-20)
    return (corners * face[:, None, :]).sum(axis=2).min(axis=1)


def quad_quality(obj):
    faces = np.array(
        [p.vertices[:] for p in obj.data.polygons if len(p.vertices) == 4], dtype=int
    )
    if not len(faces):
        return {"folded_quads": 0, "warped_quads": 0}
    cosine = quad_cosines(np.asarray(world(obj)), faces)
    return {
        "folded_quads": int((cosine <= 0).sum()),
        "warped_quads": int((cosine < 0.5).sum()),
    }


def grid_disk(count):
    # A rectangular grid in the centre avoids a fan vertex or a triangle cap.
    side = count // 2
    y = max(2, round(side * 0.34))
    x = side - y
    ids = np.arange((x + 1) * (y + 1)).reshape(y + 1, x + 1)
    ring = np.r_[ids[0, :-1], ids[:-1, -1], ids[-1, :0:-1], ids[:0:-1, 0]]
    quads = np.column_stack(
        [a.ravel() for a in (ids[:-1, :-1], ids[:-1, 1:], ids[1:, 1:], ids[1:, :-1])]
    )
    v, u = np.mgrid[-1 : 1 : complex(0, y + 1), -1 : 1 : complex(0, x + 1)]
    uv = np.column_stack(
        [(u * np.sqrt(1 - 0.5 * v * v)).ravel(), (v * np.sqrt(1 - 0.5 * u * u)).ravel()]
    )
    return uv, ring, quads


def project_surface(source, xz, origin, span):
    positions = np.insert(xz, 1, -1.0, axis=1) * span + origin
    hits = [source.ray_cast(p, (0, 1, 0))[0] for p in positions]
    if any(p is None for p in hits):
        return None
    return (np.array(hits) - origin) / span


def strip(a, b):
    return np.stack((a, np.roll(a, -1), np.roll(b, -1), b), axis=1)


def frontal_patch(
    points, faces, disk, source, origin, span, zone, extent, max_extra, steps
):
    """Replace a visible disk with nested quad strips and a grid cap.

    Work in the front projection. Test the winding of both diagonals,
    neighbouring faces and surface intersections before accepting a patch.
    """
    chosen, verts, loop = disk
    n = len(loop)
    if n < 10 or n > 44 or n % 2:
        return None
    uv, rim, quads = grid_disk(n)
    layers = min(steps, (max_extra + len(chosen) - len(quads)) // n)
    if layers < 3:
        return None
    axis = np.array(extent) * zone[3]
    midpoint = np.array(zone)[[0, 2]]
    raw = (points[loop][:, [0, 2]] - midpoint) / axis
    angles = np.arctan2(raw[:, 1], raw[:, 0])
    if abs(np.diff(np.unwrap(np.r_[angles, angles[0]])).sum() - np.pi * 2) > 0.01:
        return None
    radii = np.linalg.norm(raw, axis=1)
    if np.min(radii) < 0.30:
        return None
    r = np.median(radii)
    unit = raw / radii[:, None]
    centre = np.array([0.45, 0.32]) * r
    rim = np.roll(
        rim,
        min(range(n), key=lambda i: np.linalg.norm(np.roll(uv[rim], i, axis=0) - unit)),
    )
    # Interpolate between approximately evenly spaced polar angles and the centre.
    orientation = np.angle(
        np.mean((unit[:, 0] + 1j * unit[:, 1]) * np.exp(-2j * np.pi * np.arange(n) / n))
    )
    theta = np.arange(n) * np.pi * 2 / n + orientation
    ideal = np.column_stack([np.cos(theta), np.sin(theta)]) * r
    if np.max(np.linalg.norm(ideal - raw, axis=1)) > 1.04 * r:
        return None
    interior = sorted(verts.difference(loop))
    add = len(uv) + (layers - 1) * n - len(interior)
    if add <= 0:
        return None
    ids = np.r_[
        np.array(interior, dtype=int), np.arange(len(points), len(points) + add)
    ]
    strips = [np.array(loop)] + list(ids[len(uv) :].reshape(-1, n)) + [ids[rim]]
    fill = np.vstack([ids[quads]] + [strip(a, b) for a, b in pairwise(strips)])
    rest = np.delete(faces, chosen, axis=0)
    affected = rest[np.isin(rest, loop).any(axis=1)]
    test = np.vstack((affected[:, [0, 1, 2]], affected[:, [0, 2, 3]]))
    old = cross_normals(points, test)
    for smooth in (0.24, 0.46, 0.64, 0.78, 0.90):
        start = (1 - smooth) * raw + smooth * ideal
        contour = [uv * centre]
        for step in range(1, layers):
            t = step / layers
            a = 1 - (1 - t) ** 2.4
            edge = (1 - a) * start + a * ideal
            contour.append((1 - t) * edge + t * uv[rim] * centre)
        flat = np.vstack([start] + contour)
        xy = flat * axis + midpoint
        new_points = np.vstack((points, np.zeros((add, 3))))
        order = np.r_[loop, ids]
        new_points[order[:, None], [0, 2]] = xy
        if any(
            np.any(
                cross_normals(new_points, fill[:, tri])[:, 1]
                >= -(zone[3] ** 2) * 0.0004
            )
            for tri in ([0, 1, 2], [0, 2, 3], [0, 1, 3], [1, 2, 3])
        ):
            continue
        projected = project_surface(source, xy, origin, span)
        if projected is None or np.max(abs(projected[:, 1] - zone[1])) > zone[3] * 2.2:
            continue
        new_points[order] = projected
        new_points[loop, 1] = 0.6 * projected[:n, 1] + 0.4 * points[loop, 1]
        if np.any(
            (old * cross_normals(new_points, test)).sum(axis=1)
            < 0.08 * (old * old).sum(axis=1)
        ):
            continue
        new_faces = np.vstack((rest, fill))
        if not colliding(new_points, new_faces):
            return new_points, new_faces, [[int(i) for i in row] for row in strips]
    return None


def patch_loops(points, faces, zone, blocked):
    """Find a disk of faces with one ordered boundary enclosing the guide."""
    center = np.array(zone[:3])
    centroids = points[faces].mean(axis=1)
    dist = np.linalg.norm(centroids - center, axis=1)
    for radius in (1, 0.92, 0.85, 1.08, 0.76, 1.18, 0.66, 0.55, 0.47):
        chosen = np.flatnonzero(dist < radius * zone[3])
        if len(chosen) < 3:
            continue
        vertices = set(faces[chosen].ravel())
        if vertices & blocked:
            continue
        boundary = {}
        for face in faces[chosen]:
            for i, u in enumerate(face):
                v = face[(i + 1) % 4]
                if (v, u) in boundary:
                    del boundary[v, u]
                else:
                    boundary[u, v] = None
        links = dict(boundary.keys())
        # Euler characteristic one, plus one simple cycle.
        if (
            len(links) != len(boundary)
            or len(vertices) - len(chosen) - len(links) / 2 != 1
            or len(links) < 6
        ):
            continue
        loop = [next(iter(links))]
        while loop[-1] in links:
            loop.append(links.pop(loop[-1]))
        if not links and loop[0] == loop[-1]:
            yield chosen, vertices, loop[:-1]


def inset(points, faces, disk, source, origin, span):
    chosen, verts, ring = disk
    ids = np.array(sorted(verts))
    pts = points[ids]
    pivot = pts.mean(axis=0)
    inner = np.arange(len(points), len(points) + len(ring))
    remap = np.arange(len(points))
    remap[ring] = inner
    updated = faces.copy()
    updated[chosen] = remap[faces[chosen]]
    band = np.stack((ring, np.roll(ring, -1), np.roll(inner, -1), inner), axis=1)
    old_n = cross_normals(points, faces[chosen, :3])
    normals = np.zeros_like(points)
    np.add.at(normals, faces[chosen], old_n[:, None, :])
    normals /= np.maximum(np.linalg.norm(normals, axis=1)[:, None], 1.0e-20)
    # At reentrant corners a radial inset can cross the boundary. Move along
    # the inward edge bisector there, in the local tangent plane.
    perimeter = points[ring]
    edges = np.roll(perimeter, -1, axis=0) - perimeter
    lengths = np.linalg.norm(edges, axis=1)
    inward = np.cross(normals[ring], edges + np.roll(edges, 1, axis=0))
    inward /= np.maximum(np.linalg.norm(inward, axis=1)[:, None], 1.0e-20)
    width = np.minimum(lengths, np.roll(lengths, 1))[:, None]
    for radial, offset in ((0.24, 0), (0.12, 0.32), (0.04, 0.28)):
        candidate = np.vstack((points, perimeter))
        candidate[ids] = pts + (pivot - pts) * radial
        candidate[ring] += offset * width * inward
        surface = np.array(
            [source.find_nearest(v * span + origin)[0] for v in candidate[ids]]
        )
        candidate[ids] = 0.7 * candidate[ids] + 0.3 * (surface - origin) / span
        candidate[inner] = candidate[ring]
        candidate[ring] = perimeter
        new_n = cross_normals(candidate, updated[chosen, :3])
        if np.any((old_n * new_n).sum(axis=1) <= 0):
            continue
        # Both triangles along the chosen diagonal must face the patch normal.
        sides = normals[ring] + np.roll(normals[ring], -1, axis=0)
        if any(
            np.any((cross_normals(candidate, t) * sides).sum(axis=1) <= 0)
            for t in (band[:, :3], band[:, [0, 2, 3]])
        ):
            continue
        all_faces = np.vstack((updated, band))
        if not colliding(candidate, all_faces):
            return candidate, all_faces, inner
    return None


def insert_bands(obj, original, zones, bounds, cap, labels):
    """Try a frontal disk on portraits, then a surface-following inset."""
    import bpy

    origin, span = bounds
    points = (np.asarray(world(obj)) - origin) / span
    faces = np.array([p.vertices[:] for p in obj.data.polygons], dtype=int)
    blocked = set()
    bands = []
    source = tree(original)
    # Eyes and lips need longer horizontal loops. Reserve a fair share per region.
    order = sorted(
        range(len(zones)), key=lambda i: bool(labels and labels[i] == "nose")
    )
    for position, index in enumerate(order):
        zone = zones[index]
        result = None
        if labels:
            extra = (cap // 2 - len(faces)) // (len(zones) - position)
            extent = {"mouth": (1.33, 0.73), "nose": (0.83, 0.78)}.get(
                labels[index], (1.14, 0.90)
            )
            relative = (points - zone[:3]) / [extent[0], 2.1, extent[1]] + zone[:3]
            for disk in patch_loops(relative, faces, zone, blocked):
                result = frontal_patch(
                    points, faces, disk, source, origin, span, zone, extent, extra, 6
                )
                if result:
                    old_count = len(points)
                    points, faces, loops = result
                    blocked.update(disk[1])
                    blocked.update(range(old_count, len(points)))
                    bands.append(
                        {"guide": index, "kind": "frontal_grid", "loops": loops}
                    )
                    break
        if result:
            continue
        for disk in patch_loops(points, faces, zone, blocked):
            _, verts, ring = disk
            if 2 * (len(faces) + len(ring)) > cap:
                continue
            result = inset(points, faces, disk, source, origin, span)
            if result is None:
                continue
            points, faces, inner = result
            blocked.update(verts)
            blocked.update(inner)
            bands.append(
                {
                    "guide": index,
                    "kind": "inset",
                    "loops": [[int(i) for i in ring], inner.tolist()],
                }
            )
            break
    if bands:
        old = obj.data
        obj.data = bpy.data.meshes.new("GuidedQuads")
        obj.data.from_pydata(
            local(obj, points * span + origin).tolist(), [], faces.tolist()
        )
        obj.data.update()
        if not old.users:
            bpy.data.meshes.remove(old)
    return bands


def colliding(points, polygons):
    """Return vertices of intersecting non-adjacent polygons, for local rollback."""
    faces = polygons.tolist()
    bvh = BVHTree.FromPolygons(
        points.tolist(), faces, all_triangles=polygons.shape[1] == 3
    )
    bad = set()
    for a, b in bvh.overlap(bvh):
        if a < b and set(faces[a]).isdisjoint(faces[b]):
            bad.update(faces[a])
            bad.update(faces[b])
    return bad


def bands_verified(obj, bands):
    """Check the ordered strip, including the wrap-around face, after export."""

    def ordered(ids):
        start = ids.index(min(ids))
        return tuple(ids[start:] + ids[:start])

    faces = {ordered(f.vertices[:]) for f in obj.data.polygons if len(f.vertices) == 4}
    seen = set()
    for band in bands:
        loops = band["loops"]
        if len(loops) < 2 or len(loops[0]) < 4:
            return False
        for ring in loops:
            if (
                len(ring) != len(loops[0])
                or len(set(ring)) != len(ring)
                or seen.intersection(ring)
            ):
                return False
            seen.update(ring)
        for a, b in pairwise(loops):
            for j in range(len(a)):
                if ordered([a[j - 1], a[j], b[j], b[j - 1]]) not in faces:
                    return False
    return bool(bands)
