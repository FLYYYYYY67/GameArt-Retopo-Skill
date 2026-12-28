"""Optional offline regression for two specific CC0 source files. See examples/README.md."""

import argparse
import hashlib
import json
from pathlib import Path

from integration import ROOT, SCRIPTS, check_viewer, run


def run_case(source, out, before, *options):
    log = run(SCRIPTS / "retopo.py", source, "--out", out, "--viewer", *options)
    assert "RETOPO_RESULT " in log, log
    data = json.loads((out / "report.json").read_text(encoding="utf8"))
    assert data["before"] == before
    if "--portrait" in options:
        assert (out / "guides.png").is_file()
        a, b, nose, mouth = data["portrait"]["spheres"]
        assert a[0] < nose[0] < b[0] and min(a[2], b[2]) > nose[2] > mouth[2]
    if "--analyze" in options:
        assert data["status"] == "analysis" and not (out / "low.fbx").exists()
        check_viewer(out, [before])
    else:
        assert data["status"] == "candidate" and not data["issues"], (
            out,
            data["issues"],
        )
        assert data["roundtrip_ok"] and 0 < data["after"] <= data["limit"] < before
        check_viewer(out, [before, data["after"]])
        part = next(iter(data["parts"].values()))
        assert part["roundtrip_faces"] and part["intersection_pairs"] == 0
        if data["mode"] in ("guided", "quad"):
            assert part["quads"] * 2 == data["after"] and not part["folded_quads"]
        if data["mode"] == "guided":
            assert part["bands_verified"] and not part["missing_guides"]
            assert sorted(b["guide"] for b in part["bands"]) == [0, 1, 2, 3]
            assert all(len(b["loops"]) >= 2 for b in part["bands"])
            assert len(data["attempts"]) == 3
            assert "CAGE PASS" in run(ROOT / "tests/check_cage.py", out)
        if data["protection_spheres"]:
            assert part["protected"]["count"] > 0 and not part["protected"]["missing"]
        if data["local_spheres"]:
            assert (
                part["exterior"]["verified"] and part["exterior"]["checked_faces"] > 0
            )
        print(
            out.name,
            data["after"],
            "tris",
            round(part["distance"]["p95"] * 1000, 3),
            "mm P95",
            flush=True,
        )
    return data


def regression(sources, out):
    lion = sources / "lion_head.fbx"
    bust = sources / "marble_bust_01.fbx"
    original = {p: hashlib.sha256(p.read_bytes()).digest() for p in (lion, bust)}
    out.mkdir(parents=True, exist_ok=False)
    run(ROOT / "examples/prepare_lion.py", lion, out / "lion.fbx")
    summary = {}
    for key, source, before, collapse_cap, quad_cap in (
        ("lion", out / "lion.fbx", 46880, 6200, 6614),
        ("bust", bust, 17456, 4600, 5710),
    ):
        analysis = run_case(
            source, out / (key + "-plan"), before, "--analyze", "--portrait"
        )
        for kind, cap, options in [
            ("balanced", collapse_cap, ["--feature-factor", 0.0001]),
            ("auto", collapse_cap, ["--portrait"]),
            ("quad", quad_cap, ["--mode", "quad", "--quad-seed", 3]),
            ("guided", quad_cap, ["--mode", "guided", "--portrait", "--quad-seed", 3]),
        ]:
            name = key + "-" + kind
            d = run_case(source, out / name, before, "--max-tris", cap, *options)
            if "--portrait" in options:
                assert d["portrait"] == analysis["portrait"]
            p = next(iter(d["parts"].values()))
            summary[name] = {
                "triangles": d["after"],
                "limit": cap,
                "p95": p["distance"]["p95"],
                "worst_mask": max(v["mask_error"] for v in d["views"]),
                "loops": sum(len(b["loops"]) for b in p.get("bands", [])),
            }
    run_case(
        out / "lion.fbx",
        out / "lion-local",
        46880,
        "--max-tris",
        44500,
        "--feature-factor",
        0.0001,
        "--local",
        0,
        -0.12,
        0.10,
        0.17,
    )
    assert all(
        hashlib.sha256(p.read_bytes()).digest() == h for p, h in original.items()
    )
    (out / "summary.json").write_text(
        json.dumps(summary, indent=2) + "\n", encoding="utf8"
    )
    print("SCULPTURES PASS")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "sources",
        type=Path,
        help="Folder with original lion_head.fbx and marble_bust_01.fbx",
    )
    parser.add_argument("out", type=Path, help="New output directory")
    args = parser.parse_args()
    regression(args.sources.resolve(), args.out.resolve())
