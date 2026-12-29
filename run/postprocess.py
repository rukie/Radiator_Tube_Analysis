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


def _foam_patch_average(
    case_dir: Path,
    patch: str,
    field: str,
    operation: str = "areaAverage",
    weight_field: str | None = None,
) -> float:
    """Query OpenFOAM 14 postProcess for a patch-averaged scalar value at latestTime."""
    suffix = f"_{weight_field}" if weight_field else ""
    func_name = f"{patch}_{field}_{operation}{suffix}"
    weight_line = f"weightField     {weight_field};\n" if weight_field else ""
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
        f"{weight_line}"
        f"fields          ({field});\n"
    )
    tmp_dict = case_dir / "system" / func_name
    tmp_dict.write_text(func_dict, encoding="utf-8")

    fields_arg = f" -fields '({field} {weight_field})'" if weight_field else ""
    cmd = (
        "source /opt/openfoam14/etc/bashrc && "
        f"cd '{case_dir}' && "
        f"foamPostProcess -func {func_name} -latestTime{fields_arg}"
    )
    res = subprocess.run(["bash", "-lc", cmd], text=True, capture_output=True)
    tmp_dict.unlink(missing_ok=True)

    if res.returncode != 0:
        raise RuntimeError(f"postProcess failed for {patch}/{field}:\n{res.stdout}\n{res.stderr}")

    # Parse last line matching "<operation>(<patch>) of <field> = <value>"
    pattern = re.compile(rf"{operation}\({patch}\)\s+of\s+{field}\s*=\s*([+-]?[0-9]*\.?[0-9]+(?:[eE][+-]?[0-9]+)?)")
    matches = pattern.findall(res.stdout)
    if not matches:
        raise RuntimeError(f"Could not parse {patch}/{field} from postProcess output:\n{res.stdout}")
    return float(matches[-1])


def gnielinski_nu(reynolds: float, prandtl: float, dh_over_l: float = 0.0) -> tuple[float, float]:
    """Return (Nu_fully_developed, Nu_with_entry_factor) from Gnielinski + Petukhov."""
    f_pet = (0.790 * math.log(reynolds) - 1.64) ** -2
    nu_fd = ((f_pet / 8.0) * (reynolds - 1000.0) * prandtl) / (
        1.0 + 12.7 * math.sqrt(f_pet / 8.0) * (prandtl ** (2.0 / 3.0) - 1.0)
    )
    entry_factor = 1.0 + (dh_over_l ** (2.0 / 3.0)) if dh_over_l > 0 else 1.0
    return nu_fd, nu_fd * entry_factor


def analyze_case(
    case_dir: Path,
    meta: dict,
    fluid: FluidProperties,
    reynolds: float,
    t_wall: float = 320.0,
    compressible: bool = False,
) -> dict:
    dh_m = meta["metrics"]["hydraulic_diameter_m"]
    length_m = meta["tube"]["length"] * 0.001
    area_m2 = meta["metrics"]["flow_area_mm2"] * 1e-6
    perim_m = meta["metrics"]["wetted_perimeter_mm"] * 1e-3
    l_over_dh = length_m / dh_m

    u_in = reynolds * fluid.nu / dh_m
    m_dot_analytical = fluid.rho * u_in * area_m2
    a_wall = perim_m * length_m

    # OpenFOAM incompressible p is kinematic (p / rho); fluid solver p is in Pa
    p_in = _foam_patch_average(case_dir, "inlet", "p")
    p_out = _foam_patch_average(case_dir, "outlet", "p")
    t_in_bulk = _foam_patch_average(case_dir, "inlet", "T", operation="average", weight_field="phi")
    t_out_bulk = _foam_patch_average(case_dir, "outlet", "T", operation="average", weight_field="phi")
    t_out_area = _foam_patch_average(case_dir, "outlet", "T", operation="areaAverage")

    # Compute actual CFD mass flow rate from phi (kg/s for compressible fluid solver, m3/s for incompressible)
    phi_in = abs(_foam_patch_average(case_dir, "inlet", "phi", operation="sum"))
    phi_out = abs(_foam_patch_average(case_dir, "outlet", "phi", operation="sum"))
    m_dot_in = phi_in if compressible else fluid.rho * phi_in
    m_dot_out = phi_out if compressible else fluid.rho * phi_out
    m_dot = m_dot_in if m_dot_in > 0 else m_dot_analytical
    mass_bal_err_pct = (100.0 * abs(m_dot_in - m_dot_out) / m_dot_in) if m_dot_in > 0 else 0.0

    dp_pa = (p_in - p_out) if compressible else fluid.rho * (p_in - p_out)
    f_darcy = dp_pa * (dh_m / length_m) / (0.5 * fluid.rho * u_in ** 2)

    dt_in = t_in_bulk - t_wall
    dt_out = t_out_bulk - t_wall
    if dt_in > 0 and dt_out > 0 and abs(dt_in - dt_out) > 1e-6:
        lmtd = (dt_in - dt_out) / math.log(dt_in / dt_out)
    else:
        lmtd = 0.5 * (dt_in + dt_out)

    q_watt = m_dot * fluid.cp * (t_in_bulk - t_out_bulk)
    h = q_watt / (a_wall * lmtd) if lmtd != 0 else 0.0
    nu = h * dh_m / fluid.k
    nu_db = dittus_boelter_cooling(reynolds, fluid.pr)
    nu_gn_fd, nu_gn_entry = gnielinski_nu(reynolds, fluid.pr, dh_over_l=dh_m / length_m)

    return {
        "case": case_dir.name,
        "Re": float(reynolds),
        "Pr": fluid.pr,
        "Dh_mm": dh_m * 1000.0,
        "L_over_Dh": l_over_dh,
        "dP_Pa": dp_pa,
        "f_darcy": f_darcy,
        "T_in_K": t_in_bulk,
        "T_out_K": t_out_bulk,
        "T_out_areaAvg_K": t_out_area,
        "Q_W": q_watt,
        "m_dot_in_kg_s": m_dot_in,
        "m_dot_out_kg_s": m_dot_out,
        "mass_balance_err_pct": mass_bal_err_pct,
        "h_W_m2K": h,
        "Nu": nu,
        "Nu_Dittus_Boelter": nu_db,
        "Nu_Gnielinski_FD": nu_gn_fd,
        "Nu_Gnielinski_Entry": nu_gn_entry,
        "Nu_ratio_vs_DB": (nu / nu_db) if nu_db else None,
        "Nu_ratio_vs_Gnielinski_FD": (nu / nu_gn_fd) if nu_gn_fd else None,
        "Nu_ratio_vs_Gnielinski_Entry": (nu / nu_gn_entry) if nu_gn_entry else None,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Post-process OpenFOAM 14 radiator tube CFD results.")
    parser.add_argument("case_dir", type=Path, help="Completed OpenFOAM case directory")
    parser.add_argument("--meta", type=Path, required=True, help="Path to case_meta.json")
    parser.add_argument("--re", type=float, default=10000.0, help="Reynolds number used in the run")
    parser.add_argument(
        "--pr",
        type=float,
        default=None,
        help="Override fluid Prandtl number (matches run_cfd_thermal.py --pr).",
    )
    parser.add_argument("--t-wall", type=float, default=320.0, help="Constant wall temperature (K)")
    parser.add_argument("--compressible", action="store_true", help="Treat pressure p as Pa (native fluid solver)")
    args = parser.parse_args()

    meta = json.loads(args.meta.read_text(encoding="utf-8"))
    fluid = FluidProperties()
    if args.pr is not None:
        fluid.k = fluid.mu * fluid.cp / args.pr
    results = analyze_case(
        args.case_dir,
        meta,
        fluid,
        reynolds=args.re,
        t_wall=args.t_wall,
        compressible=args.compressible,
    )

    print(json.dumps(results, indent=2))
    out_file = args.case_dir / "postprocess_summary.json"
    out_file.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
