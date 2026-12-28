"""Mesh-only feature guides. Portrait mode expects Z up and a face looking toward -Y."""

import math

import numpy as np
from mathutils.bvhtree import BVHTree
from preview import save
from topology import world


def normalized(obj):
    points = np.asarray(world(obj), dtype=np.float64)
    center = (points.min(axis=0) + points.max(axis=0)) / 2
    span = float(np.ptp(points, axis=0).max())
    if span <= 0:
        raise ValueError("Degenerate object bounds")
    return (points - center) / span, center, span


def blur(a, sx, sy):
    for axis, sigma in [(1, sx), (0, sy)]:
        k = np.arange(-math.ceil(3 * sigma), math.ceil(3 * sigma) + 1)
        weights = np.exp(-0.5 * (k / sigma) ** 2)
        weights /= weights.sum()
        a = np.apply_along_axis(
            lambda row, kernel=weights: np.convolve(row, kernel, mode="same"), axis, a
        )
    return a


def depth_map(obj, size=320):
    pts, _, _ = normalized(obj)
    obj.data.calc_loop_triangles()
    bvh = BVHTree.FromPolygons(
        pts.tolist(),
        [t.vertices[:] for t in obj.data.loop_triangles],
        all_triangles=True,
    )
    depth = np.full((size, size), np.nan)
    normals = np.zeros((size, size, 3))
    axis = (np.arange(size) + 0.5) / size - 0.5
    for j, z in enumerate(-axis):
        for i, x in enumerate(axis):
            pos, n, _, _ = bvh.ray_cast((x, -1, z), (0, 1, 0))
            if pos is not None:
                depth[j, i] = pos.y
                normals[j, i] = n
    return np.meshgrid(axis, -axis), depth, normals


def portrait(obj):
    (x, z), depth, normals = depth_map(obj)
    size = len(x)
    valid = np.isfinite(depth)
    # Normals vary rapidly around lids, lips and the nostrils. Reduce silhouette bias.
    weight = blur(valid.astype(float), 2, 2)
    avg = np.stack([blur(normals[:, :, i], 2, 2) for i in range(3)], axis=2)
    variation = np.sqrt(
        np.clip(1 - np.linalg.norm(avg, axis=2) / np.maximum(weight, 1e-6), 0, 1)
    )
    relief = variation * (weight > 0.99) * valid
    eye_field = blur(relief, size * 0.022, size * 0.011)
    candidates = valid & (abs(x) < 0.24) & (z > -0.15) & (z < 0.36)
    if not candidates.any():
        raise ValueError("No frontal surface for portrait detection")
    nose_limit = np.percentile(depth[candidates], 0.4)
    tip = candidates & (depth <= nose_limit)
    nx, nz = float(x[tip].mean()), float(z[tip].mean())
    # Fit paired peaks above the tip. Allow the center to shift on a turned head.
    dx, dz = x - nx, z - nz
    field = eye_field * np.exp(-0.5 * ((dz - 0.095) / 0.045) ** 2)
    allowed = (
        (dz > 0.04)
        & (dz < 0.20)
        & (abs(dx) < 0.20)
        & valid
        & (depth > nose_limit + 0.012)
        & (depth < nose_limit + 0.23)
    )
    field = np.where(allowed, field, 0)
    peaks = []
    for _ in range(48):
        j, i = np.unravel_index(field.argmax(), field.shape)
        score = field[j, i]
        if score < 0.035:
            break
        peaks.append((float(x[j, i]), float(z[j, i]), float(depth[j, i]), float(score)))
        field[max(0, j - 6) : j + 7, max(0, i - 10) : i + 11] = 0
    pairs = []
    for a in peaks:
        for b in peaks:
            width = b[0] - a[0]
            if not (
                0.073 < width < 0.26 and a[0] < nx < b[0] and abs(a[1] - b[1]) < 0.044
            ):
                continue
            mid = (a[0] + b[0]) * 0.5
            delta = (a[1] + b[1]) * 0.5 - nz
            cost = (
                ((a[1] - b[1]) / 0.024) ** 2
                + ((a[2] - b[2]) / 0.064) ** 2
                + ((mid - nx) / 0.068) ** 2
                + ((width / delta - 1.55) / 0.73) ** 2
            )
            score = math.sqrt(a[3] * b[3]) * math.exp(-cost * 0.5)
            pairs.append((score, a, b))
    if not pairs:
        raise ValueError(
            "No credible pair of eye guides. Inspect orientation or use manual guides."
        )
    score, a, b = max(pairs)
    separation = b[0] - a[0]
    # Locate the lip line below the nose using an elongated horizontal window.
    mid = (a[0] + b[0]) * 0.5
    mx = nx + 0.20 * (mid - nx)
    mouth_field = blur(relief, size * 0.028, size * 0.009)
    mouth_field *= np.exp(
        -0.5 * ((x - mx) / (0.18 * separation)) ** 2
        - 0.5 * ((z - nz + 0.45 * separation) / (0.19 * separation)) ** 2
    )
    mouth_field = np.where(
        valid
        & (depth < nose_limit + 0.10)
        & (z < nz - 0.235 * separation)
        & (z > nz - 0.84 * separation),
        mouth_field,
        0,
    )
    j, i = np.unravel_index(mouth_field.argmax(), mouth_field.shape)
    if score < 0.052 or mouth_field[j, i] < 0.04:
        raise ValueError(
            "Weak facial relief. Use manual guides or disable portrait mode."
        )
    radius = min(0.05, 0.245 * separation)
    landmarks = [
        [a[0], a[2], a[1], radius],
        [b[0], b[2], b[1], radius],
        [nx, float(nose_limit), nz - 0.06 * separation, radius * 1.12],
        [float(x[j, i]), float(depth[j, i]), float(z[j, i]), radius * 1.12],
    ]
    return {
        "labels": ["screen_left_eye", "screen_right_eye", "nose", "mouth"],
        "spheres": landmarks,
        "eye_response": float(score),
        "mouth_response": float(mouth_field[j, i]),
    }, (x, z, depth, normals)


def draw_guides(path, result, projection):
    x, z, d, n = projection
    shade = 0.36 + 0.62 * np.maximum(0, n @ np.array([-0.5, -0.57, 0.65]))
    rgb = shade[:, :, None] * np.array([217, 197, 167])
    rgb[~np.isfinite(d)] = (20, 28, 34)
    for zone, color in zip(
        result["spheres"], [(86, 241, 213)] * 2 + [(255, 169, 70), (255, 94, 105)]
    ):
        a, b, c, r = zone
        distance = np.hypot(x - a, z - c)
        mask = distance**2 + (d - b) ** 2 <= r * r
        rgb[mask] = 0.45 * rgb[mask] + 0.55 * np.array(color)
        rgb[(abs(distance - r) < 0.0025) | (distance < 0.004)] = color
    save(path, rgb)
