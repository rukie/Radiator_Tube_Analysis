"""
Export crisp CAD vector (SVG) views of the radiator tube geometries directly
from CadQuery B-Rep solids (no coarse STL triangles).

Camera view: starts looking into the tube opening at z = 0, then rotates
slightly so the tail (+z) moves up and to the right.
"""

from __future__ import annotations

import sys
from pathlib import Path

import cadquery as cq

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "geometry"))

from tube_geometry import TubeParams, TurbulatorParams, build_tube


def export_svg(shape: cq.Workplane, out_svg: Path, projection_dir: tuple[float, float, float]) -> None:
    opt = {
        "width": 2400,
        "height": 1600,
        "marginLeft": 60,
        "marginTop": 60,
        "showAxes": False,
        "projectionDir": projection_dir,
        "strokeWidth": 0.2,
        "strokeColor": (20, 38, 60),
        "hiddenColor": (195, 205, 215),
        "showHidden": True,
    }
    cq.exporters.export(shape, str(out_svg), opt=opt)
    print(f"Saved SVG: {out_svg}")


def main() -> None:
    out_dir = Path(__file__).resolve().parent
    # Looking into the tube opening at z=0, tail (+z) angled up and to the right
    proj_dir = (-0.28, -0.22, 1.0)

    tube = TubeParams(
        shape="flat_oval",
        outer_width=20.0,
        outer_height=6.0,
        wall_thickness=0.6,
        length=45.0,
    )

    configs = [
        ("iso_flat_oval_smooth.svg", TurbulatorParams(kind="none")),
        ("iso_flat_oval_nodules.svg", TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=45.0)),
        ("iso_flat_oval_ribs.svg", TurbulatorParams(kind="ribs", pattern="angled", angle_deg=45.0)),
    ]
    for filename, turb in configs:
        res = build_tube(tube, turb)
        export_svg(res.tube_metal, out_dir / filename, proj_dir)


if __name__ == "__main__":
    main()
