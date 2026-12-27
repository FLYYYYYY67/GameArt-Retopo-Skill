"""CPU orthographic review sheets. No GUI, renderer, external fonts or add-ons."""

import bpy
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from topology import world


def scene_tree(objects):
    points, polygons = [], []
    for obj in objects:
        start = len(points)
        points.extend(world(obj))
        polygons.extend([i + start for i in p.vertices] for p in obj.data.polygons)
    return BVHTree.FromPolygons(points, polygons), points


def save(path, pixels):
    h, w, _ = pixels.shape
    img = bpy.data.images.new(path.stem, width=w, height=h, alpha=False)
    try:
        rgba = np.ones((h, w, 4), dtype=np.float32)
        rgba[:, :, :3] = pixels[::-1] / 255.0
        img.pixels.foreach_set(rgba.ravel())
        img.filepath_raw = str(path)
        img.file_format = "PNG"
        img.save()
    finally:
        bpy.data.images.remove(img)


def project(tree, origin, dx, dy, direction, size, reference=None):
    rgb = np.empty((size, size, 3), dtype=np.float32)
    rgb[:] = (21, 28, 39)
    ids = np.full((size, size), -1, dtype=np.int32)
    errors = np.zeros((size, size), dtype=np.float32)
    light = (-direction - dx.normalized() * 0.7 - dy.normalized()).normalized()
    for y in range(size):
        start = origin + dy * y
        for x in range(size):
            pos, normal, face, _ = tree.ray_cast(start + dx * x, direction)
            if face is None:
                continue
            ids[y, x] = face
            shade = 0.28 + 0.72 * max(0, normal.dot(light))
            rgb[y, x] = (200 * shade, 216 * shade, 231 * shade)
            if reference is not None:
                errors[y, x] = reference.find_nearest(pos)[3]
    return rgb, ids, errors


def sheets(high, low, out, size=420):
    src, points = scene_tree(high)
    dst, more = scene_tree(low) if low is not None else (None, [])
    points.extend(more)
    coords = np.array(points)
    center = Vector((coords.min(axis=0) + coords.max(axis=0)) * 0.5)
    span = float(np.linalg.norm(np.ptp(coords, axis=0)))
    del points, more
    if span <= 0:
        raise ValueError("Degenerate scene bounds")
    views, compare, wire, heat = [], [], [], []
    for name, axis, up in [
        ("front", (0, 1, 0), (0, 0, 1)),
        ("right", (-1, 0, 0), (0, 0, 1)),
        ("top", (0, 0, -1), (0, 1, 0)),
        ("oblique", (-1, 1, -0.65), (0, 0, 1)),
    ]:
        direction = Vector(axis).normalized()
        right = direction.cross(Vector(up)).normalized()
        down = direction.cross(right)
        # Fit the common projected bounds per angle, including the source and candidate.
        x, y = coords @ np.array(right), coords @ np.array(down)
        width = float(max(np.ptp(x), np.ptp(y)))
        step = (width if width > 0 else span) * 1.09 / size
        dx, dy = right * step, down * step
        mid = right * float((x.min() + x.max()) / 2) + down * float(
            (y.min() + y.max()) / 2
        )
        origin = (
            mid
            + direction * (center.dot(direction) - span)
            - (dx + dy) * ((size - 1) * 0.5)
        )
        a, ai, _ = project(src, origin, dx, dy, direction, size)
        if dst is None:
            compare.append(a)
            continue
        b, bi, err = project(dst, origin, dx, dy, direction, size, src if out else None)
        am, bm = ai >= 0, bi >= 0
        mask = np.full_like(a, (21, 28, 39))
        mask[am & bm] = (127, 148, 171)
        mask[am & ~bm] = (255, 95, 78)
        mask[bm & ~am] = (24, 218, 195)
        edges = (bi != np.roll(bi, 1, 0)) | (bi != np.roll(bi, 1, 1))
        lines = b.copy()
        lines[edges] = (11, 17, 27)
        deviation = np.full_like(a, (21, 28, 39))
        ramp = np.clip(err[bm] / (0.01 * span), 0, 1)
        for channel, values in enumerate(
            [(40, 255, 245), (162, 200, 55), (194, 54, 48)]
        ):
            deviation[:, :, channel][bm] = np.interp(ramp, [0, 0.5, 1], values)
        union = int((am | bm).sum())
        views.append(
            {
                "name": name,
                "mask_error": int((am ^ bm).sum()) / max(1, union),
                "union_pixels": union,
                "missing_pixels": int((am & ~bm).sum()),
                "extra_pixels": int((bm & ~am).sum()),
                "heat_scale": 0.01 * span,
                "units_per_pixel": dx.length,
            }
        )
        compare.append(np.hstack([a, b, mask]))
        wire.append(lines)
        heat.append(deviation)
    if out is None:
        return views
    if dst is None:
        save(
            out / "source.png",
            np.vstack([np.hstack(compare[:2]), np.hstack(compare[2:])]),
        )
        return []
    save(out / "compare.png", np.vstack(compare))
    save(out / "wire.png", np.vstack([np.hstack(wire[:2]), np.hstack(wire[2:])]))
    save(out / "heat.png", np.vstack([np.hstack(heat[:2]), np.hstack(heat[2:])]))
    return views
