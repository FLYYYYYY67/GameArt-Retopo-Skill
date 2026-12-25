# GameArt Retopo Skill

[中文说明](README_CN.md) · [MIT](LICENSE) · By **两条鱼**

A Codex skill for artists building real-time meshes. Start with the camera, animation and performance constraints. Decide where geometry pays off, then check the exported mesh before baking.

A rifle seen through a sight, the same rifle on another player, and a dropped pickup can have very different silhouette requirements. The skill compares those uses before proposing a shared mesh or separate versions. It has **no default triangle budget**.

## Try it

Download the repository ZIP and extract it. Copy the inner [retopo-for-baking](retopo-for-baking) folder to your personal Codex skills directory. The resulting path should be `~/.codex/skills/retopo-for-baking/SKILL.md` or `$CODEX_HOME/skills/retopo-for-baking/SKILL.md` for a custom home. Back up any existing installation first. Start a new Codex session in your asset workspace.

> Use $retopo-for-baking to compare the first-person and world versions of this prop. Inspect the FBX, propose a budget for each view, and flag silhouette risks. Give me the plan in English before editing.

> Use $retopo-for-baking to review this creature's jaw during an open-mouth pose. Check teeth, lip loops and UV seams. Report which issues require geometry changes.

The workflow notes are in Chinese. You can request a response in your preferred language. Mesh edits and baking require access to compatible tools and source files. This release provides instructions and an optional FBX inspector. It does not include an automatic remeshing engine or a Blender add-on.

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

For a reproducible issue, include the Blender version, intended camera, expected result and observed output. Remove private paths and proprietary material before sharing. Third-party portfolio links are references only. The [MIT license](LICENSE) covers the files provided here.
