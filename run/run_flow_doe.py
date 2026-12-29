"""
Flow-condition DOE orchestrator for OpenFOAM 14 radiator tube simulations.

Separates flow conditions (Re, Pr, laminar vs. RAS kOmegaSST) from geometry
generation (``geometry/run_doe.py``). Meshes each geometry once and reuses
``constant/polyMesh`` across Reynolds/Prandtl sweeps.

Usage (inside WSL Ubuntu with OpenFOAM 14 sourced):
    # Full master sweep over geometries in geometry/generated/
    python3 run/run_flow_doe.py --mode master --run

    # Analytical correlation / validation suite (FD Re=100 Pr=1 + laminar dev)
    python3 run/run_flow_doe.py --mode correlation --run

    # Single geometry + flow condition
    python3 run/run_flow_doe.py --geom mdoe_shape_circle_10mm_smooth --re 500 --laminar --run
"""

from __future__ import annotations

import argparse
import json
import shutil
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class FlowCondition:
    label: str
    re: float
    pr: float | None = None
    laminar: bool = False


MASTER_FLOW_CONDITIONS: list[FlowCondition] = [
    FlowCondition("re500_lam", re=500.0, laminar=True),
    FlowCondition("re1000_lam", re=1000.0, laminar=True),
    FlowCondition("re1500_lam", re=1500.0, laminar=True),
    FlowCondition("re2000_lam", re=2000.0, laminar=True),
    FlowCondition("re3500_sst", re=3500.0, laminar=False),
    FlowCondition("re5k_sst", re=5000.0, laminar=False),
    FlowCondition("re7500_sst", re=7500.0, laminar=False),
    FlowCondition("re10k_sst", re=10000.0, laminar=False),
    FlowCondition("re15k_sst", re=15000.0, laminar=False),
    FlowCondition("re20k_sst", re=20000.0, laminar=False),
]

CORRELATION_FLOW_CONDITIONS: list[FlowCondition] = [
    FlowCondition("re100_pr1_lam", re=100.0, pr=1.0, laminar=True),
    FlowCondition("re500_lam", re=500.0, laminar=True),
    FlowCondition("re1000_lam", re=1000.0, laminar=True),
    FlowCondition("re2000_lam", re=2000.0, laminar=True),
]


def _run_cmd(cmd: str) -> None:
    res = subprocess.run(["bash", "-lc", cmd], text=True)
    if res.returncode != 0:
        raise RuntimeError(f"Command failed (exit {res.returncode}): {cmd}")


def ensure_mesh(geom_dir: Path, mesh_case_dir: Path, run: bool) -> None:
    if (mesh_case_dir / "constant" / "polyMesh" / "points").exists():
        return
    meta = json.loads((geom_dir / "case_meta.json").read_text(encoding="utf-8"))
    inner_h = meta["tube"]["inner_height"]
    mesh_flags = " --cell-size-mm 0.25 --n-layers 5" if inner_h <= 2.0 else ""
    cmd = (
        f"source /opt/openfoam14/etc/bashrc && "
        f"python3 mesh/generate_mesh.py '{geom_dir}' --out '{mesh_case_dir}'{mesh_flags}"
    )
    if run:
        cmd += " --run"
    _run_cmd(cmd)


def run_case(
    geom_dir: Path,
    case_dir: Path,
    mesh_source_dir: Path,
    cond: FlowCondition,
    end_time: int,
    n_procs: int,
    run: bool,
) -> None:
    meta_path = geom_dir / "case_meta.json"
    if not meta_path.exists():
        raise FileNotFoundError(f"Missing {meta_path}")

    if case_dir != mesh_source_dir and not (case_dir / "constant" / "polyMesh" / "points").exists():
        src_mesh = mesh_source_dir / "constant" / "polyMesh"
        if src_mesh.exists():
            dst_const = case_dir / "constant"
            dst_const.mkdir(parents=True, exist_ok=True)
            shutil.copytree(src_mesh, dst_const / "polyMesh")

    setup_cmd = (
        f"source /opt/openfoam14/etc/bashrc && "
        f"python3 run/run_cfd_thermal.py '{case_dir}' --meta '{meta_path}' "
        f"--re {cond.re} --end-time {end_time} --n-procs {n_procs}"
    )
    if cond.pr is not None:
        setup_cmd += f" --pr {cond.pr}"
    if cond.laminar:
        setup_cmd += " --laminar"
    if run:
        setup_cmd += " --run"
    _run_cmd(setup_cmd)

    if run:
        pp_cmd = (
            f"source /opt/openfoam14/etc/bashrc && "
            f"python3 run/postprocess.py '{case_dir}' --meta '{meta_path}' "
            f"--re {cond.re} --compressible"
        )
        if cond.pr is not None:
            pp_cmd += f" --pr {cond.pr}"
        _run_cmd(pp_cmd)


def main() -> None:
    parser = argparse.ArgumentParser(description="Run OpenFOAM 14 flow-condition DOEs.")
    parser.add_argument("--mode", choices=("master", "correlation", "single"), default="single")
    parser.add_argument("--geom-root", type=Path, default=Path("geometry/generated"))
    parser.add_argument("--cases-root", type=Path, default=Path("run/cases"))
    parser.add_argument("--geom", type=str, default=None, help="Single geometry folder name.")
    parser.add_argument("--re", type=float, default=1000.0, help="Reynolds number for --mode single.")
    parser.add_argument("--pr", type=float, default=None, help="Optional Prandtl override.")
    parser.add_argument("--laminar", action="store_true", help="Use laminar model for --mode single.")
    parser.add_argument("--end-time", type=int, default=1500)
    parser.add_argument("--n-procs", type=int, default=1)
    parser.add_argument("--run", action="store_true", help="Execute meshing, solver, and post-processing.")
    args = parser.parse_args()

    if args.mode == "single":
        if not args.geom:
            raise SystemExit("--geom is required for --mode single")
        geoms = [args.geom]
        tag = f"re{int(args.re)}" + (f"_pr{args.pr:g}" if args.pr is not None else "") + ("_lam" if args.laminar else "_sst")
        conds = [FlowCondition(tag, re=args.re, pr=args.pr, laminar=args.laminar)]
    else:
        manifest_path = args.geom_root / "manifest.json"
        if manifest_path.exists():
            manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
            geoms = [m["case_name"] for m in manifest]
        else:
            geoms = sorted(p.name for p in args.geom_root.iterdir() if p.is_dir() and (p / "case_meta.json").exists())
        conds = MASTER_FLOW_CONDITIONS if args.mode == "master" else CORRELATION_FLOW_CONDITIONS

    for g in geoms:
        geom_dir = args.geom_root / g
        mesh_case_dir = args.cases_root / f"{g}_{conds[0].label}"
        ensure_mesh(geom_dir, mesh_case_dir, run=args.run)
        for cond in conds:
            case_dir = args.cases_root / f"{g}_{cond.label}"
            if args.run and (case_dir / "postprocess_summary.json").exists():
                print(f"=== [{args.mode}] SKIP (done) {case_dir.name} ===")
                continue
            print(f"=== [{args.mode}] {case_dir.name} ===")
            run_case(geom_dir, case_dir, mesh_case_dir, cond, args.end_time, args.n_procs, run=args.run)


if __name__ == "__main__":
    main()
