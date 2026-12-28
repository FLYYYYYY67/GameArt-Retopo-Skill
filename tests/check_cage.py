"""Validate the editable vertex groups in a generated guided low.blend."""

import json
import sys
from pathlib import Path

import bpy

sys.path.insert(
    0, str(Path(__file__).resolve().parents[1] / "retopo-for-baking/scripts")
)
from patches import bands_verified, quad_quality
from topology import topology

folder = Path(sys.argv[sys.argv.index("--") + 1]).resolve()
report = json.loads((folder / "report.json").read_text(encoding="utf8"))
(part,) = report["parts"].values()
bpy.ops.wm.open_mainfile(
    filepath=str(folder / "low.blend"), load_ui=False, use_scripts=False
)
(obj,) = bpy.context.scene.objects
assert bands_verified(obj, part["bands"])
assert not quad_quality(obj)["folded_quads"]
assert topology(obj)["triangles"] == report["after"]
for band in part["bands"]:
    for i, loop in enumerate(band["loops"], 1):
        group = obj.vertex_groups[f"Band_{band['label']}_{i:02d}"]
        assert set(loop) == {
            v.index
            for v in obj.data.vertices
            if any(g.group == group.index and g.weight > 0.99 for g in v.groups)
        }
print("CAGE PASS", len(obj.vertex_groups))
