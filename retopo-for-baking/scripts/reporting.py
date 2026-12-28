"""Markdown review sheets and machine-readable job results."""

import json

import bpy


def verdict(passed):
    return "通过" if passed else "待复核"


def details(args, data):
    rows = []
    if len(data["attempts"]) > 1:
        rows += [
            "## 候选比较",
            "",
            "|轮次|三角面|最大 P95|薄长三角面数|相交与其他检查|",
            "|---:|---:|---:|---:|---|",
        ]
        for trial in data["attempts"]:
            turn = trial["round"]
            mark = " ✓" if turn == data["selected"] else ""
            notes = "、".join(trial["issues"]) or "通过"
            if "triangles" not in trial:
                rows.append(f"|{turn}|—|—|—|{notes}|")
                continue
            rows.append(
                f"|{turn}{mark}|{trial['triangles']}|{trial['max_p95']:.6g}|{trial['thin_triangles']}|{notes}|"
            )
        rows += [
            "",
            "各轮指标在导出前测量。最大 P95 取所有零件中最高的双向采样距离第 95 百分位。最终判定以回读为准。",
            "",
        ]
    for name, p in data["parts"].items():
        if "protected" in p:
            rows += [
                f"- {name} 保护区共 {p['protected']['count']} 个源顶点，回读缺失 {p['protected']['missing']} 个。"
            ]
        if "exterior" in p:
            e = p["exterior"]
            rows += [
                f"- {name} 外围 {e['checked_faces']} 个面，位置、面连接、材质槽索引与 UV 检查{verdict(e['verified'])}。"
            ]
        if "symmetry" in p:
            sym = p["symmetry"]
            rows += [
                f"- {name} 局部 {sym['axis']} 轴镜像检查{verdict(sym['verified'])}，{sym['unmatched_faces']} 个面没有镜像。"
            ]
        if "folded_quads" in p:
            rows += [
                f"- {name} 有 {p['warped_quads']} 个四边面角点法线偏离面法线超过 60°，其中 {p['folded_quads']} 个达到或超过 90°。"
            ]
        if "bands" in p:
            rows += [
                "",
                "## 引导区域回读",
                "",
                f"球内源顶点到低模的距离 P95 为 {p['guide_error']['p95']:.6g}，共 {p['guide_error']['samples']} 个采样点。",
                "",
                "|引导区域|方法|闭合边环数|每圈边数|",
                "|---|---|---:|---:|",
            ]
            for item in p["bands"]:
                method = (
                    "多圈与网格封口" if item["kind"] == "frontal_grid" else "局部内插"
                )
                rows.append(
                    f"|{item['label']}|{method}|{len(item['loops'])}|{len(item['loops'][0])}|"
                )
            for index in p["missing_guides"]:
                label = args.labels[index] if args.labels else f"guide_{index + 1:02d}"
                rows.append(f"|{label}|未生成|0|0|")
            rows += [
                "",
                f"已生成环带的面连接检查{verdict(p['bands_verified'])}。在 low.blend 的顶点组中按 Band_ 前缀选取各圈。",
            ]
    return rows + [""]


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
    if "viewer" in data:
        rows += [
            "[打开离线三维对照页](review.html) · 页面内嵌模型几何，请按原资产授权范围保存和分享。",
            "",
        ]
    if data.get("portrait"):
        rows += [
            "## 正面五官定位",
            "",
            "青色为双眼，橙色为鼻部，红色为嘴部。按深度和法线变化估计，制作前请核对位置。",
            "",
            "![正面定位](guides.png)",
            "",
            "|区域|X|Y|Z|半径|",
            "|---|---:|---:|---:|---:|",
        ]
        for label, zone in zip(data["portrait"]["labels"], data["portrait"]["spheres"]):
            rows.append(f"|{label}|" + "|".join(f"{n:.6f}" for n in zone) + "|")
        rows += [""]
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
            *details(args, data),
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
        if "region_vertices" in data:
            rows.append(f"- 区域内共 {data['region_vertices']} 个源顶点。")
        if "local_plan" in data:
            rows.append(
                f"- 局部返工需保留 {data['local_plan']['fixed_faces']} 个外围面。"
            )
        if "symmetry" in data:
            rows.append(
                f"- 局部 {args.symmetry} 轴镜像检查 · {verdict(data['symmetry']['verified'])}"
            )
        rows += ["", "![输入四视图](source.png)"]
    if args.mode in ("quad", "guided") and not args.analyze:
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
