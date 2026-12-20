"""
Verification and Design-of-Experiments (DOE) driver for radiator tube geometry.

Usage:
    # Step 1 (recommended): generate 1 smooth + 1 turbulated verification case
    python geometry/run_doe.py --mode verify

    # Step 2 (after verification passes): run the broader DOE matrix
    python geometry/run_doe.py --mode doe

Each case writes into ``geometry/generated/<case_name>/``:
- ``tube_metal.stl``   (real 3D metal tube part in mm, for CAD inspection)
- ``fluid_mm.stl``     (inverted fluid domain in mm)
- ``fluid_m.stl``      (inverted fluid domain scaled to meters for OpenFOAM)
- ``case_meta.json``   (parameters, Dh, flow area, wetted perimeter, L/Dh)
"""

from __future__ import annotations

import argparse
import itertools
import json
from dataclasses import dataclass
from pathlib import Path

from fluid_domain import export_case_geometry, extract_fluid_domain
from tube_geometry import TubeParams, TurbulatorParams, build_tube


@dataclass
class CaseSpec:
    name: str
    tube: TubeParams
    turb: TurbulatorParams


def build_verification_cases() -> list[CaseSpec]:
    """
    Minimal 2-case baseline to verify the full pipeline before running DOEs:
      1. Smooth flat-oval tube
      2. Turbulated flat-oval tube (square nodules, 35 deg angled)
    """
    base_tube = TubeParams(
        shape="flat_oval",
        outer_width=24.0,
        outer_height=8.0,
        wall_thickness=0.6,
        length=120.0,
    )
    return [
        CaseSpec(
            name="verify_01_flat_oval_smooth",
            tube=base_tube,
            turb=TurbulatorParams(kind="none"),
        ),
        CaseSpec(
            name="verify_02_flat_oval_nodules_35deg",
            tube=base_tube,
            turb=TurbulatorParams(
                kind="square_nodules",
                pattern="angled",
                angle_deg=35.0,
                group_spacing=10.0,
                top_offset_fraction=0.5,
                pads_per_group=4,
                pad_size=1.3,
                pad_height=0.7,
                embed=0.15,
                flat_width_coverage=0.85,
                end_margin=5.0,
            ),
        ),
    ]


def build_doe_cases() -> list[CaseSpec]:
    """
    Example DOE sweep over cross-section dimensions and turbulator angles.
    Adjust the lists below to explore additional shapes, aspect ratios, or
    turbulator dimensions.
    """
    tube_configs = [
        ("flat_oval_24x8", TubeParams(shape="flat_oval", outer_width=24.0, outer_height=8.0, wall_thickness=0.6, length=120.0)),
        ("flat_oval_20x6", TubeParams(shape="flat_oval", outer_width=20.0, outer_height=6.0, wall_thickness=0.6, length=120.0)),
    ]
    turb_configs = [
        ("smooth", TurbulatorParams(kind="none")),
        ("nodules_30deg", TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=30.0)),
        ("nodules_45deg", TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=45.0)),
        ("nodules_60deg", TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=60.0)),
        ("ribs_45deg", TurbulatorParams(kind="ribs", pattern="angled", angle_deg=45.0)),
    ]

    cases: list[CaseSpec] = []
    for (t_label, tube), (u_label, turb) in itertools.product(tube_configs, turb_configs):
        cases.append(CaseSpec(name=f"doe_{t_label}_{u_label}", tube=tube, turb=turb))
    return cases


def run_cases(cases: list[CaseSpec], output_root: Path) -> list[dict]:
    output_root.mkdir(parents=True, exist_ok=True)
    summaries: list[dict] = []

    for idx, spec in enumerate(cases, start=1):
        print(f"[{idx}/{len(cases)}] Building {spec.name}...")
        result = build_tube(spec.tube, spec.turb)
        fluid_mm = extract_fluid_domain(result)
        meta = export_case_geometry(
            case_dir=output_root / spec.name,
            tube_params=spec.tube,
            turb_params=spec.turb,
            build_result=result,
            fluid_mm=fluid_mm,
            export_meters=True,
            case_name=spec.name,
        )
        summaries.append(meta)
        print(
            f"    -> Dh = {meta['metrics']['hydraulic_diameter_mm']:.3f} mm, "
            f"L/Dh = {meta['metrics']['l_over_dh']:.1f}"
        )

    manifest_path = output_root / "manifest.json"
    manifest_path.write_text(json.dumps(summaries, indent=2) + "\n", encoding="utf-8")
    print(f"\nWrote manifest: {manifest_path}")
    return summaries


def main() -> None:
    parser = argparse.ArgumentParser(description="Generate radiator tube verification or DOE geometries.")
    parser.add_argument(
        "--mode",
        choices=("verify", "doe"),
        default="verify",
        help="Run 'verify' (1 smooth + 1 turbulated) or 'doe' (parameter sweep).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).parent / "generated",
        help="Output root directory for generated cases.",
    )
    args = parser.parse_args()

    cases = build_verification_cases() if args.mode == "verify" else build_doe_cases()
    run_cases(cases, args.out)


if __name__ == "__main__":
    main()
