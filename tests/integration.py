"""Run from repository root with the system Python and Blender on PATH."""

import hashlib
import json
import subprocess
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "retopo-for-baking" / "scripts"
BLENDER = [
    "blender",
    "-b",
    "--factory-startup",
    "--disable-autoexec",
    "--python-exit-code",
    "1",
    "-P",
]


def run(script, *args, ok=True):
    result = subprocess.run(
        [*BLENDER, script, "--", *map(str, args)],
        check=False,
        capture_output=True,
        text=True,
        timeout=240,
    )
    assert (result.returncode == 0) == ok, result.stdout + result.stderr
    return result.stdout + result.stderr


def suite(tmp):
    assert "GEOMETRY PASS" in run(ROOT / "tests/check_geometry.py")
    run(ROOT / "tests/fixtures.py", tmp)
    assert "empty" in run(ROOT / "tests/fixtures.py", tmp, ok=False).lower()
    original = {p: hashlib.sha256(p.read_bytes()).digest() for p in tmp.iterdir()}

    def job(name, filename, *args, ok=True):
        dest = tmp / name
        log = run(SCRIPTS / "retopo.py", tmp / filename, "--out", dest, *args, ok=ok)
        if not ok:
            return log
        assert "RETOPO_RESULT " in log
        return json.loads((dest / "report.json").read_text(encoding="utf8"))

    analysis = job("plan", "prop.fbx", "--analyze")
    assert analysis["status"] == "analysis" and not (tmp / "plan/low.fbx").exists()
    assert len(analysis["source"]) == 4
    assert (tmp / "plan/source.png").is_file()
    assert all("suggested_method" in item for item in analysis["source"].values())
    assert "exists" in job("plan", "prop.fbx", "--analyze", ok=False).lower()
    for name, file, budget, args in [
        ("plate", "plate.fbx", 100, []),
        ("rock", "rock.fbx", 680, []),
        ("obj", "rock.obj", 800, ["--mode", "fast"]),
        ("prop", "prop.fbx", 2000, ["--lock", "Trigger"]),
        ("bore", "bore.fbx", 384, ["--auto-rings"]),
        (
            "beast",
            "beast.fbx",
            4200,
            ["--rings", "FangL", "--rings", "FangR", "--weight", "Jaw=2"],
        ),
    ]:
        data = job(name, file, "--max-tris", budget, *args)
        folder = tmp / name
        print(
            name,
            data["status"],
            data["before"],
            data["after"],
            data["issues"],
            flush=True,
        )
        assert (
            data["status"] == "candidate" and data["after"] <= budget < data["before"]
        )
        assert data["roundtrip_ok"] and data["after"] > 0
        assert all(p["roundtrip_geometry"] for p in data["parts"].values())
        assert data["views"] and all(0 <= v["mask_error"] <= 1 for v in data["views"])
        assert data["parts"] and data["attempts"]
        for f in (
            "low.blend",
            "low.fbx",
            "report.md",
            "compare.png",
            "wire.png",
            "heat.png",
        ):
            assert (folder / f).stat().st_size > 100, f
        log = run(SCRIPTS / "audit_fbx.py", folder / "low.fbx", "--max-tris", budget)
        audit = json.loads(log.split("RETOPO_AUDIT ")[1].splitlines()[0])
        assert not audit["over_budget"] and audit["total_triangles"] == data["after"]
        if name == "plate":
            assert data["parts"]["Plate"]["method"] == "planar+collapse"
        if name == "prop":
            assert data["parts"]["Trigger"]["method"] == "locked"
            assert data["parts"]["Trigger"]["lock_verified"]
            assert data["parts"]["Trigger"]["distance"]["max"] < 1e-5
        if name == "bore":
            assert data["parts"]["Bore"]["method"] == "rings"
            assert data["parts"]["Bore"]["quads"] > 0
            assert data["parts"]["Bore"]["euler"] == 0
            assert data["parts"]["Bore"]["boundary_edges"] == 0
        if name == "beast":
            assert data["parts"]["FangL"]["method"] == "rings"
    quad = job(
        "quadriflow", "rock.fbx", "--mode", "quad", "--max-tris", 1800, "--quad-seed", 1
    )
    q = quad["parts"]["Rock"]
    assert q["method"] == "quadriflow" and 0 < q["quads"] * 2 == quad["after"]
    assert quad["status"] == "review" or quad["after"] <= 1800
    assert "single mesh" in job(
        "mixed", "prop.fbx", "--max-tris", 1800, "--mode", "quad", ok=False
    )
    protected = job(
        "focus",
        "rock.fbx",
        "--max-tris",
        1000,
        "--feature-factor",
        0.0001,
        "--protect",
        0,
        0,
        0.31,
        0.1,
    )
    assert protected["feature_factor"] == 0.0001
    result = protected["parts"]["Rock"]["protected"]
    assert result["count"] > 0 and result["missing"] == 0
    assert "no vertices" in job(
        "outside", "rock.fbx", "--max-tris", 700, "--protect", 10, 10, 10, 0.1, ok=False
    )
    assert "feature-factor" in job(
        "badfactor", "rock.fbx", "--max-tris", 700, "--feature-factor", "nan", ok=False
    )
    assert job("rigplan", "joint.fbx", "--analyze")["issues"]
    assert "rig" in job("rig", "joint.fbx", "--max-tris", 500, ok=False).lower()
    assert "Missing" in job(
        "bad", "prop.fbx", "--max-tris", 2000, "--lock", "Missing", ok=False
    )
    assert (
        "budget"
        in job(
            "tiny", "prop.fbx", "--max-tris", 10, "--lock", "Trigger", ok=False
        ).lower()
    )
    assert "max-tris" in job("none", "prop.fbx", ok=False)
    strict = job("strict", "rock.fbx", "--max-tris", 100, "--max-distance", 0.000001)
    assert strict["status"] == "review" and strict["issues"]
    assert len(strict["attempts"]) > 1
    assert "Rock" in strict["attempts"][1]["refine"]
    assert len(strict["parts"]["Rock"]["distance"]["peak_world"]) == 3
    assert (
        strict["parts"]["Rock"]["distance"]["max"]
        <= strict["attempts"][0]["max_distance"] + 1e-6
    )
    mask = job("mask", "rock.fbx", "--max-tris", 180, "--max-mask-error", 0)
    assert mask["status"] == "review" and len(mask["attempts"]) > 1
    assert mask["attempts"][0]["max_mask_error"] > 0
    assert all(
        hashlib.sha256(p.read_bytes()).digest() == h for p, h in original.items()
    )
    print("PASS", flush=True)


if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as directory:
        suite(Path(directory))
