"""
Generate color-coded centerline cross-section plots (|U| and T) for an OpenFOAM
14 radiator tube case using a ``surfaces`` cuttingPlane (y = 0, mid-height)
and Matplotlib triangulation — no manual ParaView GUI required.

Outputs ``<case_dir>/slice_centerline.png``.

Usage (inside WSL Ubuntu with OpenFOAM 14 sourced):
    python3 run/render_slices.py run/cases/doe_flat_oval_20x6_smooth_L20_re10k
    python3 run/render_slices.py --all
"""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.tri as mtri


def _latest_slice_file(case_dir: Path, surf_name: str) -> Path | None:
    root = case_dir / "postProcessing" / surf_name
    if not root.exists():
        return None
    time_dirs = sorted(
        (d for d in root.iterdir() if d.is_dir()),
        key=lambda d: float(d.name) if d.name.replace(".", "", 1).isdigit() else -1.0,
    )
    if not time_dirs:
        return None
    latest = time_dirs[-1]
    candidates = sorted(latest.glob("midY.*"))
    return candidates[0] if candidates else None


def _run_cutting_plane(
    case_dir: Path,
    surf_name: str,
    normal: tuple[float, float, float],
    patch_name: str = "midY",
) -> None:
    nx, ny, nz = normal
    func_dict = (
        "FoamFile\n{\n    format ascii;\n    class dictionary;\n    object "
        + surf_name
        + ";\n}\n"
        "type            surfaces;\n"
        "libs            (\"libsampling.so\");\n"
        "writeControl    timeStep;\n"
        "surfaceFormat   raw;\n"
        "fields          (U T);\n"
        "interpolationScheme cellPoint;\n"
        "surfaces\n{\n"
        f"    {patch_name}\n    {{\n"
        "        type        cuttingPlane;\n"
        "        planeType   pointAndNormal;\n"
        "        point       (0 0 0);\n"
        f"        normal      ({nx} {ny} {nz});\n"
        "        interpolate true;\n"
        "    }\n"
        "}\n"
    )
    tmp_dict = case_dir / "system" / surf_name
    tmp_dict.write_text(func_dict, encoding="utf-8")
    try:
        cmd = (
            "source /opt/openfoam14/etc/bashrc && "
            f"cd '{case_dir}' && "
            f"foamPostProcess -func {surf_name} -latestTime -fields '(U T)'"
        )
        res = subprocess.run(["bash", "-lc", cmd], text=True, capture_output=True)
        if res.returncode != 0:
            raise RuntimeError(f"Surface sampling failed for {case_dir}:\n{res.stdout}\n{res.stderr}")
    finally:
        tmp_dict.unlink(missing_ok=True)


def _render_plane(
    case_dir: Path,
    surf_name: str,
    patch_name: str,
    normal: tuple[float, float, float],
    transverse_col: int,
    transverse_label: str,
    title_tag: str,
    out_name: str,
) -> Path:
    _run_cutting_plane(case_dir, surf_name, normal=normal, patch_name=patch_name)

    root = case_dir / "postProcessing" / surf_name
    time_dirs = sorted(
        (d for d in root.iterdir() if d.is_dir()),
        key=lambda d: float(d.name) if d.name.replace(".", "", 1).isdigit() else -1.0,
    )
    if not time_dirs:
        raise RuntimeError(f"Missing sampled slice directory in {root}")
    candidates = sorted(time_dirs[-1].glob(f"{patch_name}.*"))
    if not candidates:
        raise RuntimeError(f"Missing {patch_name}.* in {time_dirs[-1]}")

    data = np.loadtxt(candidates[0], comments="#")
    # Columns: x y z Ux Uy Uz T
    z_mm = data[:, 2] * 1000.0
    t_mm = data[:, transverse_col] * 1000.0
    u_mag = np.linalg.norm(data[:, 3:6], axis=1)
    t_k = data[:, 6]

    tri = mtri.Triangulation(z_mm, t_mm)
    z_pts = z_mm[tri.triangles]
    t_pts = t_mm[tri.triangles]
    max_edge = np.maximum.reduce([
        np.hypot(z_pts[:, 0] - z_pts[:, 1], t_pts[:, 0] - t_pts[:, 1]),
        np.hypot(z_pts[:, 1] - z_pts[:, 2], t_pts[:, 1] - t_pts[:, 2]),
        np.hypot(z_pts[:, 2] - z_pts[:, 0], t_pts[:, 2] - t_pts[:, 0]),
    ])
    med = float(np.median(max_edge))
    tri.set_mask(max_edge > 5.0 * med)

    fig, axes = plt.subplots(2, 1, figsize=(10.5, 4.4), sharex=True)
    tc1 = axes[0].tricontourf(tri, u_mag, levels=32, cmap="turbo")
    fig.colorbar(tc1, ax=axes[0], label="|U| (m/s)", pad=0.015)
    axes[0].set_ylabel(transverse_label)
    axes[0].set_title(f"{case_dir.name} — {title_tag}: Velocity Magnitude")
    axes[0].set_aspect("auto")

    tc2 = axes[1].tricontourf(tri, t_k, levels=32, cmap="coolwarm")
    fig.colorbar(tc2, ax=axes[1], label="T (K)", pad=0.015)
    axes[1].set_xlabel("Axial position z (mm)")
    axes[1].set_ylabel(transverse_label)
    axes[1].set_title("Temperature Field (K)")
    axes[1].set_aspect("auto")

    fig.tight_layout()
    out_png = case_dir / out_name
    fig.savefig(out_png, dpi=180)
    plt.close(fig)
    print(f"Saved slice: {out_png}")
    return out_png


def render_case_slice(case_dir: Path) -> tuple[Path, Path]:
    top_png = _render_plane(
        case_dir,
        surf_name="centerline_slice",
        patch_name="midY",
        normal=(0.0, 1.0, 0.0),
        transverse_col=0,
        transverse_label="x (mm)",
        title_tag="Top-Down Slice (y = 0)",
        out_name="slice_centerline.png",
    )
    side_png = _render_plane(
        case_dir,
        surf_name="side_slice",
        patch_name="midX",
        normal=(1.0, 0.0, 0.0),
        transverse_col=1,
        transverse_label="y (mm)",
        title_tag="Side-Elevation Slice (x = 0)",
        out_name="slice_side.png",
    )
    return top_png, side_png


def main() -> None:
    parser = argparse.ArgumentParser(description="Render centerline |U| and T slices from OpenFOAM 14.")
    parser.add_argument("case_dir", nargs="?", type=Path, help="OpenFOAM case directory")
    parser.add_argument("--all", action="store_true", help="Render all cases in run/cases/")
    args = parser.parse_args()

    if args.all:
        cases_root = Path(__file__).resolve().parent / "cases"
        targets = sorted(
            p for p in cases_root.iterdir()
            if p.is_dir() and (p / "postprocess_summary.json").exists()
        )
    elif args.case_dir is not None:
        targets = [args.case_dir]
    else:
        parser.error("Provide a case_dir or --all")

    for c in targets:
        render_case_slice(c)


if __name__ == "__main__":
    main()
