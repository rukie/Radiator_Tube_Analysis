"""
Post-process a completed OpenFOAM 14 radiator tube CFD case.

Computes:
- Pressure drop (dP) across inlet -> outlet (Pa)
- Darcy friction factor (f)
- Bulk inlet/outlet temperatures (K)
- Log-mean temperature difference (LMTD) and heat transfer coefficient (h)
- Nusselt number (Nu) compared against Dittus-Boelter (cooling)

Usage (inside WSL Ubuntu with OpenFOAM 14 sourced):
    python3 run/postprocess.py ~/radiator_runs/verify_01_flat_oval_smooth \
        --meta geometry/generated/verify_01_flat_oval_smooth/case_meta.json \
        --re 10000
"""

from __future__ import annotations

import argparse
import json
import math
import re
import subprocess
from pathlib import Path

from run_cfd import FluidProperties, dittus_boelter_cooling


def _foam_patch_average(case_dir: Path, patch: str, field: str, operation: str = "areaAverage") -> float:
    """Query OpenFOAM 14 postProcess for a patch-averaged scalar value at latestTime."""
    func_name = f"{patch}_{field}_{operation}"
    func_dict = (
        "FoamFile\n{\n    format ascii;\n    class dictionary;\n    object "
        + func_name
        + ";\n}\n"
        "type            surfaceFieldValue;\n"
        "libs            (\"libfieldFunctionObjects.so\");\n"
        "writeControl    timeStep;\n"
        "writeFields     false;\n"
        f"patch           {patch};\n"
        f"operation       {operation};\n"
        f"fields          ({field});\n"
    )
    tmp_dict = case_dir / "system" / func_name
    tmp_dict.write_text(func_dict, encoding="utf-8")

    cmd = (
        "source /opt/openfoam14/etc/bashrc && "
        f"cd '{case_dir}' && "
        f"foamPostProcess -func {func_name} -latestTime"
    )
    res = subprocess.run(["bash", "-lc", cmd], text=True, capture_output=True)
    tmp_dict.unlink(missing_ok=True)

    if res.returncode != 0:
        raise RuntimeError(f"postProcess failed for {patch}/{field}:\n{res.stdout}\n{res.stderr}")

    # Parse last line matching "areaAverage(patch) of field = <value>"
    pattern = re.compile(rf"{operation}\({patch}\)\s+of\s+{field}\s*=\s*([+-]?[0-9]*\.?[0-9]+(?:[eE][+-]?[0-9]+)?)")
    matches = pattern.findall(res.stdout)
    if not matches:
        raise RuntimeError(f"Could not parse {patch}/{field} from postProcess output:\n{res.stdout}")
    return float(matches[-1])


def analyze_case(
    case_dir: Path,
    meta: dict,
    fluid: FluidProperties,
    reynolds: float,
    t_wall: float = 320.0,
) -> dict:
    dh_m = meta["metrics"]["hydraulic_diameter_m"]
    length_m = meta["tube"]["length"] * 0.001
    area_m2 = meta["metrics"]["flow_area_mm2"] * 1e-6
    perim_m = meta["metrics"]["wetted_perimeter_mm"] * 1e-3

    u_in = reynolds * fluid.nu / dh_m
    m_dot = fluid.rho * u_in * area_m2
    a_wall = perim_m * length_m

    # OpenFOAM incompressible p is kinematic (p / rho)
    p_in_kin = _foam_patch_average(case_dir, "inlet", "p")
    p_out_kin = _foam_patch_average(case_dir, "outlet", "p")
    t_in = _foam_patch_average(case_dir, "inlet", "T")
    t_out = _foam_patch_average(case_dir, "outlet", "T")

    dp_pa = fluid.rho * (p_in_kin - p_out_kin)
    f_darcy = dp_pa * (dh_m / length_m) / (0.5 * fluid.rho * u_in ** 2)

    dt_in = t_in - t_wall
    dt_out = t_out - t_wall
    if dt_in > 0 and dt_out > 0 and abs(dt_in - dt_out) > 1e-6:
        lmtd = (dt_in - dt_out) / math.log(dt_in / dt_out)
    else:
        lmtd = 0.5 * (dt_in + dt_out)

    q_watt = m_dot * fluid.cp * (t_in - t_out)
    h = q_watt / (a_wall * lmtd) if lmtd != 0 else 0.0
    nu = h * dh_m / fluid.k
    nu_db = dittus_boelter_cooling(reynolds, fluid.pr)

    return {
        "case": case_dir.name,
        "Re": reynolds,
        "Pr": round(fluid.pr, 3),
        "dP_Pa": round(dp_pa, 2),
        "f_darcy": round(f_darcy, 5),
        "T_in_K": round(t_in, 2),
        "T_out_K": round(t_out, 2),
        "Q_W": round(q_watt, 2),
        "h_W_m2K": round(h, 1),
        "Nu": round(nu, 2),
        "Nu_Dittus_Boelter": round(nu_db, 2),
        "Nu_ratio_vs_DB": round(nu / nu_db, 3) if nu_db else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Post-process OpenFOAM 14 radiator tube CFD results.")
    parser.add_argument("case_dir", type=Path, help="Completed OpenFOAM case directory")
    parser.add_argument("--meta", type=Path, required=True, help="Path to case_meta.json")
    parser.add_argument("--re", type=float, default=10000.0, help="Reynolds number used in the run")
    parser.add_argument("--t-wall", type=float, default=320.0, help="Constant wall temperature (K)")
    args = parser.parse_args()

    meta = json.loads(args.meta.read_text(encoding="utf-8"))
    fluid = FluidProperties()
    results = analyze_case(args.case_dir, meta, fluid, reynolds=args.re, t_wall=args.t_wall)

    print(json.dumps(results, indent=2))
    out_file = args.case_dir / "postprocess_summary.json"
    out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
