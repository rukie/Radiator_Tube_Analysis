"""
Interior volume inversion (CFD fluid domain extraction) for radiator tubes.

Takes the output of ``geometry.tube_geometry.build_tube`` and subtracts the
internal turbulators from the tube's interior void to produce a watertight
fluid domain ready for OpenFOAM meshing (``snappyHexMesh``).

Units:
- ``fluid_mm.stl`` is kept in millimeters (matches the real 3D metal tube STL).
- ``fluid_m.stl`` is scaled by ``0.001`` to meters (OpenFOAM default units).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Optional

import cadquery as cq

from tube_geometry import (
    TubeBuildResult,
    TubeParams,
    TurbulatorParams,
    export_stl,
)


def extract_fluid_domain(build_result: TubeBuildResult) -> cq.Workplane:
    """Invert the internal tube space to create the CFD fluid volume."""
    if build_result.turbulators is not None:
        fluid = build_result.inner_void.cut(build_result.turbulators)
    else:
        fluid = build_result.inner_void
    return fluid.clean()


def scale_shape(shape: cq.Workplane | cq.Shape, factor: float = 0.001) -> cq.Shape:
    """Uniformly scale a CadQuery solid (default: mm -> meters)."""
    solid = shape.val() if isinstance(shape, cq.Workplane) else shape
    return solid.scale(factor)


def export_case_geometry(
    case_dir: Path,
    tube_params: TubeParams,
    turb_params: TurbulatorParams,
    build_result: TubeBuildResult,
    fluid_mm: cq.Workplane,
    export_meters: bool = True,
    case_name: Optional[str] = None,
) -> dict:
    """
    Write the real 3D tube STL, the inverted fluid domain STL(s), and a
    ``case_meta.json`` summary file into ``case_dir``.
    """
    case_dir = Path(case_dir)
    case_dir.mkdir(parents=True, exist_ok=True)

    metal_path = export_stl(build_result.tube_metal, case_dir / "tube_metal.stl")
    fluid_mm_path = export_stl(fluid_mm, case_dir / "fluid_mm.stl")

    fluid_m_path: Optional[Path] = None
    if export_meters:
        fluid_m = scale_shape(fluid_mm, 0.001)
        fluid_m_path = export_stl(
            fluid_m,
            case_dir / "fluid_m.stl",
            tolerance=0.00005,
            angular_tolerance=0.2,
        )

    meta = {
        "case_name": case_name or case_dir.name,
        "units_cad": "mm",
        "units_cfd": "m" if export_meters else "mm",
        "tube": tube_params.to_dict(),
        "turbulator": turb_params.to_dict(),
        "metrics": {
            "hydraulic_diameter_mm": round(build_result.hydraulic_diameter_mm, 6),
            "hydraulic_diameter_m": round(build_result.hydraulic_diameter_mm * 0.001, 9),
            "flow_area_mm2": round(build_result.flow_area_mm2, 6),
            "wetted_perimeter_mm": round(build_result.wetted_perimeter_mm, 6),
            "l_over_dh": round(tube_params.length / build_result.hydraulic_diameter_mm, 3),
        },
        "files": {
            "tube_metal_stl": metal_path.name,
            "fluid_mm_stl": fluid_mm_path.name,
            "fluid_m_stl": fluid_m_path.name if fluid_m_path else None,
        },
    }

    meta_path = case_dir / "case_meta.json"
    meta_path.write_text(json.dumps(meta, indent=2) + "\n", encoding="utf-8")
    return meta
