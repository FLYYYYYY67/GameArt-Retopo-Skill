"""Build and verify static game mesh candidates in headless Blender."""

import argparse
import json
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from preview import sheets
from topology import (
    check_focus,
    distance,
    distribute,
    lock_matches,
    rebuild,
    recommend,
    ring_layout,
    simplify,
    topology,
    world,
)


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--analyze", action="store_true")
    action.add_argument("--max-tris", type=int)
    parser.add_argument("--mode", choices=["game", "fast", "quad"], default="game")
    parser.add_argument("--lock", action="append", default=[], metavar="OBJECT")
    parser.add_argument("--auto-rings", action="store_true")
    parser.add_argument("--rings", action="append", default=[], metavar="OBJECT")
    parser.add_argument(
        "--weight", action="append", default=[], metavar="OBJECT=NUMBER"
    )
    parser.add_argument(
        "--protect",
        type=float,
        nargs=4,
        metavar=("X", "Y", "Z", "R"),
        action="append",
        default=[],
    )
    parser.add_argument("--quad-seed", type=int, default=0)
    parser.add_argument("--feature-factor", type=float, default=10.0)
    parser.add_argument("--max-distance", type=float)
    parser.add_argument("--max-mask-error", type=float)
    args = parser.parse_args(sys.argv[sys.argv.index("--") + 1 :])
    if (
        not bpy.app.background
        or not args.source.is_file()
        or args.source.suffix.lower() not in {".fbx", ".obj"}
    ):
        raise ValueError("Run in background on one trusted FBX or OBJ")
    if args.max_tris is not None and args.max_tris < 1:
        raise ValueError("Positive --max-tris required")
    if any(not all(map(math.isfinite, zone)) or zone[3] <= 0 for zone in args.protect):
        raise ValueError("Invalid --protect sphere")
    if not 0 <= args.quad_seed <= 1000000 or (args.quad_seed and args.mode != "quad"):
        raise ValueError(
            "--quad-seed requires quad mode and a seed between 0 and 1000000"
        )
    if not 0 <= args.feature_factor <= 1000:
        raise ValueError("--feature-factor must be between 0 and 1000")
    if args.max_distance is not None and not (0 <= args.max_distance < math.inf):
        raise ValueError("Invalid distance")
    if args.max_mask_error is not None and not (0 <= args.max_mask_error <= 1):
        raise ValueError("Invalid mask error")
    args.source = args.source.resolve()
    args.out = args.out.resolve()
    if args.out.exists():
        raise FileExistsError(f"Output exists: {args.out}")
    return args


def load(path):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    if path.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(
            filepath=str(path), use_anim=True, use_image_search=False
        )
    else:
        bpy.ops.wm.obj_import(filepath=str(path))
    bpy.context.view_layer.update()
    meshes = {o.name: o for o in bpy.context.scene.objects if o.type == "MESH"}
    if not meshes:
        raise ValueError("No mesh objects found")
    return meshes


def write_report(args, data):
    out = args.out
    (out / "report.json").write_text(
        json.dumps(data, ensure_ascii=False, indent=2, allow_nan=False), encoding="utf8"
    )
    rows = [
        f"# {args.source.name} · {data['status']}",
        "",
        f"Blender {bpy.app.version_string} · 输入 {data['before']} 三角面",
        "",
    ]
    if not args.analyze:
        rows += [
            f"上限 {args.max_tris} · FBX 回读 {data['after']} · 采用第 {data['selected']} 轮",
            "",
            "|零件|方法|输入|分配|实际|双向采样最大距离|",
            "|---|---|---:|---:|---:|---:|",
        ]
        for key, v in data["parts"].items():
            rows.append(
                f"|{key}|{v['method']}|{data['source'][key]['triangles']}|{v['allocation']}|{v['triangles']}|{v['distance']['max']:.6g}|"
            )
        rows += [
            "",
            "## 四视图",
            "",
            "从上至下为正、右、顶、斜视。左为源模型，中为回读低模，右侧红色表示缺失，青色表示多出。",
            "",
            "![对照](compare.png)",
            "",
            "![可见线框](wire.png)",
            "",
            "热图显示低模可见表面到整件源模型的距离。蓝色为零，黄色为包围盒对角线的 0.5%，红色为 1% 及以上。",
            "",
            "![偏差](heat.png)",
            "",
        ]
        rows.extend(
            f"- {v['name']} 轮廓差异 {v['mask_error']:.3%}" for v in data["views"]
        )
        rows += [
            "",
            "自动检查通过的候选仍需按实际镜头人工复核。距离使用 Blender 场景单位。仅筛查单件内不共享顶点的三角面相交，超过 5 万三角面时跳过此项。未验证贴图、绑定、烘焙或引擎表现。",
        ]
    else:
        rows += [
            f"- {k} · 建议 {v['suggested_method']} · {v['triangles']} 三角面 · {v['components']} 个连通部分 · {v['boundary_edges']} 条边界边"
            for k, v in data["source"].items()
        ]
        rows += ["", "![输入四视图](source.png)"]
    if args.mode == "quad" and not args.analyze:
        part = next(iter(data["parts"].values()))
        rows += [
            "",
            f"QuadriFlow 静态重建 · {part['quads']} 个四边面。未保留原 UV 和材质，不代表动画布线通过。",
        ]
    rows += ["", "## 待复核项", ""] + [
        f"- {s}" for s in data["issues"] or ["没有触发已配置的自动检查项。"]
    ]
    (out / "report.md").write_text("\n".join(rows) + "\n", encoding="utf8")
    print(
        "RETOPO_RESULT "
        + json.dumps({"status": data["status"], "report": str(out / "report.json")}),
        flush=True,
    )


def plan(args, source, stats):
    sizes = {k: v["triangles"] for k, v in stats.items()}
    if args.protect and (
        len(source) != 1
        or args.rings
        or args.lock
        or args.auto_rings
        or args.mode == "quad"
        or args.max_tris >= sum(sizes.values())
    ):
        raise ValueError(
            "--protect requires single-object edge collapse with a reduced budget"
        )
    if args.mode == "quad":
        if (
            len(source) != 1
            or args.rings
            or args.auto_rings
            or args.weight
            or args.lock
            or args.feature_factor != 10
        ):
            raise ValueError(
                "Quad mode takes a single mesh without simplification options"
            )
        item = next(iter(stats.values()))
        if item["components"] != 1 or any(
            item[k]
            for k in (
                "boundary_edges",
                "nonmanifold_vertices",
                "bad_edges",
                "zero_area",
                "intersection_pairs",
            )
        ):
            raise ValueError("Quad mode requires a closed, connected, clean surface")
        if not 12 <= args.max_tris < item["triangles"]:
            raise ValueError(
                "Quad budget must allow at least six faces and reduce the input"
            )
    priorities = {}
    for item in args.weight:
        key, value = item.rsplit("=", 1)
        factor = float(value)
        if not 1e-6 <= factor <= 1e6:
            raise ValueError("Invalid weight")
        priorities[key] = factor
    missing = (set(priorities) | set(args.lock) | set(args.rings)) - set(source)
    if missing:
        raise ValueError(f"Unknown objects: {sorted(missing)}")
    if set(args.lock) & set(args.rings):
        raise ValueError("Locked objects cannot be rebuilt")
    rings = set(args.rings)
    if args.auto_rings:
        rings.update(
            k
            for k, v in stats.items()
            if v["suggested_method"] == "rings" and k not in args.lock
        )
    layouts = {k: ring_layout(source[k]) for k in rings}
    weights, floors = {}, {}
    for k, n in sizes.items():
        s = stats[k]
        weights[k] = (
            math.sqrt(n)
            * max(1e-10, math.hypot(*s["dimensions"])) ** 0.7
            * (1 + min(1, s["sharp_edges"] / n))
            * priorities.get(k, 1)
        )
        if k in args.lock:
            floors[k] = n
        elif k in layouts:
            sections, closed = layouts[k]
            floors[k] = len(sections) * 8 - (0 if closed else 4)
        else:
            floors[k] = min(n, max(4, 4 * s["components"]))
    return sizes, weights, floors, layouts


def defects(key, src, dst, args):
    issues = []
    for field in (
        "bad_edges",
        "zero_area",
        "loose_vertices",
        "nonmanifold_vertices",
        "intersection_pairs",
    ):
        if dst[field]:
            issues.append(f"{key}: {field} = {dst[field]}")
    for field in ("components", "euler", "boundary_loops"):
        if dst[field] != src[field]:
            issues.append(f"{key}: {field} changed")
    if bool(dst["boundary_edges"]) != bool(src["boundary_edges"]):
        issues.append(f"{key}: open/closed boundary changed")
    if args.max_distance is not None and dst["distance"]["max"] > args.max_distance:
        issues.append(f"{key}: max-distance exceeded")
    return issues


def build(args, source, stats, targets, layouts, refine, attempt):
    meshes, parts, issues = {}, {}, []
    for key, original in source.items():
        tmp = original.copy()
        tmp.data = original.data.copy()
        bpy.context.scene.collection.objects.link(tmp)
        meshes[key] = tmp
        method = "locked" if key in args.lock else "unchanged"
        if method != "locked" and targets[key] < stats[key]["triangles"]:
            if args.mode == "quad":
                method = "quadriflow"
                bpy.ops.object.select_all(action="DESELECT")
                tmp.select_set(True)
                bpy.context.view_layer.objects.active = tmp
                result = bpy.ops.object.quadriflow_remesh(
                    use_mesh_symmetry=False,
                    target_faces=targets[key] // 2,
                    seed=args.quad_seed + attempt - 1,
                    preserve_attributes=False,
                )
                if (
                    "FINISHED" not in result
                    or not tmp.data.polygons
                    or any(len(f.vertices) != 4 for f in tmp.data.polygons)
                ):
                    raise RuntimeError("QuadriFlow failed to produce an all-quad mesh")
                tmp.data.materials.clear()
            elif key in layouts:
                method = "rings"
                old = tmp.data
                rebuild(tmp, layouts[key], targets[key])
                bpy.data.meshes.remove(old)
            else:
                planar = (
                    not args.protect
                    and args.mode == "game"
                    and stats[key]["flat_fraction"] > 0.15
                )
                method = "planar+collapse" if planar else "collapse"
                simplify(
                    tmp,
                    targets[key],
                    planar,
                    refine.get(key, []),
                    args.feature_factor,
                    args.protect,
                )
        bpy.context.view_layer.update()
        part = topology(tmp)
        part.update(
            method=method, allocation=targets[key], distance=distance(original, tmp)
        )
        parts[key] = part
        issues.extend(defects(key, stats[key], part, args))
    return meshes, parts, issues


def discard(objects):
    for obj in objects.values():
        mesh = obj.data
        bpy.data.objects.remove(obj, do_unlink=True)
        if not mesh.users:
            bpy.data.meshes.remove(mesh)


def choose(args, source, data):
    stats = data["source"]
    sizes, weights, floors, layouts = plan(args, source, stats)
    best = None
    budget = args.max_tris
    refine = {}
    for attempt in range(1, 3 if args.mode == "fast" else 4):
        targets = distribute(budget, sizes, weights, floors)
        meshes, parts, issues = build(
            args, source, stats, targets, layouts, refine, attempt
        )
        total = sum(x["triangles"] for x in parts.values())
        if total > args.max_tris:
            issues.append("triangle budget exceeded")
        errors = {
            k: s["distance"]["max"] / max(1e-10, math.hypot(*stats[k]["dimensions"]))
            for k, s in parts.items()
        }
        max_dist = max(s["distance"]["max"] for s in parts.values())
        mask_error = None
        if args.max_mask_error is not None:
            views = sheets(source.values(), meshes.values(), None)
            mask_error = max(v["mask_error"] for v in views)
            if mask_error > args.max_mask_error:
                issues.append("silhouette check failed")
        score = (
            total > args.max_tris,
            len(issues),
            mask_error if mask_error is not None else 0,
            max_dist if args.max_distance is not None else 0,
            max(errors.values()),
            sum(errors.values()),
        )
        data["attempts"].append(
            {
                "round": attempt,
                "quad_seed": args.quad_seed + attempt - 1
                if args.mode == "quad"
                else None,
                "targets": targets,
                "triangles": total,
                "relative_errors": errors,
                "refine": refine,
                "max_distance": max_dist,
                "max_mask_error": mask_error,
                "issues": issues,
            }
        )
        if best is None or score < best[0]:
            if best:
                discard(best[1])
            best = score, meshes, parts, attempt
        else:
            discard(meshes)
        if not issues or attempt == 3:
            break
        if total > args.max_tris:
            budget = max(
                sum(floors.values()), budget - (total - args.max_tris) - len(parts)
            )
        else:
            refine = {
                k: [*refine.get(k, []), v["distance"]["peak_world"]]
                for k, v in parts.items()
                if "collapse" in v["method"]
                and (
                    any(i.startswith(k + ":") for i in issues)
                    or "silhouette check failed" in issues
                )
            }
            if len(parts) == 1 and not refine and args.mode != "quad":
                break
            for k, e in errors.items():
                weights[k] *= 1 + e / max(1e-12, max(errors.values()))
                if any(i.startswith(k + ":") for i in issues):
                    weights[k] *= 1.5
    _, objects, parts, data["selected"] = best
    return objects, parts


def export(args, objects):
    # Detach world transforms before removing source objects and helper nodes.
    for obj in objects.values():
        matrix = obj.matrix_world.copy()
        obj.parent = None
        obj.matrix_world = matrix
    for obj in list(bpy.context.scene.objects):
        if obj not in objects.values():
            bpy.data.objects.remove(obj, do_unlink=True)
    for key, obj in objects.items():
        obj.name = key
    bpy.context.view_layer.update()
    bpy.ops.wm.save_as_mainfile(filepath=str(args.out / "low.blend"), copy=True)
    bpy.ops.export_scene.fbx(
        filepath=str(args.out / "low.fbx"),
        object_types={"MESH"},
        bake_anim=False,
        use_mesh_modifiers=False,
        path_mode="STRIP",
    )


def main():
    args = options()
    source = load(args.source)
    rig = any(
        o.type == "ARMATURE"
        or o.animation_data
        or (
            o.type == "MESH"
            and (o.data.shape_keys or o.modifiers or o.data.animation_data)
        )
        for o in bpy.context.scene.objects
    )
    if rig and not args.analyze:
        raise ValueError(
            "Rig, animation, modifiers or shape keys detected. Static meshes only."
        )
    stats = {k: topology(o) for k, o in source.items()}
    for k, v in stats.items():
        v["suggested_method"] = recommend(source[k], v)
    issues = ["Rig or animation detected"] if rig else []
    data = {
        "status": "analysis",
        "file": args.source.name,
        "source": stats,
        "issues": issues,
        "before": sum(s["triangles"] for s in stats.values()),
        "attempts": [],
        "blender": bpy.app.version_string,
        "mode": args.mode,
        "feature_factor": args.feature_factor,
        "protection_spheres": args.protect,
        "limit": args.max_tris,
        "max_distance": args.max_distance,
        "max_mask_error": args.max_mask_error,
    }
    if args.analyze:
        args.out.mkdir(parents=True)
        sheets(source.values(), None, args.out)
        write_report(args, data)
        return
    objects, parts = choose(args, source, data)
    args.out.mkdir(parents=True)
    # Snapshot evaluated world positions before flattening parents and serializing.
    vertices = {k: world(o) for k, o in objects.items()}
    export(args, objects)
    low = load(args.out / "low.fbx")
    if set(low) != set(parts):
        raise RuntimeError(f"Roundtrip object mismatch: {set(low) ^ set(parts)}")
    # Keep readback meshes in the fresh scene and import the reference under original names.
    for i, obj in enumerate(low.values()):
        label = f"__readback_{i}__"
        while label in stats:
            label += "_"
        obj.name = label
    existing = set(bpy.context.scene.objects)
    if args.source.suffix.lower() == ".fbx":
        bpy.ops.import_scene.fbx(
            filepath=str(args.source), use_anim=False, use_image_search=False
        )
    else:
        bpy.ops.wm.obj_import(filepath=str(args.source))
    source = {
        o.name: o
        for o in bpy.context.scene.objects
        if o not in existing and o.type == "MESH"
    }
    bpy.context.view_layer.update()
    if set(source) != set(stats):
        raise RuntimeError("Could not match original object names on second import")
    check = True
    for k, o in low.items():
        actual = topology(o)
        eps = max(1e-7, math.hypot(*parts[k]["dimensions"]) * 1e-5)
        actual["roundtrip_geometry"] = all(
            actual[f] == parts[k][f]
            for f in (
                "triangles",
                "vertices",
                "quads",
                "ngons",
                "components",
                "euler",
                "boundary_loops",
            )
        ) and all((a - b).length <= eps for a, b in zip(vertices[k], world(o)))
        if not actual["roundtrip_geometry"]:
            check = False
            issues.append(f"{k}: geometry changed during roundtrip")
        actual.update(
            distance=distance(source[k], o),
            method=parts[k]["method"],
            allocation=parts[k]["allocation"],
        )
        if args.protect:
            actual["protected"] = check_focus(source[k], o, args.protect)
            if actual["protected"]["missing"]:
                issues.append(f"{k}: protected positions missing")
        if args.mode == "quad" and actual["quads"] * 2 != actual["triangles"]:
            issues.append(f"{k}: non-quad faces on readback")
        if k in args.lock:
            actual["lock_verified"] = lock_matches(source[k], o)
            if not actual["lock_verified"]:
                check = False
                issues.append(f"{k}: locked geometry or UVs changed")
        issues.extend(defects(k, stats[k], actual, args))
        parts[k] = actual
    total = sum(s["triangles"] for s in parts.values())
    if total > args.max_tris:
        issues.append("triangle budget exceeded")
    views = sheets(source.values(), low.values(), args.out)
    for v in views:
        if not v["union_pixels"] or (
            args.max_mask_error is not None and v["mask_error"] > args.max_mask_error
        ):
            issues.append(v["name"] + ": silhouette check failed")
    data.update(
        parts=parts,
        views=views,
        after=total,
        roundtrip_ok=check,
        status="review" if issues else "candidate",
    )
    write_report(args, data)


if __name__ == "__main__":
    main()
