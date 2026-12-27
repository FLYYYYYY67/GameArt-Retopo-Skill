"""Separate the original Poly Haven Lion Head pedestal without altering the sculpture."""

import sys
from pathlib import Path

import bpy

source, out = map(Path, sys.argv[sys.argv.index("--") + 1 :])
if not bpy.app.background or not source.is_file() or out.exists():
    raise ValueError(
        "Run in background with an existing source FBX and a new output path"
    )
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.ops.import_scene.fbx(filepath=str(source.resolve()), use_image_search=False)
(obj,) = [o for o in bpy.context.scene.objects if o.type == "MESH"]
bpy.context.view_layer.objects.active = obj
bpy.ops.object.mode_set(mode="EDIT")
bpy.ops.mesh.separate(type="LOOSE")
bpy.ops.object.mode_set(mode="OBJECT")
parts = [o for o in bpy.context.scene.objects if o.type == "MESH"]
for part in parts:
    part.data.calc_loop_triangles()
if sorted(len(p.data.loop_triangles) for p in parts) != [334, 46880]:
    raise ValueError(
        "Unexpected Lion Head revision. Check the pedestal before exporting."
    )
for part in parts:
    part.select_set(len(part.data.loop_triangles) == 46880)
bpy.ops.export_scene.fbx(
    filepath=str(out.resolve()), use_selection=True, bake_anim=False, path_mode="STRIP"
)
