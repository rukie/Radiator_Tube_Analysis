"""
Prototype OpenFOAM 14 native thermal solver (``foamRun -solver fluid``)
with constant 50/50 water-glycol properties, k-omega SST, and
``compressible::alphatWallFunction`` (Prt = 0.85).

Usage (inside WSL Ubuntu with OpenFOAM 14 sourced):
    python3 run/run_cfd_thermal.py run/cases/doe_20x6_smooth_re10k_thermal \
        --meta geometry/generated/doe_flat_oval_20x6_smooth/case_meta.json \
        --re 10000 --end-time 500 --run
"""

from __future__ import annotations

import argparse
import json
import math
import subprocess
from pathlib import Path

from run_cfd import FluidProperties, _foam_header, dittus_boelter_cooling


def write_thermal_cfd_setup(
    case_dir: Path,
    meta: dict,
    fluid: FluidProperties,
    reynolds: float,
    t_inlet: float = 360.0,
    t_wall: float = 320.0,
    p_ref: float = 101325.0,
    end_time: int = 500,
    laminar: bool = False,
) -> dict:
    dh_m = meta["metrics"]["hydraulic_diameter_m"]
    length_m = meta["tube"]["length"] * 0.001
    u_in = reynolds * fluid.nu / dh_m

    intensity = 0.05
    k_in = 1.5 * (u_in * intensity) ** 2
    length_scale = 0.07 * dh_m
    omega_in = math.sqrt(k_in) / (0.09 ** 0.25 * length_scale)

    (case_dir / "0").mkdir(exist_ok=True)
    (case_dir / "constant").mkdir(exist_ok=True)
    (case_dir / "system").mkdir(exist_ok=True)

    # Constant 50/50 water-glycol properties via heRhoThermo + rhoConst
    (case_dir / "constant" / "physicalProperties").write_text(
        _foam_header("dictionary", "physicalProperties", "constant")
        + "thermoType\n{\n"
        + "    type            heRhoThermo;\n"
        + "    mixture         pureMixture;\n"
        + "    transport       const;\n"
        + "    thermo          hConst;\n"
        + "    equationOfState rhoConst;\n"
        + "    specie          specie;\n"
        + "    energy          sensibleEnthalpy;\n"
        + "}\n\n"
        + "mixture\n{\n"
        + "    specie { molWeight 30.0; }\n"
        + f"    equationOfState {{ rho {fluid.rho:.2f}; }}\n"
        + f"    thermodynamics {{ Cp {fluid.cp:.2f}; hf 0; }}\n"
        + f"    transport {{ mu {fluid.mu:.6e}; Pr {fluid.pr:.4f}; }}\n"
        + "}\n",
        encoding="utf-8",
    )
    if laminar:
        (case_dir / "constant" / "momentumTransport").write_text(
            _foam_header("dictionary", "momentumTransport", "constant")
            + "simulationType  laminar;\n",
            encoding="utf-8",
        )
    else:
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
    (case_dir / "constant" / "fvConstraints").write_text(
        _foam_header("dictionary", "fvConstraints", "constant")
        + "limitT\n{\n"
        + "    type            limitTemperature;\n"
        + "    min             250;\n"
        + "    max             450;\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "constant" / "g").write_text(
        _foam_header("uniformDimensionedVectorField", "g", "constant")
        + "dimensions      [0 1 -2 0 0 0 0];\n"
        + "value           (0 0 0);\n",
        encoding="utf-8",
    )

    # system/
    (case_dir / "system" / "controlDict").write_text(
        _foam_header("dictionary", "controlDict", "system")
        + "application     foamRun;\n"
        + "solver          fluid;\n"
        + "startFrom       startTime;\n"
        + "startTime       0;\n"
        + "stopAt          endTime;\n"
        + f"endTime         {end_time};\n"
        + "deltaT          1;\n"
        + "writeControl    timeStep;\n"
        + f"writeInterval   {end_time};\n"
        + "purgeWrite      2;\n"
        + "writeFormat     ascii;\n"
        + "writePrecision  10;\n"
        + "runTimeModifiable true;\n",
        encoding="utf-8",
    )
    (case_dir / "system" / "fvSchemes").write_text(
        _foam_header("dictionary", "fvSchemes", "system")
        + "ddtSchemes { default steadyState; }\n"
        + "gradSchemes { default cellLimited Gauss linear 1; }\n"
        + "divSchemes\n{\n"
        + "    default none;\n"
        + "    div(phi,U)      bounded Gauss linearUpwind grad(U);\n"
        + "    div(phi,h)      bounded Gauss limitedLinear 1;\n"
        + "    div(phi,K)      bounded Gauss linear;\n"
        + "    div(phi,k)      bounded Gauss upwind;\n"
        + "    div(phi,omega)  bounded Gauss upwind;\n"
        + "    div(((rho*nuEff)*dev2(T(grad(U))))) Gauss linear;\n"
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
        + "    p_rgh { solver GAMG; smoother GaussSeidel; tolerance 1e-6; relTol 0.1; }\n"
        + "    p { solver GAMG; smoother GaussSeidel; tolerance 1e-6; relTol 0.1; }\n"
        + "    U { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-6; relTol 0.1; }\n"
        + "    \"(h|k|omega)\" { solver smoothSolver; smoother symGaussSeidel; tolerance 1e-6; relTol 0.1; }\n"
        + "}\n"
        + "SIMPLE\n{\n"
        + "    nNonOrthogonalCorrectors 2;\n"
        + "    consistent      no;\n"
        + f"    pRefCell        0;\n    pRefValue       {p_ref:.1f};\n"
        + "    residualControl\n    {\n"
        + "        p_rgh 1e-5;\n"
        + "        U 1e-5;\n"
        + "        \"(h|k|omega)\" 1e-5;\n"
        + "    }\n"
        + "}\n"
        + "relaxationFactors\n{\n"
        + "    fields { p_rgh 0.3; }\n"
        + "    equations { U 0.5; h 0.3; k 0.5; omega 0.5; }\n"
        + "}\n",
        encoding="utf-8",
    )

    # 0/ fields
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
        + "dimensions      [1 -1 -2 0 0 0 0];\n"
        + f"internalField   uniform {p_ref:.1f};\n\n"
        + "boundaryField\n{\n"
        + "    inlet  { type calculated; value uniform " + f"{p_ref:.1f}; }}\n"
        + "    outlet { type calculated; value uniform " + f"{p_ref:.1f}; }}\n"
        + "    fluid  { type calculated; value uniform " + f"{p_ref:.1f}; }}\n"
        + "}\n",
        encoding="utf-8",
    )
    (case_dir / "0" / "p_rgh").write_text(
        _foam_header("volScalarField", "p_rgh", "0")
        + "dimensions      [1 -1 -2 0 0 0 0];\n"
        + f"internalField   uniform {p_ref:.1f};\n\n"
        + "boundaryField\n{\n"
        + "    inlet  { type fixedFluxPressure; value uniform " + f"{p_ref:.1f}; }}\n"
        + f"    outlet {{ type fixedValue; value uniform {p_ref:.1f}; }}\n"
        + "    fluid  { type fixedFluxPressure; value uniform " + f"{p_ref:.1f}; }}\n"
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
    (case_dir / "0" / "k").write_text(
        _foam_header("volScalarField", "k", "0")
        + "dimensions      [0 2 -2 0 0 0 0];\n"
        + f"internalField   uniform {k_in:.6e};\n\n"
        + "boundaryField\n{\n"
        + f"    inlet  {{ type fixedValue; value uniform {k_in:.6e}; }}\n"
        + "    outlet { type zeroGradient; }\n"
        + f"    fluid  {{ type kqRWallFunction; value uniform {k_in:.6e}; }}\n"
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
        + f"    fluid  {{ type omegaWallFunction; value uniform {omega_in:.6e}; }}\n"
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
    (case_dir / "0" / "alphat").write_text(
        _foam_header("volScalarField", "alphat", "0")
        + "dimensions      [1 -1 -1 0 0 0 0];\n"
        + "internalField   uniform 0;\n\n"
        + "boundaryField\n{\n"
        + "    inlet  { type calculated; value uniform 0; }\n"
        + "    outlet { type calculated; value uniform 0; }\n"
        + "    fluid  { type compressible::alphatWallFunction; Prt 0.85; value uniform 0; }\n"
        + "}\n",
        encoding="utf-8",
    )

    return {
        "reynolds": reynolds,
        "prandtl": round(fluid.pr, 3),
        "u_inlet_m_s": round(u_in, 4),
        "dh_m": dh_m,
        "length_m": length_m,
    }


def write_decompose_par_dict(case_dir: Path, n_procs: int) -> None:
    (case_dir / "system" / "decomposeParDict").write_text(
        _foam_header("dictionary", "decomposeParDict", "system")
        + f"numberOfSubdomains {n_procs};\n"
        + "method          scotch;\n",
        encoding="utf-8",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Run OpenFOAM 14 native fluid thermal solver.")
    parser.add_argument("case_dir", type=Path)
    parser.add_argument("--meta", type=Path, required=True)
    parser.add_argument("--re", type=float, default=10000.0)
    parser.add_argument(
        "--pr",
        type=float,
        default=None,
        help="Override fluid Prandtl number (e.g. 1.0 for low-Pr laminar FD validation).",
    )
    parser.add_argument("--end-time", type=int, default=1500)
    parser.add_argument(
        "--n-procs",
        type=int,
        default=1,
        help="MPI subdomains for parallel foamRun (1 = serial; watch RAM per core).",
    )
    parser.add_argument(
        "--laminar",
        action="store_true",
        help="Use simulationType laminar instead of RAS kOmegaSST.",
    )
    parser.add_argument("--run", action="store_true")
    args = parser.parse_args()

    meta = json.loads(args.meta.read_text(encoding="utf-8"))
    fluid = FluidProperties()
    if args.pr is not None:
        # Override k so that Pr = mu * cp / k matches args.pr exactly
        fluid.k = fluid.mu * fluid.cp / args.pr
    info = write_thermal_cfd_setup(
        args.case_dir,
        meta,
        fluid,
        reynolds=args.re,
        end_time=args.end_time,
        laminar=args.laminar,
    )
    if args.n_procs > 1:
        write_decompose_par_dict(args.case_dir, args.n_procs)
    print(
        f"Configured thermal case {args.case_dir.name}: "
        f"Re={info['reynolds']}, Pr={info['prandtl']}, U_in={info['u_inlet_m_s']} m/s, "
        f"n_procs={args.n_procs}"
    )
    print(f"Reference Dittus-Boelter Nu: {dittus_boelter_cooling(args.re, fluid.pr):.2f}")

    if args.run:
        if args.n_procs > 1:
            cmd = (
                f"source /opt/openfoam14/etc/bashrc && cd '{args.case_dir}' && "
                "decomposePar -force > log.decomposePar 2>&1 && "
                f"mpirun -np {args.n_procs} foamRun -parallel > log.foamRun 2>&1 && "
                "reconstructPar -latestTime > log.reconstructPar 2>&1"
            )
        else:
            cmd = f"source /opt/openfoam14/etc/bashrc && cd '{args.case_dir}' && foamRun > log.foamRun 2>&1"
        res = subprocess.run(["bash", "-lc", cmd], text=True)
        if res.returncode != 0:
            raise RuntimeError(f"foamRun failed (exit {res.returncode}). Check {args.case_dir}/log.foamRun")
        print("Solver completed.")


if __name__ == "__main__":
    main()
