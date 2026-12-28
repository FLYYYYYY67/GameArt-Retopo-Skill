"""Geometry-level invariants. Execute with Blender --background --python-exit-code 1."""

import math
import sys
from pathlib import Path

import bpy
import numpy as np

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "retopo-for-baking/scripts")
)
from constraints import exterior_check, restore_exterior, symmetry_check
from fitting import warp
from patches import bands_verified, grid_disk, quad_cosines
from topology import distribute, rebuild, ring_layout, topology

# Overlapping density guides must be inverted in reverse order.
points = np.random.default_rng(0).uniform(-0.5, 0.5, (2000, 3))
zones = [[0.1, 0.04, 0.03, 0.08], [-0.01, 0.02, -0.01, 0.11]]
assert np.allclose(points, warp(warp(points, zones, 1.6), zones, 1.6, True), atol=2e-7)


for count in range(10, 46, 2):
    disk, rim, quads = grid_disk(count)
    assert len(set(rim)) == len(rim) == count and quads.shape[1] == 4
    assert len(disk) - len(quads) - count // 2 == 1
    assert np.allclose(np.linalg.norm(disk[rim], axis=1), 1)

# An inward corner can fool a test that only counts quad sides.
quad = np.array([[0, 1, 2, 3]])
square = np.array([[0.0, 0.0, 0.0], [1.0, 0.0, 0.0], [1.0, 1.0, 0.0], [0.0, 1.0, 0.0]])
assert quad_cosines(square, quad)[0] > 0.999
square[2] = (0.1, 0.1, 0)
assert quad_cosines(square, quad)[0] < 0

# Tiny weights should not starve the dominant part during integer rounding.
assert distribute(
    10,
    {"a": 100, "b": 100, "c": 100},
    {"a": 0.1, "b": 0.1, "c": 9.8},
    {"a": 0, "b": 0, "c": 0},
) == {"a": 0, "b": 0, "c": 10}
assert distribute(16, {"a": 4, "b": 100}, {"a": 20, "b": 1}, {"a": 3, "b": 4}) == {
    "a": 4,
    "b": 12,
}

bpy.ops.wm.read_factory_settings(use_empty=True)
mesh = bpy.data.meshes.new("Crossing")
mesh.from_pydata(
    [(-1, 0, 0), (1, 0, 0), (0, 1, 0), (0, 0.25, 1), (0, 0.25, -1), (0, -1, 0)],
    [],
    [(0, 1, 2), (3, 4, 5)],
)
obj = bpy.data.objects.new("Crossing", mesh)
bpy.context.scene.collection.objects.link(obj)
stats = topology(obj)
assert stats["intersection_pairs"] == 1, stats
assert stats["components"] == 2
assert stats["boundary_loops"] == 2

# Uneven spoke selection causes highlight ripples when 64 is reduced to 24.
bpy.ops.mesh.primitive_cylinder_add(vertices=64, calc_uvs=False)
cylinder = bpy.context.object
rebuild(cylinder, ring_layout(cylinder), 92)
edges = [
    (
        cylinder.data.vertices[e.vertices[0]].co
        - cylinder.data.vertices[e.vertices[1]].co
    ).length
    for e in cylinder.data.edges
]
rim = [x for x in edges if x < 1]
assert len(rim) == 48 and max(rim) - min(rim) < 1e-5, (min(rim), max(rim))
assert math.isclose(rim[0], 2 * math.sin(math.pi / 24), abs_tol=1e-5)
assert symmetry_check(cylinder, "X")["verified"]
cylinder.data.vertices[0].co.x += 0.013
assert not symmetry_check(cylinder, "X")["verified"]
assert not bands_verified(cylinder, [{"loops": [[0, 1, 2, 3], [4, 5, 6, 7]]}])

# UVs and outside faces are part of a local edit's contract.
bpy.ops.mesh.primitive_uv_sphere_add()
high = bpy.context.object
copy = high.copy()
copy.data = high.data.copy()
bpy.context.scene.collection.objects.link(copy)
bpy.context.view_layer.update()
zone = [[0, 0, 0.35, 0.26]]
result = exterior_check(high, copy, zone)
assert result["verified"] and result["checked_faces"] > 0
# Blender can insert diagonals on an untouched quad outside the edit.
bpy.context.view_layer.objects.active = copy
mod = copy.modifiers.new("Temporary triangulation", "TRIANGULATE")
bpy.ops.object.modifier_apply(modifier=mod.name)
assert not exterior_check(high, copy, zone)["verified"]
restore_exterior(high, copy, zone)
assert exterior_check(high, copy, zone)["verified"]
outside = min(copy.data.polygons, key=lambda face: face.center.z)
uv = copy.data.uv_layers.active.data[outside.loop_start].uv
uv.x += 0.25
assert not exterior_check(high, copy, zone)["verified"]
uv.x -= 0.25
copy.data.vertices[outside.vertices[0]].co.x += 0.01
assert not exterior_check(high, copy, zone)["verified"]
print("GEOMETRY PASS")
