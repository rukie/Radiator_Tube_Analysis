"""
Render 3D isometric PNG views of generated tube geometries from ``tube_metal.stl``
using pure NumPy + Matplotlib (no extra GUI/VTK dependencies).

Outputs:
- report/iso_flat_oval_smooth.png
- report/iso_flat_oval_nodules.png
- report/iso_flat_oval_ribs.png
"""

from __future__ import annotations

import struct
from pathlib import Path

import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection


def load_stl_triangles(stl_path: Path) -> np.ndarray:
    """Load binary or ASCII STL into shape (N, 3, 3) float32 array."""
    raw = stl_path.read_bytes()
    if len(raw) >= 84:
        n_tris = struct.unpack("<I", raw[80:84])[0]
        if 84 + n_tris * 50 == len(raw):
            dt = np.dtype([
                ("normal", "<f4", (3,)),
                ("v", "<f4", (3, 3)),
                ("attr", "<u2"),
            ])
            arr = np.frombuffer(raw, dtype=dt, count=n_tris, offset=84)
            return arr["v"].copy()

    # Fallback: ASCII STL
    verts: list[list[float]] = []
    for line in raw.decode("utf-8", errors="ignore").splitlines():
        s = line.strip()
        if s.startswith("vertex "):
            parts = s.split()
            verts.append([float(parts[1]), float(parts[2]), float(parts[3])])
    return np.array(verts, dtype=np.float32).reshape(-1, 3, 3)


def render_iso(stl_path: Path, out_png: Path, title: str, color: str = "#8fa8bf", max_z: float = 55.0) -> None:
    tris = load_stl_triangles(stl_path)
    # Clip to a short front section so internal nodules/ribs are clearly visible
    tri_z_min = tris[:, :, 2].min(axis=1)
    tris = tris[tri_z_min <= max_z]
    tris = tris.copy()
    tris[:, :, 2] = np.clip(tris[:, :, 2], 0.0, max_z)
    # Show half-section (y <= 0) for turbulated tubes so interior features are visible
    if "nodule" in stl_path.parent.name or "rib" in stl_path.parent.name:
        tri_y_min = tris[:, :, 1].min(axis=1)
        tris = tris[tri_y_min <= 0.2]

    fig = plt.figure(figsize=(6.4, 4.2))
    ax = fig.add_subplot(111, projection="3d")
    coll = Poly3DCollection(
        tris,
        facecolor=color,
        edgecolor="#2b3a4a",
        linewidths=0.12,
        alpha=0.92,
    )
    ax.add_collection3d(coll)

    pts = tris.reshape(-1, 3)
    ax.set_xlim(pts[:, 0].min(), pts[:, 0].max())
    ax.set_ylim(pts[:, 1].min(), pts[:, 1].max())
    ax.set_zlim(pts[:, 2].min(), pts[:, 2].max())
    ax.set_box_aspect((max(np.ptp(pts[:, 0]), 1.0), max(np.ptp(pts[:, 1]), 1.0), max(np.ptp(pts[:, 2]), 1.0)))
    ax.view_init(elev=24, azim=-48)
    ax.set_xlabel("x (mm)", labelpad=2)
    ax.set_ylabel("y (mm)", labelpad=2)
    ax.set_zlabel("z (mm)", labelpad=2)
    ax.set_title(title, fontsize=10.5, pad=6)
    fig.tight_layout()
    fig.savefig(out_png, dpi=180)
    plt.close(fig)
    print(f"Saved iso: {out_png} ({len(tris)} tris)")


def main() -> None:
    repo = Path(__file__).resolve().parent.parent
    gen = repo / "geometry" / "generated"
    out_dir = Path(__file__).resolve().parent

    targets = [
        ("doe_flat_oval_20x6_smooth", "iso_flat_oval_smooth.png", "Flat Oval 20x6 — Smooth (Isometric)", "#7aa6c2"),
        ("doe_flat_oval_20x6_nodules_45deg", "iso_flat_oval_nodules.png", "Flat Oval 20x6 — 45° Square Nodules (Cutaway)", "#d98c5f"),
        ("doe_flat_oval_20x6_ribs_45deg", "iso_flat_oval_ribs.png", "Flat Oval 20x6 — 45° Angled Ribs (Cutaway)", "#77b28c"),
    ]
    for folder, png_name, title, color in targets:
        stl = gen / folder / "tube_metal.stl"
        if stl.exists():
            render_iso(stl, out_dir / png_name, title, color=color)
        else:
            print(f"Skipping missing {stl}")


if __name__ == "__main__":
    main()
