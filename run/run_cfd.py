"""
Automated OpenFOAM 14 incompressible flow + heat transfer runner.

Sets up and runs steady-state ``foamRun`` (solver: ``incompressibleFluid``)
with 50/50 water-glycol properties, k-omega SST turbulence, and a constant
wall temperature (Tw) boundary condition via ``scalarTransport`` fvModel.

Usage (inside WSL Ubuntu with OpenFOAM 14 sourced):
    python3 run/run_cfd.py ~/radiator_runs/verify_01_flat_oval_smooth \
        --meta geometry/generated/verify_01_flat_oval_smooth/case_meta.json \
        --re 10000 --run
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from dataclasses import dataclass
from pathlib import Path


@dataclass
class FluidProperties:
    """Default: 50/50 water-ethylene glycol mix at ~80 C."""

    name: str = "water_glycol_50_50"
    rho: float = 1015.0         # kg/m^3
    mu: float = 1.05e-3         # Pa*s
    cp: float = 3580.0          # J/(kg*K)
    k: float = 0.415            # W/(m*K)

    @property
    def nu(self) -> float:
        return self.mu / self.rho

    @property
    def alpha(self) -> float:
        return self.k / (self.rho * self.cp)

    @property
    def pr(self) -> float:
        return self.mu * self.cp / self.k


def _foam_header(foam_class: str, obj: str, location: str | None = None) -> str:
    loc_line = f'    location    "{location}";\n' if location else ""
    return (
        "FoamFile\n"
        "{\n"
        "    format      ascii;\n"
        f"    class       {foam_class};\n"
        f"{loc_line}"
        f"    object      {obj};\n"
        "}\n"
        "// * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * * //\n\n"
    )


def write_cfd_setup(
    case_dir: Path,
    meta: dict,
    fluid: FluidProperties,
    reynolds: float,
    t_inlet: float = 360.0,
    t_wall: float = 320.0,
    end_time: int = 500,
) -> dict:
    dh_m = meta["metrics"]["hydraulic_diameter_m"]
    length_m = meta["tube"]["length"] * 0.001
    u_in = reynolds * fluid.nu / dh_m

    # Turbulence inlet estimates (5% intensity, mixing length ~ 0.07 * Dh)
    intensity = 0.05
    k_in = 1.5 * (u_in * intensity) ** 2
    length_scale = 0.07 * dh_m
    omega_in = math.sqrt(k_in) / (0.09 ** 0.25 * length_scale)

    (case_dir / "0").mkdir(exist_ok=True)
    (case_dir / "constant").mkdir(exist_ok=True)
    (case_dir / "system").mkdir(exist_ok=True)

    # --- constant/ ---
    (case_dir / "constant" / "physicalProperties").write_text(
        _foam_header("dictionary", "physicalProperties", "constant")
        + "viscosityModel  constant;\n"
        + f"nu              {fluid.nu:.6e};\n",
        encoding="utf-8",
    )
    (case_dir / "constant" / "momentumTransport").write_text(
        _foam_header("dictionary", "momentumTransport", "constant")
        + "simulationType  RAS;\n\n"
        + "RAS\n{\n"
        + "    model           kOmegaSST;\n"
        + "    turbulence      on;\n"
        + "    printCoeffs     on;\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "constant" / "fvModels").write_text(
        _foam_header("dictionary", "fvModels", "constant"),
        encoding="utf-8",
    )

    # --- system/ ---
    (case_dir / "system" / "controlDict").write_text(
        _foam_header("dictionary", "controlDict", "system")
        + "application     foamRun;\n"
        + "solver          incompressibleFluid;\n"
        + "startFrom       startTime;\n"
        + "startTime       0;\n"
        + "stopAt          endTime;\n"
        + f"endTime         {end_time};\n"
        + "deltaT          1;\n"
        + "writeControl    timeStep;\n"
        + f"writeInterval   {end_time};\n"
        + "purgeWrite      2;\n"
        + "writeFormat     ascii;\n"
        + "writePrecision  6;\n"
        + "runTimeModifiable true;\n\n"
        + "functions\n{\n"
        + "    temperatureTransport\n    {\n"
        + "        type            scalarTransport;\n"
        + "        libs            (\"libsolverFunctionObjects.so\");\n"
        + "        field           T;\n"
        + "        diffusivity     constant;\n"
        + f"        D               {fluid.alpha:.6e};\n"
        + "        alphaD          1;\n"
        + "        alphaDt         1.11;\n"
        + "        nCorr           1;\n"
        + "    }\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "system" / "fvSchemes").write_text(
        _foam_header("dictionary", "fvSchemes", "system")
        + "ddtSchemes { default steadyState; }\n"
        + "gradSchemes { default Gauss linear; }\n"
        + "divSchemes\n{\n"
        + "    default none;\n"
        + "    div(phi,U)      bounded Gauss linearUpwind grad(U);\n"
        + "    div(phi,k)      bounded Gauss upwind;\n"
        + "    div(phi,omega)  bounded Gauss upwind;\n"
        + "    div(phi,T)      bounded Gauss linearUpwind grad(T);\n"
        + "    div((nuEff*dev2(T(grad(U))))) Gauss linear;\n"
        + "}\n"
        + "laplacianSchemes { default Gauss linear corrected; }\n"
        + "interpolationSchemes { default linear; }\n"
        + "snGradSchemes { default corrected; }\n"
        + "wallDist { method meshWave; }\n",
        encoding="utf-8",
    )
    (case_dir / "system" / "fvSolution").write_text(
        _foam_header("dictionary", "fvSolution", "system")
        + "solvers\n{\n"
        + "    p { solver GAMG; smoother GaussSeidel; tolerance 1e-6; relTol 0.1; }\n"
        + "    U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-6; relTol 0.1; }\n"
        + "    \"(k|omega|T)\" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-6; relTol 0.1; }\n"
        + "}\n"
        + "SIMPLE\n{\n"
        + "    nNonOrthogonalCorrectors 1;\n"
        + "    consistent      yes;\n"
        + "    residualControl\n    {\n"
        + "        p 1e-4;\n"
        + "        U 1e-4;\n"
        + "        \"(k|omega|T)\" 1e-4;\n"
        + "    }\n"
        + "}\n"
        + "relaxationFactors\n{\n"
        + "    equations { U 0.7; k 0.7; omega 0.7; T 0.8; }\n"
        + "}\n",
        encoding="utf-8",
    )

    # --- 0/ fields ---
    (case_dir / "0" / "U").write_text(
        _foam_header("volVectorField", "U", "0")
        + "dimensions      [0 1 -1 0 0 0 0];\n"
        + f"internalField   uniform (0 0 {u_in:.6f});\n\n"
        + "boundaryField\n{\n"
        + f"    inlet  {{ type fixedValue; value uniform (0 0 {u_in:.6f}); }}\n"
        + "    outlet { type zeroGradient; }\n"
        + "    fluid  { type noSlip; }\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "0" / "p").write_text(
        _foam_header("volScalarField", "p", "0")
        + "dimensions      [0 2 -2 0 0 0 0];\n"
        + "internalField   uniform 0;\n\n"
        + "boundaryField\n{\n"
        + "    inlet  { type zeroGradient; }\n"
        + "    outlet { type fixedValue; value uniform 0; }\n"
        + "    fluid  { type zeroGradient; }\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "0" / "k").write_text(
        _foam_header("volScalarField", "k", "0")
        + "dimensions      [0 2 -2 0 0 0 0];\n"
        + f"internalField   uniform {k_in:.6e};\n\n"
        + "boundaryField\n{\n"
        + f"    inlet  {{ type fixedValue; value uniform {k_in:.6e}; }}\n"
        + "    outlet { type zeroGradient; }\n"
        + "    fluid  { type kqRWallFunction; value uniform " + f"{k_in:.6e}; }}\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "0" / "omega").write_text(
        _foam_header("volScalarField", "omega", "0")
        + "dimensions      [0 0 -1 0 0 0 0];\n"
        + f"internalField   uniform {omega_in:.6e};\n\n"
        + "boundaryField\n{\n"
        + f"    inlet  {{ type fixedValue; value uniform {omega_in:.6e}; }}\n"
        + "    outlet { type zeroGradient; }\n"
        + "    fluid  { type omegaWallFunction; value uniform " + f"{omega_in:.6e}; }}\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "0" / "nut").write_text(
        _foam_header("volScalarField", "nut", "0")
        + "dimensions      [0 2 -1 0 0 0 0];\n"
        + "internalField   uniform 0;\n\n"
        + "boundaryField\n{\n"
        + "    inlet  { type calculated; value uniform 0; }\n"
        + "    outlet { type calculated; value uniform 0; }\n"
        + "    fluid  { type nutkWallFunction; value uniform 0; }\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "0" / "T").write_text(
        _foam_header("volScalarField", "T", "0")
        + "dimensions      [0 0 0 1 0 0 0];\n"
        + f"internalField   uniform {t_inlet:.2f};\n\n"
        + "boundaryField\n{\n"
        + f"    inlet  {{ type fixedValue; value uniform {t_inlet:.2f}; }}\n"
        + "    outlet { type zeroGradient; }\n"
        + f"    fluid  {{ type fixedValue; value uniform {t_wall:.2f}; }}\n"
        + "}\n",
        encoding="utf-8",
    )

    return {
        "reynolds": reynolds,
        "prandtl": round(fluid.pr, 3),
        "u_inlet_m_s": round(u_in, 4),
        "dh_m": dh_m,
        "length_m": length_m,
        "t_inlet_K": t_inlet,
        "t_wall_K": t_wall,
    }


def dittus_boelter_cooling(re: float, pr: float) -> float:
    return 0.023 * (re ** 0.8) * (pr ** 0.3)


def run_solver(case_dir: Path) -> None:
    cmd = (
        "source /opt/openfoam14/etc/bashrc && "
        f"cd '{case_dir}' && "
        "foamRun > log.foamRun 2>&1"
    )
    print(f"Running foamRun in {case_dir} ...")
    res = subprocess.run(["bash", "-lc", cmd], text=True)
    if res.returncode != 0:
        raise RuntimeError(f"foamRun failed (exit {res.returncode}). Check {case_dir}/log.foamRun")


def main() -> None:
    parser = argparse.ArgumentParser(description="Set up and run OpenFOAM 14 CFD on a meshed radiator tube.")
    parser.add_argument("case_dir", type=Path, help="Meshed OpenFOAM case directory")
    parser.add_argument("--meta", type=Path, required=True, help="Path to case_meta.json")
    parser.add_argument("--re", type=float, default=10000.0, help="Target Reynolds number based on Dh")
    parser.add_argument("--end-time", type=int, default=500, help="Max SIMPLE iterations (stops early at residualControl)")
    parser.add_argument("--run", action="store_true", help="Execute foamRun after writing setup")
    args = parser.parse_args()

    meta = json.loads(args.meta.read_text(encoding="utf-8"))
    fluid = FluidProperties()
    info = write_cfd_setup(args.case_dir, meta, fluid, reynolds=args.re, end_time=args.end_time)
    nu_db = dittus_boelter_cooling(args.re, fluid.pr)

    print(f"Configured {args.case_dir.name}: Re={info['reynolds']}, Pr={info['prandtl']}, U_in={info['u_inlet_m_s']} m/s")
    print(f"Reference Dittus-Boelter Nu (cooling): {nu_db:.2f}")
    if args.run:
        run_solver(args.case_dir)
        print("Solver completed. Check log.foamRun and open case.foam in ParaView.")


if __name__ == "__main__":
    main()
