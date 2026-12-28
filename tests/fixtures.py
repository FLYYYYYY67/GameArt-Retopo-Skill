"""Generate original, redistributable test meshes. Run with Blender."""

import math
import sys
from pathlib import Path

import bpy
from mathutils import Vector

if (
    not bpy.app.background
    or "--" not in sys.argv
    or len(sys.argv[sys.argv.index("--") + 1 :]) != 1
):
    raise ValueError("Expected -- EMPTY_DIRECTORY in Blender background mode")
out = Path(sys.argv[-1])
if out.exists() and any(out.iterdir()):
    raise FileExistsError("Fixture directory must be empty")
out.mkdir(parents=True, exist_ok=True)
bpy.ops.wm.read_factory_settings(use_empty=True)


def save(name):
    bpy.ops.export_scene.fbx(filepath=str(out / (name + ".fbx")), bake_anim=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)


def lump(name, location, scale, rough=0, subdivisions=5):
    bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=subdivisions, location=location)
    obj = bpy.context.object
    obj.name = name
    for v in obj.data.vertices:
        x, y, z = v.co
        v.co *= 1 + rough * (
            math.sin(4 * x + y) * math.cos(5 * z) + 0.45 * math.cos(6 * y + x)
        )
        v.co = Vector(a * b for a, b in zip(v.co, scale))
    return obj


def block(name, location, scale, bevel=0.08):
    bpy.ops.mesh.primitive_cube_add(location=location)
    obj = bpy.context.object
    obj.name = name
    obj.scale = scale
    bpy.ops.object.transform_apply(location=False, rotation=False, scale=True)
    mod = obj.modifiers.new("round", "BEVEL")
    mod.width = bevel
    mod.segments = 8
    bpy.ops.object.modifier_apply(modifier=mod.name)
    return obj


def loft(name, rings, closed=False):
    count = 64
    verts, faces = [], []
    for x, y, z, radius in rings:
        for i in range(count):
            angle = math.tau * i / count
            verts.append(
                (x + radius * math.cos(angle), y + radius * math.sin(angle), z)
            )
    for j in range(len(rings) if closed else len(rings) - 1):
        for i in range(count):
            a = j * count + i
            b = j * count + (i + 1) % count
            faces.append((a, b, (b + count) % len(verts), (a + count) % len(verts)))
    if not closed:
        faces.extend(
            [
                tuple(reversed(range(count))),
                tuple(range(len(verts) - count, len(verts))),
            ]
        )
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)


bpy.ops.mesh.primitive_cube_add(calc_uvs=False)
plate = bpy.context.object
plate.name = "Plate"
plate.scale = (1.5, 0.9, 0.15)
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.subdivide(number_cuts=12)
bpy.ops.object.mode_set(mode="OBJECT")
save("plate")
bpy.ops.mesh.primitive_uv_sphere_add(segments=48, ring_count=24)
bpy.context.object.name = "Mirror"
save("mirror")
lump("Rock", (0, 0, 0), (1.4, 1, 0.88), 0.13)
bpy.ops.wm.obj_export(filepath=str(out / "rock.obj"))
save("rock")
loft(
    "Bore",
    [
        (0, 0, z, r)
        for z, r in [
            (-0.4, 1),
            (-0.32, 1.08),
            (0.32, 1.08),
            (0.4, 1),
            (0.4, 0.45),
            (0.32, 0.37),
            (-0.32, 0.37),
            (-0.4, 0.45),
        ]
    ],
    True,
)
save("bore")
block("Receiver", (0, 0, 0), (1.5, 0.35, 0.4))
block("Grip", (-0.8, 0, -1), (0.32, 0.25, 0.6)).rotation_euler.y = 0.12
block("Trigger", (-0.23, 0, -0.6), (0.05, 0.08, 0.17), 0.025)
block("Barrel", (2, 0, 0), (0.5, 0.2, 0.19))
save("prop")
lump("Skull", (0, 0, 0.5), (1, 1.23, 0.87), 0.04)
lump("Snout", (0, -1, 0.34), (0.85, 0.94, 0.43))
lump("Jaw", (0, -0.78, -0.40), (0.73, 1.08, 0.20)).rotation_euler.x = 0.32
for side, x in (("L", 0.57), ("R", -0.57)):
    sign = 1 if x > 0 else -1
    lump("Eye" + side, (x, -0.88, 0.85), (0.24, 0.18, 0.19), subdivisions=4)
    brow = lump("Brow" + side, (x, -0.85, 1.04), (0.43, 0.23, 0.13), subdivisions=4)
    brow.rotation_euler.y = -sign * 0.39
    brow.rotation_euler.z = sign * 0.57
    lump("Nostril" + side, (x * 0.54, -1.78, 0.52), (0.17, 0.12, 0.115), subdivisions=3)
    lump("Cheek" + side, (x, -0.16, -0.07), (0.31, 0.48, 0.47), subdivisions=4)
    loft(
        "Fang" + side,
        [
            (x, -1.36 - 0.14 * t * t, -0.35 + 0.65 * t, 0.01 + 0.125 * t)
            for t in (i / 6 for i in range(7))
        ],
    )
    loft(
        "Horn" + side,
        [
            (x * (1 + 0.5 * t), 0.13 + 0.7 * t * t, 0.97 + 1.22 * t, 0.24 - 0.23 * t)
            for t in (i / 8 for i in range(9))
        ],
    )
save("beast")
joint = lump("Joint", (0, 0, 0), (0.5, 0.5, 1))
bpy.ops.object.armature_add()
joint.modifiers.new("Skin", "ARMATURE").object = bpy.context.object
save("joint")
