"""Optional self-contained local review with real FBX edges and verified guides."""

import base64
import json
import math
import struct
from pathlib import Path

import numpy as np
from constraints import indexed
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from topology import focus_vertices, world

TEMPLATES = Path(__file__).resolve().parents[1] / "templates"


def highlights(source, obj, part, zones):
    """Mark only recovered original positions and loops present on readback."""
    loops = set()
    if part.get("bands_verified"):
        for band in part["bands"]:
            for ring in band["loops"]:
                for i, a in enumerate(ring):
                    loops.add(tuple(sorted((ring[i - 1], a))))
    kept = set()
    if zones and "protected" in part:
        search = indexed(world(obj))
        eps = max(1.0e-7, math.hypot(*source.dimensions) * 1.0e-5)
        for point in focus_vertices(source, zones).values():
            _, index, dist = search.find(point)
            if dist <= eps:
                kept.add(index)
    return loops, kept


def ambient(points, normals, tris):
    """Cosine-weighted ambient visibility, bounded for dense meshes."""
    samples = min(64, 1_500_000 // len(points))
    values = np.ones(len(points), dtype="<f4")
    if samples < 4:
        return values
    rays = []
    for i in range(samples):
        angle = 2.39996323 * i
        z = math.sqrt((i + 0.5) / samples)
        r = math.sqrt(1 - z * z)
        rays.append(Vector((r * math.cos(angle), r * math.sin(angle), z)))
    bvh = BVHTree.FromPolygons(points, tris, all_triangles=True)
    for i, (p, n) in enumerate(zip(points, normals)):
        if n.length_squared < 1.0e-10:
            continue
        rot = n.to_track_quat("Z", "Y")
        start = p + n * 0.00012
        occlusion = 0
        for ray in rays:
            hit = bvh.ray_cast(start, rot @ ray, 0.23)[3]
            if hit is not None:
                occlusion += 1 - hit / 0.23
        values[i] = 1 - occlusion / samples
    return values


def pack(objects, source, parts, zones, center, span):
    points, normals, tris, masks = [], [], [], []
    for name, obj in objects.items():
        offset = len(points)
        mesh = obj.data
        mesh.calc_loop_triangles()
        points.extend((p - center) / span for p in world(obj))
        matrix = obj.matrix_world.to_3x3().inverted_safe().transposed()
        normals.extend((matrix @ v.normal).normalized() for v in mesh.vertices)
        edges = {tuple(sorted(e.vertices)) for e in mesh.edges}
        loops, kept = highlights(source[name], obj, parts.get(name, {}), zones)
        for tri in mesh.loop_triangles:
            a, b, c = tri.vertices
            tris.append((a + offset, b + offset, c + offset))
            # The rasterizer hides triangulation diagonals on larger faces.
            flag = 0
            for j, (u, v) in enumerate(((b, c), (c, a), (a, b))):
                edge = (min(u, v), max(u, v))
                if edge in edges:
                    flag |= 1 << j
                    if edge in loops or (u in kept and v in kept):
                        flag |= 1 << (j + 3)
            masks.append(flag)
    colors = ambient(points, normals, tris)
    vertices = np.column_stack((points, normals, colors)).astype("<f4")
    faces = np.column_stack((tris, masks)).astype(
        "<u4" if len(points) > 65535 else "<u2"
    )
    raw = (
        struct.pack("<II", len(points), len(tris))
        + vertices.tobytes()
        + faces.tobytes()
    )
    return base64.b64encode(raw).decode("ascii"), any(m > 7 for m in masks)


def write_viewer(out, source, low, data):
    bounds = np.array([v for obj in source.values() for v in world(obj)])
    center = Vector((bounds.min(axis=0) + bounds.max(axis=0)) * 0.5)
    span = float(np.ptp(bounds, axis=0).max())
    zones = data["protection_spheres"]
    payload = {
        "file": data["file"],
        "status": data["status"],
        "mode": data["mode"],
        "meshes": [pack(source, source, {}, [], center, span)[0]],
        "zones": data["guide_spheres"] or zones or data["local_spheres"],
        "marked": False,
        "issues": data["issues"],
    }
    if low is not None:
        mesh, marked = pack(low, source, data["parts"], zones, center, span)
        payload["meshes"].append(mesh)
        payload["marked"] = marked
        payload["maxMask"] = max(v["mask_error"] for v in data["views"])
        payload["maxP95"] = max(p["distance"]["p95"] for p in data["parts"].values())
        payload["limit"] = data["limit"]
        payload["quads"] = sum(p["quads"] for p in data["parts"].values())
    # Insert untrusted names as JSON text only. Escape closing tags in all strings.
    raw = json.dumps(
        payload, ensure_ascii=True, allow_nan=False, separators=(",", ":")
    ).replace("<", r"\u003c")
    template = (TEMPLATES / "review.html").read_text(encoding="utf8")
    engine = (TEMPLATES / "mesh.js").read_text(encoding="utf8")
    page = template.replace("__ENGINE__", engine).replace("__DATA__", raw)
    (out / "review.html").write_text(page, encoding="utf8")
    data["viewer"] = "review.html"
