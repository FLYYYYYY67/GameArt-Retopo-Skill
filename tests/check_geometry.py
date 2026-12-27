"""Geometry-level invariants. Execute with Blender --background --python-exit-code 1."""

import math
import sys
from pathlib import Path

import bpy

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "retopo-for-baking/scripts")
)
from topology import distribute, rebuild, ring_layout, topology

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
print("GEOMETRY PASS")
