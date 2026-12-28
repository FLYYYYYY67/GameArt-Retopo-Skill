"""Build and verify static game mesh candidates in headless Blender."""

import argparse
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parent))
from constraints import (
    exterior,
    exterior_check,
    guide_error,
    rebuild_symmetry,
    restore_exterior,
    symmetry_check,
)
from fitting import RemeshFailure, quadriflow
from guides import draw_guides, portrait
from patches import bands_verified, quad_quality
from preview import sheets
from reporting import write_report
from topology import (
    check_focus,
    distance,
    distribute,
    focus_vertices,
    lock_matches,
    rebuild,
    recommend,
    ring_layout,
    simplify,
    topology,
    world,
)
from viewer import write_viewer


def options():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    action = parser.add_mutually_exclusive_group(required=True)
    action.add_argument("--analyze", action="store_true")
    parser.add_argument(
        "--viewer",
        action="store_true",
        help="Embed geometry in an offline local review.html",
    )
    action.add_argument("--max-tris", type=int)
    parser.add_argument(
        "--mode", choices=["game", "fast", "quad", "adaptive", "guided"]
    )
    parser.add_argument("--lock", action="append", default=[], metavar="OBJECT")
    parser.add_argument("--auto-rings", action="store_true")
    parser.add_argument("--rings", action="append", default=[], metavar="OBJECT")
    parser.add_argument(
        "--weight", action="append", default=[], metavar="OBJECT=NUMBER"
    )
    for flag in ("--protect", "--guide", "--local"):
        parser.add_argument(
            flag,
            type=float,
            nargs=4,
            metavar=("X", "Y", "Z", "R"),
            action="append",
            default=[],
        )
    parser.add_argument(
        "--portrait",
        action="store_true",
        help="Find eye, nose and mouth guides on an upright frontal sculpt facing -Y",
    )
    parser.add_argument(
        "--symmetry",
        choices=["X", "Y", "Z"],
        help="Require reflection about the local origin",
    )
    parser.add_argument("--quad-seed", type=int, default=0)
    parser.add_argument("--feature-factor", type=float)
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
    args.mode = args.mode or ("adaptive" if args.portrait else "game")
    args.labels = []
    for flag in ("protect", "guide", "local"):
        if any(
            not all(map(math.isfinite, zone)) or zone[3] <= 0
            for zone in getattr(args, flag)
        ):
            raise ValueError(f"Invalid --{flag} sphere")
    if args.portrait and (
        args.protect or args.guide or args.local or args.symmetry or args.mode == "quad"
    ):
        raise ValueError(
            "--portrait needs a single front-facing mesh without manual regions or symmetry. Use guided for quads."
        )
    if args.mode == "guided" and not (args.guide or args.portrait):
        raise ValueError("Guided mode requires --guide or --portrait")
    if args.guide and args.mode != "guided":
        raise ValueError("--guide requires guided mode")
    if args.symmetry and (args.protect or args.local):
        raise ValueError("--symmetry cannot be combined with regional edits")
    if args.mode in ("quad", "guided") and (
        args.feature_factor is not None or args.protect or args.local or args.symmetry
    ):
        raise ValueError("Quad mode does not accept edge collapse options")
    if not 0 <= args.quad_seed <= 1000000 or (
        args.quad_seed and args.mode not in ("quad", "guided")
    ):
        raise ValueError(
            "--quad-seed requires quad or guided mode and a seed between 0 and 1000000"
        )
    if args.feature_factor is None:
        args.feature_factor = 0.0001 if args.mode == "adaptive" else 10.0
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


def plan(args, source, stats):
    sizes = {k: v["triangles"] for k, v in stats.items()}
    if (args.protect or args.local or args.symmetry) and (
        len(source) != 1
        or args.rings
        or args.lock
        or args.auto_rings
        or args.mode == "quad"
        or args.max_tris >= sum(sizes.values())
    ):
        raise ValueError(
            "Protection, local editing or symmetry requires single-object edge collapse with a reduced budget"
        )
    if (
        args.symmetry
        and not symmetry_check(next(iter(source.values())), args.symmetry)["verified"]
    ):
        raise ValueError(
            "Input lacks the requested local-axis symmetry in positions or faces"
        )
    if args.mode in ("quad", "guided"):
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
        if args.mode == "guided":
            if args.max_tris > 50000:
                raise ValueError("Guided mode supports at most 50,000 output triangles")
            focus_vertices(next(iter(source.values())), args.guide)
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


def verify_constraints(args, key, source, obj, part):
    issues = []
    if args.protect:
        part["protected"] = check_focus(source, obj, args.protect)
        if part["protected"]["missing"]:
            issues.append(f"{key}: protected positions missing")
    if args.local:
        part["exterior"] = exterior_check(source, obj, args.local)
        if not part["exterior"]["verified"]:
            issues.append(
                f"{key}: exterior positions, face loops, material indices or UVs changed"
            )
    if args.symmetry:
        part["symmetry"] = symmetry_check(obj, args.symmetry)
        if not part["symmetry"]["verified"]:
            issues.append(f"{key}: symmetry check failed")
    if args.mode in ("quad", "guided"):
        if part["quads"] * 2 != part["triangles"]:
            issues.append(f"{key}: non-quad faces")
        part.update(quad_quality(obj))
        if part["folded_quads"]:
            issues.append(f"{key}: folded quad corners = {part['folded_quads']}")
    if args.mode == "guided":
        bands = part["bands"]
        part["guide_error"] = guide_error(source, obj, args.guide)
        part["bands_verified"] = bands_verified(obj, bands)
        part["missing_guides"] = sorted(
            set(range(len(args.guide))) - {row["guide"] for row in bands}
        )
        if not part["bands_verified"] or part["missing_guides"]:
            issues.append(f"{key}: incomplete or invalid guide bands")
    return issues


def trial_settings(args, attempt):
    scale = (1.0, 0.2, 5.0)[attempt - 1] if args.mode == "adaptive" else 1.0
    return {
        "symmetry_retry": attempt - 1 if args.symmetry else 0,
        "quad_seed": args.quad_seed + attempt - 1
        if args.mode in ("quad", "guided")
        else None,
        "guide_strength": (1.0, 1.6, 0.65)[attempt - 1]
        if args.mode == "guided"
        else None,
        "feature_factor": min(1000.0, args.feature_factor * scale),
    }


def quality_loss(stats, parts):
    """Lower is better. Normalize distances by each original bounding diagonal."""
    losses = []
    for key, part in parts.items():
        diagonal = max(1.0e-10, math.hypot(*stats[key]["dimensions"]))
        d = part["distance"]
        guide = part.get("guide_error", {}).get("p95", 0)
        thin = part["thin_triangles"] / part["triangles"]
        losses.append((d["p95"] + 0.2 * d["max"] + guide) / diagonal + 0.02 * thin)
    return max(losses)


def build(args, source, stats, targets, layouts, refine, trial):
    meshes, parts, issues = {}, {}, []
    for key, original in source.items():
        tmp = original.copy()
        tmp.data = original.data.copy()
        bpy.context.scene.collection.objects.link(tmp)
        meshes[key] = tmp
        metadata = {}
        method = "locked" if key in args.lock else "unchanged"
        if method != "locked" and targets[key] < stats[key]["triangles"]:
            if args.mode in ("quad", "guided"):
                method = "guided" if args.guide else "quadriflow"
                try:
                    metadata = quadriflow(
                        original,
                        tmp,
                        targets[key],
                        trial["quad_seed"],
                        args.guide,
                        trial["guide_strength"],
                        args.labels,
                    )
                except RemeshFailure:
                    discard(meshes)
                    raise
            elif key in layouts:
                method = "rings"
                old = tmp.data
                rebuild(tmp, layouts[key], targets[key])
                bpy.data.meshes.remove(old)
            else:
                planar = (
                    not (args.protect or args.local or args.symmetry)
                    and args.mode == "game"
                    and stats[key]["flat_fraction"] > 0.15
                )
                method = "planar+collapse" if planar else "collapse"
                simplify(
                    tmp,
                    targets[key],
                    planar,
                    refine.get(key, []),
                    trial["feature_factor"],
                    args.protect,
                    exterior(original, args.local)[2] if args.local else (),
                    args.symmetry,
                )
                if args.local:
                    restore_exterior(original, tmp, args.local)
                    method = "local-collapse"
                if (
                    args.symmetry
                    and trial["symmetry_retry"]
                    and not symmetry_check(tmp, args.symmetry)["verified"]
                ):
                    rebuild_symmetry(tmp, args.symmetry, trial["symmetry_retry"] == 2)
                    method = "collapse+mirror"
        bpy.context.view_layer.update()
        part = topology(tmp)
        part.update(
            method=method, allocation=targets[key], distance=distance(original, tmp)
        )
        part.update(metadata)
        issues.extend(verify_constraints(args, key, original, tmp, part))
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
        trial = trial_settings(args, attempt)
        try:
            meshes, parts, issues = build(
                args, source, stats, targets, layouts, refine, trial
            )
        except RemeshFailure as exc:
            data["attempts"].append(
                {"round": attempt, **trial, "issues": [str(exc)], "targets": targets}
            )
            continue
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
        loss = quality_loss(stats, parts)
        bands = sum(len(p.get("bands", [])) for p in parts.values())
        grids = sum(
            row["kind"] == "frontal_grid"
            for p in parts.values()
            for row in p.get("bands", [])
        )
        compare = args.mode in ("adaptive", "guided")
        score = (
            total > args.max_tris,
            len(issues),
            -bands,
            -grids,
            mask_error if mask_error is not None else 0,
            max_dist if args.max_distance is not None else 0,
            loss if compare else max(errors.values()),
            sum(errors.values()),
        )
        data["attempts"].append(
            {
                "round": attempt,
                **trial,
                "quality_loss": loss,
                "band_count": bands,
                "grid_count": grids,
                "folded_quads": sum(p.get("folded_quads", 0) for p in parts.values()),
                "warped_quads": sum(p.get("warped_quads", 0) for p in parts.values()),
                "max_p95": max(p["distance"]["p95"] for p in parts.values()),
                "thin_triangles": sum(p["thin_triangles"] for p in parts.values()),
                "guide_p95": max(
                    (p.get("guide_error", {}).get("p95", 0) for p in parts.values()),
                    default=0,
                ),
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
        if (not issues and not compare) or attempt == 3:
            break
        if compare:
            # Try different density/crease settings independently at the same budget.
            continue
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
    if best is None:
        raise RuntimeError("All remesh attempts failed: " + str(data["attempts"]))
    _, objects, parts, data["selected"] = best
    data["feature_factor"] = data["attempts"][data["selected"] - 1]["feature_factor"]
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
    detection = None
    if args.portrait:
        if len(source) != 1:
            raise ValueError("--portrait requires one mesh")
        detection, projection = portrait(next(iter(source.values())))
        args.labels = detection["labels"]
        if args.mode == "guided":
            args.guide = detection["spheres"]
        else:
            args.protect = detection["spheres"]
    data = {
        "portrait": detection,
        "guide_spheres": args.guide,
        "local_spheres": args.local,
        "symmetry_axis": args.symmetry,
        "status": "analysis",
        "file": args.source.name,
        "source": stats,
        "issues": issues,
        "before": sum(s["triangles"] for s in stats.values()),
        "attempts": [],
        "blender": bpy.app.version_string,
        "mode": args.mode,
        "base_feature_factor": args.feature_factor,
        "feature_factor": args.feature_factor,
        "protection_spheres": args.protect,
        "limit": args.max_tris,
        "max_distance": args.max_distance,
        "max_mask_error": args.max_mask_error,
    }
    if args.analyze and (args.local or args.protect or args.guide or args.symmetry):
        if len(source) != 1:
            raise ValueError("Region and symmetry checks require one object")
        obj = next(iter(source.values()))
        if args.local:
            _, faces, frozen = exterior(obj, args.local)
            data["local_plan"] = {
                "fixed_vertices": len(frozen),
                "fixed_faces": len(faces),
            }
        if args.protect or args.guide:
            data["region_vertices"] = len(
                focus_vertices(obj, args.protect or args.guide)
            )
        if args.symmetry:
            data["symmetry"] = symmetry_check(obj, args.symmetry)
            if not data["symmetry"]["verified"]:
                issues.append("Input lacks the requested local-axis symmetry")
    if not args.analyze:
        objects, parts = choose(args, source, data)
    args.out.mkdir(parents=True)
    if detection:
        draw_guides(args.out / "guides.png", detection, projection)
    if args.analyze:
        sheets(source.values(), None, args.out)
        if args.viewer:
            write_viewer(args.out, source, None, data)
        write_report(args, data)
        return
    # Snapshot evaluated world positions before flattening parents and serializing.
    vertices = {k: world(o) for k, o in objects.items()}
    loops = {k: [p.vertices[:] for p in o.data.polygons] for k, o in objects.items()}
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
        actual["roundtrip_faces"] = len(loops[k]) == len(o.data.polygons) and all(
            a == b.vertices[:] for a, b in zip(loops[k], o.data.polygons)
        )
        actual["roundtrip_geometry"] &= actual["roundtrip_faces"]
        if not actual["roundtrip_geometry"]:
            check = False
            issues.append(f"{k}: geometry changed during roundtrip")
        actual.update(
            distance=distance(source[k], o),
            method=parts[k]["method"],
            allocation=parts[k]["allocation"],
        )
        if args.mode == "quad":
            actual["folded_before_repair"] = parts[k]["folded_before_repair"]
        if args.mode == "guided":
            actual.update(
                bands=parts[k]["bands"], base_quad_target=parts[k]["base_quad_target"]
            )
        issues.extend(verify_constraints(args, k, source[k], o, actual))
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
    if args.viewer:
        write_viewer(args.out, source, low, data)
    write_report(args, data)


if __name__ == "__main__":
    main()
