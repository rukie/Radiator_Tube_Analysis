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
import math
from dataclasses import dataclass, replace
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


def build_aspect_ratio_cases(
    target_dh_mm: float = 10.0,
    aspect_ratios: tuple[int, ...] = (1, 2, 4, 8, 12, 16),
    wall_thickness_mm: float = 0.6,
) -> list[CaseSpec]:
    """
    Smooth flat-oval sweep holding inner hydraulic diameter (Dh) constant
    across inner aspect ratios (W_inner / H_inner).

    For a flat oval (stadium) with inner height H and inner width W = AR * H:
        Dh = H * (4*(AR - 1) + pi) / (2*(AR - 1) + pi)
    Solving for H gives an exact match to ``target_dh_mm`` for any AR >= 1
    (AR = 1 is a circle; AR -> inf approaches parallel plates, H -> Dh / 2).
    """
    cases: list[CaseSpec] = []
    for ar in aspect_ratios:
        if ar < 1:
            raise ValueError(f"Aspect ratio must be >= 1, got {ar}")
        if ar == 1:
            tube = TubeParams(
                shape="circle",
                outer_width=target_dh_mm + 2.0 * wall_thickness_mm,
                outer_height=target_dh_mm + 2.0 * wall_thickness_mm,
                wall_thickness=wall_thickness_mm,
                length=200.0,
            )
            name = f"ar_01_circle_dh{target_dh_mm:g}_smooth"
        else:
            s = float(ar - 1)
            inner_h = target_dh_mm * (2.0 * s + math.pi) / (4.0 * s + math.pi)
            inner_w = ar * inner_h
            tube = TubeParams(
                shape="flat_oval",
                outer_width=round(inner_w + 2.0 * wall_thickness_mm, 4),
                outer_height=round(inner_h + 2.0 * wall_thickness_mm, 4),
                wall_thickness=wall_thickness_mm,
                length=200.0,
            )
            name = f"ar_{ar:02d}_flat_oval_dh{target_dh_mm:g}_smooth"
        cases.append(CaseSpec(name=name, tube=tube, turb=TurbulatorParams(kind="none")))
    return cases


def build_master_doe_cases(
    target_dh_mm: float = 10.0,
    wall_thickness_mm: float = 0.6,
) -> list[CaseSpec]:
    """
    Unified master DOE spanning:
      - Cross-section shapes: circle, oval, rectangle, flat_oval
      - Flat-oval aspect ratios at constant Dh (AR = 1, 2, 4, 8, 12, 16, 20)
      - Production automotive scale tube: 20 mm x 1 mm inner flat oval
      - Turbulator families: smooth, angled ribs (45 deg), square nodules (30/45/60 deg)
    """
    cases: list[CaseSpec] = []

    # 1. Cross-section shape comparison (smooth, nominal scale)
    shape_specs = [
        ("shape_circle_10mm", TubeParams(shape="circle", outer_width=target_dh_mm + 2 * wall_thickness_mm, outer_height=target_dh_mm + 2 * wall_thickness_mm, wall_thickness=wall_thickness_mm, length=200.0)),
        ("shape_oval_20x6", TubeParams(shape="oval", outer_width=20.0, outer_height=6.0, wall_thickness=wall_thickness_mm, length=200.0)),
        ("shape_rect_20x6", TubeParams(shape="rectangle", outer_width=20.0, outer_height=6.0, wall_thickness=wall_thickness_mm, corner_radius=0.0, length=200.0)),
        ("shape_flat_oval_20x6", TubeParams(shape="flat_oval", outer_width=20.0, outer_height=6.0, wall_thickness=wall_thickness_mm, length=200.0)),
    ]
    for label, tube in shape_specs:
        cases.append(CaseSpec(name=f"mdoe_{label}_smooth", tube=tube, turb=TurbulatorParams(kind="none")))

    # 2. Flat-oval aspect-ratio sweep at constant Dh (AR = 2..20; AR=1 covered by circle above)
    cases.extend(build_aspect_ratio_cases(target_dh_mm=target_dh_mm, aspect_ratios=(2, 4, 8, 12, 16, 20), wall_thickness_mm=wall_thickness_mm))

    # 3. Turbulator matrix on baseline 20x6 flat oval
    base_20x6 = TubeParams(shape="flat_oval", outer_width=20.0, outer_height=6.0, wall_thickness=wall_thickness_mm, length=200.0)
    turb_specs = [
        ("nodules_30deg", TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=30.0)),
        ("nodules_45deg", TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=45.0)),
        ("nodules_60deg", TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=60.0)),
        ("ribs_45deg", TurbulatorParams(kind="ribs", pattern="angled", angle_deg=45.0)),
    ]
    for t_label, turb in turb_specs:
        cases.append(CaseSpec(name=f"mdoe_flat_oval_20x6_{t_label}", tube=base_20x6, turb=turb))

    # 4. Production automotive-scale flat oval (~20 mm x 1 mm inner, Dh ~ 1.9 mm)
    auto_tube = TubeParams(
        shape="flat_oval",
        outer_width=20.0 + 2 * wall_thickness_mm,
        outer_height=1.0 + 2 * wall_thickness_mm,
        wall_thickness=wall_thickness_mm,
        length=100.0,
    )
    cases.append(CaseSpec(name="mdoe_auto_20x1_smooth", tube=auto_tube, turb=TurbulatorParams(kind="none")))
    cases.append(
        CaseSpec(
            name="mdoe_auto_20x1_nodules_45deg",
            tube=auto_tube,
            turb=TurbulatorParams(
                kind="square_nodules",
                pattern="angled",
                angle_deg=45.0,
                group_spacing=4.0,
                pads_per_group=5,
                pad_size=0.8,
                pad_height=0.25,
                embed=0.1,
                end_margin=3.0,
            ),
        )
    )
    cases.append(
        CaseSpec(
            name="mdoe_auto_20x1_ribs_45deg",
            tube=auto_tube,
            turb=TurbulatorParams(
                kind="ribs",
                pattern="angled",
                angle_deg=45.0,
                group_spacing=4.0,
                rib_width=0.5,
                pad_height=0.25,
                embed=0.1,
                end_margin=3.0,
            ),
        )
    )
    return cases


def build_ed_correlation_cases(wall_thickness_mm: float = 0.6) -> list[CaseSpec]:
    """
    Compact e/Dh correlation DOE on the production 20x1 mm automotive flat-oval
    tube (Dh = 1.924 mm, AR = 20) for both 45 deg nodules and 45 deg ribs:
      - e/Dh = 0.06  (e = 0.115 mm, p/e = 16 -> spacing 1.84 mm)
      - e/Dh = 0.13  (e = 0.250 mm, p/e = 16 -> spacing 4.00 mm)
      - e/Dh = 0.18  (e = 0.350 mm, p/e = 16 -> spacing 5.60 mm)
      - Pitch checks at e = 0.250 mm: p/e = 10 (2.5 mm) and p/e = 24 (6.0 mm)
    """
    auto_tube = TubeParams(
        shape="flat_oval",
        outer_width=20.0 + 2 * wall_thickness_mm,
        outer_height=1.0 + 2 * wall_thickness_mm,
        wall_thickness=wall_thickness_mm,
        length=100.0,
    )
    ed_specs = [
        ("ed06_pe16", 0.115, 1.84),
        ("ed13_pe16", 0.250, 4.00),
        ("ed18_pe16", 0.350, 5.60),
        ("ed13_pe10", 0.250, 2.50),
        ("ed13_pe24", 0.250, 6.00),
    ]
    cases: list[CaseSpec] = [
        CaseSpec(name="mdoe_auto_20x1_smooth", tube=auto_tube, turb=TurbulatorParams(kind="none")),
    ]
    for tag, h_mm, pitch_mm in ed_specs:
        cases.append(
            CaseSpec(
                name=f"ed_auto_20x1_nodules_45deg_{tag}",
                tube=auto_tube,
                turb=TurbulatorParams(
                    kind="square_nodules",
                    pattern="angled",
                    angle_deg=45.0,
                    group_spacing=pitch_mm,
                    pads_per_group=5,
                    pad_size=0.8,
                    pad_height=h_mm,
                    embed=0.1,
                    end_margin=3.0,
                ),
            )
        )
        cases.append(
            CaseSpec(
                name=f"ed_auto_20x1_ribs_45deg_{tag}",
                tube=auto_tube,
                turb=TurbulatorParams(
                    kind="ribs",
                    pattern="angled",
                    angle_deg=45.0,
                    group_spacing=pitch_mm,
                    rib_width=0.5,
                    pad_height=h_mm,
                    embed=0.1,
                    end_margin=3.0,
                ),
            )
        )
    return cases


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


def run_cases(
    cases: list[CaseSpec],
    output_root: Path,
    l_over_dh: float | None = 20.0,
    fixed_length_mm: float | None = None,
) -> list[dict]:
    output_root.mkdir(parents=True, exist_ok=True)
    summaries: list[dict] = []

    for idx, spec in enumerate(cases, start=1):
        print(f"[{idx}/{len(cases)}] Building {spec.name}...")
        tube = spec.tube
        if fixed_length_mm is not None:
            tube = replace(tube, length=fixed_length_mm)
        elif l_over_dh is not None:
            # Compute smooth Dh first so length scales cleanly to L = (L/Dh) * Dh
            probe = build_tube(tube, TurbulatorParams(kind="none"))
            target_len = round(l_over_dh * probe.hydraulic_diameter_mm, 3)
            tube = replace(tube, length=target_len)

        result = build_tube(tube, spec.turb)
        fluid_mm = extract_fluid_domain(result)
        meta = export_case_geometry(
            case_dir=output_root / spec.name,
            tube_params=tube,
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
        choices=("verify", "doe", "aspect-ratio", "master-doe", "ed-correlation"),
        default="verify",
        help="Run 'verify', 'doe', 'aspect-ratio', 'master-doe', or 'ed-correlation'.",
    )
    parser.add_argument(
        "--dh",
        type=float,
        default=10.0,
        help="Target inner hydraulic diameter in mm for --mode aspect-ratio (default: 10.0).",
    )
    parser.add_argument(
        "--out",
        type=Path,
        default=Path(__file__).parent / "generated",
        help="Output root directory for generated cases.",
    )
    parser.add_argument(
        "--l-over-dh",
        type=float,
        default=20.0,
        help="Target dimensionless tube length L/Dh (default: 20.0).",
    )
    parser.add_argument(
        "--length",
        type=float,
        default=None,
        help="Override --l-over-dh with a fixed tube length in mm.",
    )
    parser.add_argument(
        "--case",
        type=str,
        default=None,
        help="Optional single case name to build from the selected mode (1 at a time).",
    )
    args = parser.parse_args()

    if args.mode == "verify":
        cases = build_verification_cases()
    elif args.mode == "aspect-ratio":
        cases = build_aspect_ratio_cases(target_dh_mm=args.dh)
    elif args.mode == "master-doe":
        cases = build_master_doe_cases(target_dh_mm=args.dh)
    elif args.mode == "ed-correlation":
        cases = build_ed_correlation_cases()
    else:
        cases = build_doe_cases()

    if args.case is not None:
        matches = [c for c in cases if c.name == args.case]
        if not matches:
            available = ", ".join(c.name for c in cases)
            raise SystemExit(f"Case '{args.case}' not found in mode '{args.mode}'. Available: {available}")
        cases = matches
    run_cases(cases, args.out, l_over_dh=args.l_over_dh, fixed_length_mm=args.length)


if __name__ == "__main__":
    main()
