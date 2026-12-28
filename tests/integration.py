"""Run from repository root with the system Python and Blender on PATH."""

import base64
import hashlib
import json
import struct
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


def check_viewer(folder, counts):
    text = (folder / "review.html").read_text(encoding="utf8")
    assert "https://" not in text and "<script src=" not in text
    data = json.loads(
        text.split('<script id="payload" type="application/json">')[1].split(
            "</script>"
        )[0]
    )
    assert len(data["meshes"]) == len(counts)
    for payload, count in zip(data["meshes"], counts):
        raw = base64.b64decode(payload, validate=True)
        nv, nt = struct.unpack_from("<II", raw)
        assert nt == count and len(raw) == 8 + nv * 28 + nt * (8 if nv <= 65535 else 16)
        assert nv > 0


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

    analysis = job("plan", "prop.fbx", "--analyze", "--viewer")
    check_viewer(tmp / "plan", [analysis["before"]])
    assert analysis["status"] == "analysis" and not (tmp / "plan/low.fbx").exists()
    assert len(analysis["source"]) == 4
    assert (tmp / "plan/source.png").is_file()
    assert all("suggested_method" in item for item in analysis["source"].values())
    assert "exists" in job("plan", "prop.fbx", "--analyze", ok=False).lower()
    for name, file, budget, args in [
        ("plate", "plate.fbx", 100, []),
        ("rock", "rock.fbx", 680, []),
        ("obj", "rock.obj", 800, ["--mode", "fast"]),
        ("prop", "prop.fbx", 2000, ["--lock", "Trigger", "--viewer"]),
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
        assert all(
            p["roundtrip_geometry"] and p["roundtrip_faces"]
            for p in data["parts"].values()
        )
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
            check_viewer(folder, [data["before"], data["after"]])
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
    assert "folded_before_repair" in q
    assert quad["status"] == "review" or (
        quad["after"] <= 1800 and q["folded_quads"] == 0
    )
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
    adaptive = job(
        "adaptive",
        "rock.fbx",
        "--mode",
        "adaptive",
        "--max-tris",
        1000,
        "--protect",
        0,
        0,
        0.31,
        0.1,
    )
    assert adaptive["status"] == "candidate" and len(adaptive["attempts"]) == 3
    assert adaptive["parts"]["Rock"]["protected"]["missing"] == 0
    assert len({row["feature_factor"] for row in adaptive["attempts"]}) == 3
    assert all("quality_loss" in row for row in adaptive["attempts"])
    guided = job(
        "guided",
        "rock.fbx",
        "--mode",
        "guided",
        "--viewer",
        "--guide",
        0,
        0,
        0.31,
        0.14,
        "--max-tris",
        1800,
    )
    check_viewer(tmp / "guided", [guided["before"], guided["after"]])
    cage = guided["parts"]["Rock"]
    assert cage["quads"] * 2 == guided["after"] and guided["roundtrip_ok"]
    assert len(guided["attempts"]) == 3 and cage["guide_error"]["samples"] > 0
    assert (
        cage["bands_verified"]
        and len(cage["bands"]) == 1
        and guided["status"] == "candidate"
    ), guided["issues"]
    # A sphere around just one source vertex cannot support a strip.
    partial = job(
        "partial",
        "mirror.fbx",
        "--mode",
        "guided",
        "--guide",
        0,
        0,
        0.5,
        0.001,
        "--max-tris",
        960,
    )
    assert partial["status"] == "review" and partial["parts"]["Mirror"][
        "missing_guides"
    ] == [0]
    assert not partial["parts"]["Mirror"]["bands_verified"]
    assert "guide" in job(
        "unguided", "rock.fbx", "--mode", "guided", "--max-tris", 1800, ok=False
    )
    assert (
        "portrait"
        in job("nonface", "rock.fbx", "--analyze", "--portrait", ok=False).lower()
    )
    assert not (tmp / "nonface").exists()
    assert "portrait" in job(
        "conflict",
        "rock.fbx",
        "--max-tris",
        1000,
        "--portrait",
        "--protect",
        0,
        0,
        0.31,
        0.1,
        ok=False,
    )
    assert "symmetry" in job(
        "mixed-sym",
        "rock.fbx",
        "--max-tris",
        1000,
        "--symmetry",
        "X",
        "--local",
        0,
        0,
        0.31,
        0.1,
        ok=False,
    )
    assert "one mesh" in job(
        "multi-face", "prop.fbx", "--analyze", "--portrait", ok=False
    )
    assert "no vertices" in job(
        "miss",
        "rock.fbx",
        "--mode",
        "guided",
        "--guide",
        50,
        0,
        0,
        0.01,
        "--max-tris",
        1200,
        ok=False,
    )
    local_plan = job("local-plan", "rock.fbx", "--analyze", "--local", 0, 0, 0.3, 0.30)
    assert local_plan["local_plan"]["fixed_faces"] > 3000
    assert job("mirror-plan", "mirror.fbx", "--analyze", "--symmetry", "X")["symmetry"][
        "verified"
    ]
    for flag in ("--guide", "--local"):
        assert flag in job(
            "invalid" + flag, "rock.fbx", "--max-tris", 800, flag, 0, 0, 0, -1, ok=False
        )
    local = job("local", "rock.fbx", "--max-tris", 4650, "--local", 0, 0, 0.3, 0.30)
    assert local["after"] <= 4650 and local["status"] == "candidate", local["issues"]
    exterior = local["parts"]["Rock"]["exterior"]
    assert exterior["checked_faces"] > 3000 and exterior["verified"]
    impossible = job(
        "limited", "rock.fbx", "--max-tris", 100, "--local", 0, 0, 0.3, 0.2
    )
    assert impossible["status"] == "review" and impossible["after"] > 100
    assert impossible["parts"]["Rock"]["exterior"]["verified"]
    region = job(
        "quad-local", "mirror.fbx", "--max-tris", 1960, "--local", 0, 0, 0.35, 0.40
    )
    assert (
        region["status"] == "candidate"
        and region["parts"]["Mirror"]["exterior"]["verified"]
    ), region["issues"]
    assert region["parts"]["Mirror"]["quads"] > 700
    mirror = job("symmetry", "mirror.fbx", "--max-tris", 1260, "--symmetry", "X")
    assert (
        mirror["parts"]["Mirror"]["symmetry"]["verified"]
        and mirror["status"] == "candidate"
    ), mirror["issues"]
    strict_mirror = job(
        "mirror-rebuild", "mirror.fbx", "--max-tris", 850, "--symmetry", "X"
    )
    assert strict_mirror["status"] == "candidate" and strict_mirror["after"] <= 850, (
        strict_mirror["issues"]
    )
    assert strict_mirror["parts"]["Mirror"]["symmetry"]["verified"]
    assert (
        "symmetr"
        in job(
            "asym", "rock.fbx", "--max-tris", 1800, "--symmetry", "X", ok=False
        ).lower()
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
