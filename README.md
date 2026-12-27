# GameArt Retopo Skill

[中文说明](README_CN.md) · [MIT](LICENSE) · By **两条鱼**

A Codex skill for artists building real-time meshes. Start with the camera, animation and performance constraints. Decide where geometry pays off, then check the exported mesh before baking.

Supports high-to-low retopology, low-poly modeling and optimization, LOD planning, and UV and baking checks. Mesh variants and triangle budgets are based on project requirements, with no fixed polygon count or reduction ratio.

![Lion head, original mesh, low mesh and wireframe](examples/lion-comparison.webp)

[Explore the sculpture comparison](examples/Sculpture-Lab.html) · [Results and reproduction steps](examples/README.md)

Download the HTML and open it locally to rotate the meshes together. Compare balanced reduction, protected facial details and QuadriFlow. The viewer embeds the geometry and requires no external resources. The statues come from [Poly Haven](https://polyhaven.com/license) under CC0. We manually selected the regions to protect. The tests cover static geometry only.

## Try it

Download the repository ZIP and extract it. Copy the inner [retopo-for-baking](retopo-for-baking) folder to your personal Codex skills directory. The resulting path should be `~/.codex/skills/retopo-for-baking/SKILL.md` or `$CODEX_HOME/skills/retopo-for-baking/SKILL.md` for a custom home. Back up any existing installation first. Start a new Codex session in your asset workspace.

> Use $retopo-for-baking to compare the first-person and world versions of this prop. Inspect the FBX, propose a budget for each view, and flag silhouette risks. Give me the plan in English before editing.

> Use $retopo-for-baking to review this creature's jaw during an open-mouth pose. Check teeth, lip loops and UV seams. Report which issues require geometry changes.

## V2 development preview · static mesh generation

Use Blender 4.3.2 on trusted FBX or OBJ inputs. Copy the entire skill folder, including its Python modules. No extra add-on is required.

> Use $retopo-for-baking to make a static game mesh from prop.fbx with a whole-file cap of 2,000 triangles. Lock Trigger. Export the mesh and show the wireframe, silhouette differences and FBX readback.

From the repository root, use new output directories. The example budget and name refer to the test asset only.

```sh
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_check" --analyze
blender -b --factory-startup --disable-autoexec --python-exit-code 1 -P retopo-for-baking/scripts/retopo.py -- "prop.fbx" --out "prop_v01" --max-tris 2000 --lock "Trigger"
```

Analysis writes source views and object statistics. Generation allocates the budget across objects, simplifies geometry, retries failed checks within limits, then writes `low.blend`, `low.fbx`, comparison images and reports. Read `report.json` after FBX reimport. A `candidate` passed the configured checks only. A `review` result requires intervention. The distance and silhouette checks are informational unless given project thresholds.

Use `--weight "Jaw=1.3"` to increase a part's share, `--auto-rings` to rebuild eligible regular circular sections, or `--rings "Bore"` to require this for a named object. Eligible meshes have aligned quad strips in local XY planes, no UVs or vertex colors and at most one material. Unprotected surfaces use weighted edge collapse by default. For a single closed static object, `--mode quad` requests a new quad mesh and discards the source UVs and materials. Use `--protect X Y Z R` in collapse mode to mark a region relative to the bounding box center and longest side. The tool flattens hierarchies and rejects detected rigs and animation. Check shading, UVs, materials and actual gameplay views separately. Animation edge flow, unwrapping and baking remain manual.

[Reproduce the demo](examples/README.md) · [Detailed workflow in Chinese](retopo-for-baking/references/automatic.md)

![Eye, nose and lip detail at equal triangle budgets](examples/details.webp)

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
