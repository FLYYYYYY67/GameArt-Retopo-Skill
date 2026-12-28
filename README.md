# GameArt Retopo Skill

[中文说明](README_CN.md) · [MIT](LICENSE) · By **两条鱼**

A Codex skill for artists building real-time meshes. Start with the camera, animation and performance constraints. Decide where geometry pays off, then check the exported mesh before baking.

Supports high-to-low retopology, low-poly modeling and optimization, LOD planning, and UV and baking checks. Mesh variants and triangle budgets are based on project requirements, with no fixed polygon count or reduction ratio.

![Lion Head, guided quad cage and verified loops](examples/guided-lion.webp)

[Offline 3D viewer](examples/Sculpture-Lab.html) · [Results and reproduction steps](examples/README.md)

Download the HTML and open it in a browser. Select **五官特写** to inspect the face, then **同预算对照** to put the baseline on the left. Rotate the three meshes together. Gold lines show actual edges after FBX reimport. The two [Poly Haven](https://polyhaven.com/license) sculptures are CC0.

## Try it

Download the repository ZIP and extract it. Copy the inner [retopo-for-baking](retopo-for-baking) folder to your personal Codex skills directory. The resulting path should be `~/.codex/skills/retopo-for-baking/SKILL.md` or `$CODEX_HOME/skills/retopo-for-baking/SKILL.md` for a custom home. Back up any existing installation first. Start a new Codex session in your asset workspace.

> Use $retopo-for-baking to compare the first-person and world versions of this prop. Inspect the FBX, propose a budget for each view, and flag silhouette risks. Give me the plan in English before editing.

> Use $retopo-for-baking to review this creature's jaw during an open-mouth pose. Check teeth, lip loops and UV seams. Report which issues require geometry changes.

## V2 development preview · static mesh generation

Use Blender 4.3.2 on trusted FBX or OBJ inputs. Copy the entire skill folder, including `scripts` and `templates`. No extra add-on is required.

> Use $retopo-for-baking to make a static game mesh from prop.fbx with a whole-file cap of 2,000 triangles. Lock Trigger. Export the mesh and show the wireframe, silhouette differences and FBX readback.

> Use $retopo-for-baking to check the facial guides on this frontal sculpture. Compare adaptive reduction and guided quads within the project budget. The quad trial may discard the original UVs and materials. Include an offline viewer.

From the repository root, use new output directories. The example budget and name refer to the test asset only.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_check" --analyze
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_v01" --max-tris 2000 --lock "Trigger" --viewer
```

Analysis writes source views and object statistics. Generation allocates the budget across objects, simplifies geometry, retries failed checks within limits, then writes `low.blend`, `low.fbx`, comparison images and reports. Read `report.json` after FBX reimport. A `candidate` passed the configured checks only. A `review` result requires intervention. The distance and silhouette checks are informational unless given project thresholds.

| Goal | Options | Check |
| --- | --- | --- |
| Quick preview | `--mode fast` | Skips planar cleanup and keeps export checks. |
| Adaptive collapse | `--mode adaptive` | Compares three crease weights at the same triangle cap. |
| Facial protection | `--analyze --portrait`, then `--portrait --max-tris N` | Inspect `guides.png` on a single upright sculpture facing −Y with Z up. Check protected positions after export. |
| Edit one region | `--local X Y Z R` | Keeps exterior and crossing faces. Checks vertex positions, face order, material indices and UV corners. |
| Bilateral symmetry | `--symmetry X` | Requires reflection through the local origin and verifies vertex and face pairs. A mirror retry may overlap UVs. |
| Static quad cage | `--mode quad` or `--mode guided --portrait` | Requires a single closed connected surface. Guided mode checks complete quad strips and saves named loop groups in the Blender file. |
| Interactive inspection | `--viewer` | Open `review.html` locally. The file embeds geometry. Share only within the source asset license. |

Use `--weight "Jaw=1.3"` to increase a part's share. Use `--auto-rings` for eligible circular sections or `--rings "Bore"` for a named object. On a single object, `--protect X Y Z R` protects vertex positions during collapse. For manual quad guides use `--mode guided --guide X Y Z R`. Sphere coordinates are relative to the world bounding box center and normalized by its longest side.

![Balanced simplification and automatic vertex protection at equal triangle counts](examples/auto-detail.webp)

Quad reconstruction discards UVs, materials and vertex correspondence. Portrait detection uses frontal geometry and can misidentify features. Check the guide overlay before committing to a run. The tool flattens hierarchies and rejects detected rigs and animation during generation. Verify animation edge flow, shading, UVs, baking and gameplay views separately.

[Reproduce the demo](examples/README.md) · [Detailed workflow in Chinese](retopo-for-baking/references/automatic.md)

## What to inspect

| Question | Guide |
| --- | --- |
| Which parts need more geometry at gameplay distance? | [Budget, camera cases and LOD](retopo-for-baking/references/project-budget.md) |
| Where should edges follow articulation or a hard highlight? | [Hard surfaces, organic forms, creatures and people](retopo-for-baking/references/asset-types.md) |
| Is a dark seam caused by geometry, projection or shading? | [UV and baking checks](retopo-for-baking/references/bake.md) |

## Optional FBX inspection

With Blender on your PATH, run this from the repository root. Tested with Blender 4.0.2.

```sh
blender --background --factory-startup --python-exit-code 1 --python retopo-for-baking/scripts/audit_fbx.py -- "path/to/low.fbx"
```

Look for the `RETOPO_AUDIT` line in stdout. It contains JSON with mesh counts, edge checks, active UV statistics and the triangulated total. The script runs in a disposable scene and does not save changes. Use it on trusted low-poly FBX files.

Append `--max-tris N` with a project-specific integer only for a hard cap on the entire file. Read `over_budget` in the JSON. The exit code alone does not tell you whether the asset fits. Separate mutually exclusive LODs before comparing the totals. The audit cannot prove a correct silhouette, good deformation, overlap-free UVs or a clean bake.

## Contributing

For a reproducible issue, include the Blender version, intended camera, expected result and observed output. Remove private paths and proprietary material before sharing. Third-party portfolio links are references only. The [MIT license](LICENSE) covers the code and documentation. Poly Haven geometry is CC0.
