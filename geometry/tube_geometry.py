"""
Generic 3D radiator tube and internal turbulator generator using CadQuery.

All dimensions are in millimeters (mm) and the tube flows along the +Z axis.
This module creates the *real 3D metal tube geometry* (tube wall + internal
turbulators) so exported STLs can be inspected like production CAD parts.

To extract the inverted CFD fluid domain, pass the result to
``geometry.fluid_domain.extract_fluid_domain``.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, asdict
from pathlib import Path
from typing import Literal, Optional

import cadquery as cq

TubeShape = Literal["circle", "oval", "rectangle", "flat_oval"]
TurbulatorKind = Literal["none", "square_nodules", "ribs"]
TurbulatorPattern = Literal["grid", "angled"]


# ---------------------------------------------------------------------------
# Engineering parameter definitions (all lengths in mm)
# ---------------------------------------------------------------------------

@dataclass
class TubeParams:
    """Parameters defining the outer/inner cross-section and length of a tube."""

    shape: TubeShape = "flat_oval"
    outer_width: float = 24.0      # Major width (X direction)
    outer_height: float = 8.0      # Minor height / thickness (Y direction)
    wall_thickness: float = 0.6    # Uniform wall thickness
    length: float = 120.0          # Total tube length (Z direction)
    corner_radius: float = 1.0     # Used only for "rectangle" shape (0 = sharp)

    def validate(self) -> None:
        if self.outer_width <= 0 or self.outer_height <= 0 or self.length <= 0:
            raise ValueError("outer_width, outer_height, and length must be > 0")
        if self.wall_thickness <= 0:
            raise ValueError("wall_thickness must be > 0")
        if self.inner_width <= 0 or self.inner_height <= 0:
            raise ValueError("Wall thickness is too large for outer dimensions")
        if self.shape == "flat_oval" and self.inner_width <= self.inner_height:
            raise ValueError("flat_oval requires outer_width > outer_height")

    @property
    def inner_width(self) -> float:
        return self.outer_width - 2.0 * self.wall_thickness

    @property
    def inner_height(self) -> float:
        return self.outer_height - 2.0 * self.wall_thickness

    @property
    def inner_flat_span(self) -> float:
        """Width of the flat top/bottom interior wall available for turbulators."""
        if self.shape == "flat_oval":
            return self.inner_width - self.inner_height
        if self.shape == "rectangle":
            return max(0.0, self.inner_width - 2.0 * self.corner_radius)
        if self.shape == "oval":
            return self.inner_width * 0.5
        return 0.0

    def to_dict(self) -> dict:
        data = asdict(self)
        data["inner_width"] = self.inner_width
        data["inner_height"] = self.inner_height
        return data


@dataclass
class TurbulatorParams:
    """Parameters defining internal turbulators on the top and bottom walls."""

    kind: TurbulatorKind = "none"
    pattern: TurbulatorPattern = "angled"
    angle_deg: float = 35.0          # Pattern angle relative to Z axis (for angled/ribs)
    group_spacing: float = 10.0      # Axial spacing between turbulator groups (mm)
    top_offset_fraction: float = 0.5 # Axial stagger of top wall relative to bottom (0..1)
    pads_per_group: int = 4          # Number of square nodules per group
    pad_size: float = 1.3            # Width and length of each square nodule (mm)
    pad_height: float = 0.7          # Protrusion height into the fluid (mm)
    rib_width: float = 1.0           # Axial width of a continuous rib (mm)
    embed: float = 0.15              # Overlap into tube wall for clean boolean union (mm)
    flat_width_coverage: float = 0.85
    end_margin: float = 5.0          # Smooth entry/exit margin without turbulators (mm)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TubeBuildResult:
    """Container holding the generated 3D CAD solids and key engineering metrics."""

    tube_metal: cq.Workplane
    inner_void: cq.Workplane
    turbulators: Optional[cq.Shape]
    hydraulic_diameter_mm: float
    flow_area_mm2: float
    wetted_perimeter_mm: float


# ---------------------------------------------------------------------------
# Cross-section & metric helpers
# ---------------------------------------------------------------------------

def _make_profile_wire(wp: cq.Workplane, shape: TubeShape, width: float, height: float, corner_radius: float = 0.0) -> cq.Workplane:
    if shape == "circle":
        return wp.circle(height / 2.0)
    if shape == "flat_oval":
        return wp.slot2D(width, height)
    if shape == "oval":
        return wp.ellipse(width / 2.0, height / 2.0)
    if shape == "rectangle":
        prof = wp.rect(width, height)
        if corner_radius > 0:
            prof = prof.vertices().fillet(corner_radius)
        return prof
    raise ValueError(f"Unsupported tube shape: {shape}")


def compute_inner_metrics(params: TubeParams) -> tuple[float, float, float]:
    """Return (hydraulic_diameter_mm, flow_area_mm2, wetted_perimeter_mm)."""
    w = params.inner_width
    h = params.inner_height

    if params.shape == "circle":
        area = math.pi * (h / 2.0) ** 2
        perim = math.pi * h
    elif params.shape == "flat_oval":
        flat = w - h
        area = flat * h + math.pi * (h / 2.0) ** 2
        perim = 2.0 * flat + math.pi * h
    elif params.shape == "oval":
        a, b = w / 2.0, h / 2.0
        area = math.pi * a * b
        # Ramanujan approximation for ellipse perimeter
        h_val = ((a - b) ** 2) / ((a + b) ** 2)
        perim = math.pi * (a + b) * (1.0 + (3.0 * h_val) / (10.0 + math.sqrt(4.0 - 3.0 * h_val)))
    elif params.shape == "rectangle":
        area = w * h
        perim = 2.0 * (w + h)
    else:
        raise ValueError(f"Unsupported tube shape: {params.shape}")

    dh = 4.0 * area / perim
    return dh, area, perim


# ---------------------------------------------------------------------------
# Turbulator builders
# ---------------------------------------------------------------------------

def _z_positions(length: float, end_margin: float, group_spacing: float, offset: float) -> list[float]:
    z0 = end_margin + offset
    zmax = length - end_margin
    if z0 > zmax or group_spacing <= 0:
        return []
    n = int(math.floor((zmax - z0) / group_spacing)) + 1
    return [z0 + i * group_spacing for i in range(n)]


def _fuse_solids(solids: list[cq.Shape]) -> Optional[cq.Shape]:
    if not solids:
        return None
    combined = solids[0]
    for s in solids[1:]:
        combined = combined.fuse(s)
    return combined


def _build_square_nodules(tube: TubeParams, turb: TurbulatorParams) -> Optional[cq.Shape]:
    flat_span = tube.inner_flat_span
    x_margin = max(0.5 * turb.pad_size, 0.3)
    usable_span = flat_span - 2.0 * x_margin
    if usable_span <= 0:
        raise ValueError("Square nodule pad_size is too large for the tube's flat width.")

    target_x_span = max(usable_span * turb.flat_width_coverage, 2.0 * turb.pad_size)
    intervals = max(1, turb.pads_per_group - 1)

    if turb.pattern == "grid" or abs(turb.angle_deg) < 1e-6:
        step_dx = target_x_span / intervals
        step_dz = 0.0
    else:
        tan_a = math.tan(math.radians(turb.angle_deg))
        total_dz = target_x_span / abs(tan_a)
        step_dz = total_dz / intervals
        step_dx = tan_a * step_dz

    mid = (turb.pads_per_group - 1) / 2.0
    solids: list[cq.Shape] = []

    for top, offset_frac in ((False, 0.0), (True, turb.top_offset_fraction)):
        y_wall = (tube.inner_height / 2.0) if top else -(tube.inner_height / 2.0)
        inward_sign = -1.0 if top else 1.0
        box_h = turb.pad_height + turb.embed
        y_center = y_wall + inward_sign * (turb.pad_height - turb.embed) / 2.0

        for z_center in _z_positions(tube.length, turb.end_margin, turb.group_spacing, offset_frac * turb.group_spacing):
            for i in range(turb.pads_per_group):
                local_x = (i - mid) * step_dx
                local_z = z_center + (i - mid) * step_dz

                if local_z < turb.end_margin or local_z > (tube.length - turb.end_margin):
                    continue
                if abs(local_x) > (usable_span / 2.0):
                    continue

                pad = (
                    cq.Workplane("XY")
                    .box(turb.pad_size, box_h, turb.pad_size, centered=True)
                    .translate((local_x, y_center, local_z))
                    .val()
                )
                solids.append(pad)

    return _fuse_solids(solids)


def _build_ribs(tube: TubeParams, turb: TurbulatorParams) -> Optional[cq.Shape]:
    flat_span = tube.inner_flat_span
    usable_span = flat_span * turb.flat_width_coverage
    if usable_span <= 0:
        raise ValueError("Tube shape has insufficient flat span for ribs.")

    angle = 0.0 if turb.pattern == "grid" else turb.angle_deg
    rib_z_margin = max(
        turb.end_margin,
        0.5 * usable_span * abs(math.sin(math.radians(angle))) + 0.5 * turb.rib_width + 0.5,
    )
    solids: list[cq.Shape] = []

    for top, offset_frac in ((False, 0.0), (True, turb.top_offset_fraction)):
        y_wall = (tube.inner_height / 2.0) if top else -(tube.inner_height / 2.0)
        inward_sign = -1.0 if top else 1.0
        box_h = turb.pad_height + turb.embed
        y_center = y_wall + inward_sign * (turb.pad_height - turb.embed) / 2.0

        for z_center in _z_positions(tube.length, rib_z_margin, turb.group_spacing, offset_frac * turb.group_spacing):
            rib = (
                cq.Workplane("XY")
                .box(usable_span, box_h, turb.rib_width, centered=True)
                .rotate((0, 0, 0), (0, 1, 0), angle)
                .translate((0.0, y_center, z_center))
                .val()
            )
            solids.append(rib)

    return _fuse_solids(solids)


def build_turbulators(tube: TubeParams, turb: TurbulatorParams) -> Optional[cq.Shape]:
    """Build internal turbulators as a single fused CadQuery Shape (or None)."""
    if turb.kind == "none":
        return None
    if tube.shape == "circle":
        raise ValueError("Turbulators on circular tubes are not yet implemented.")
    if turb.kind == "square_nodules":
        return _build_square_nodules(tube, turb)
    if turb.kind == "ribs":
        return _build_ribs(tube, turb)
    raise ValueError(f"Unsupported turbulator kind: {turb.kind}")


# ---------------------------------------------------------------------------
# Main builder & export helper
# ---------------------------------------------------------------------------

def build_tube(tube_params: TubeParams, turb_params: Optional[TurbulatorParams] = None) -> TubeBuildResult:
    """
    Build the real 3D metal tube solid, its interior void, and its turbulators.
    """
    tube_params.validate()
    turb = turb_params or TurbulatorParams(kind="none")

    outer = _make_profile_wire(
        cq.Workplane("XY"), tube_params.shape, tube_params.outer_width, tube_params.outer_height, tube_params.corner_radius
    ).extrude(tube_params.length)

    inner_void = _make_profile_wire(
        cq.Workplane("XY"), tube_params.shape, tube_params.inner_width, tube_params.inner_height, max(0.0, tube_params.corner_radius - tube_params.wall_thickness)
    ).extrude(tube_params.length)

    tube_shell = outer.cut(inner_void)
    turbulators = build_turbulators(tube_params, turb)

    tube_metal = tube_shell.union(turbulators) if turbulators is not None else tube_shell
    dh, area, perim = compute_inner_metrics(tube_params)

    return TubeBuildResult(
        tube_metal=tube_metal,
        inner_void=inner_void,
        turbulators=turbulators,
        hydraulic_diameter_mm=dh,
        flow_area_mm2=area,
        wetted_perimeter_mm=perim,
    )


def export_stl(shape: cq.Workplane | cq.Shape, out_path: Path, tolerance: float = 0.05, angular_tolerance: float = 0.2) -> Path:
    """Export a CadQuery solid to STL, creating parent directories if needed."""
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    cq.exporters.export(
        shape,
        str(out_path),
        exportType="STL",
        tolerance=tolerance,
        angularTolerance=angular_tolerance,
    )
    return out_path


if __name__ == "__main__":
    default_tube = TubeParams()
    default_turb = TurbulatorParams(kind="square_nodules", pattern="angled", angle_deg=35.0)
    result = build_tube(default_tube, default_turb)

    out_file = Path(__file__).parent / "generated" / "example_tube_metal.stl"
    export_stl(result.tube_metal, out_file)
    print(f"Exported 3D metal tube to: {out_file}")
    print(f"Hydraulic diameter (Dh): {result.hydraulic_diameter_mm:.3f} mm")
