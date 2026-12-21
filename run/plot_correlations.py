"""
Plot CFD Nusselt number results against the empirical Gnielinski correlation
(and Dittus-Boelter for reference).

Reads all ``run/cases/*/postprocess_summary.json`` files and saves a chart to
``run/cases/nusselt_vs_gnielinski.png``.

Usage:
    python3 run/plot_correlations.py
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from run_cfd import FluidProperties, dittus_boelter_cooling


def petukhov_friction_factor(re: float) -> float:
    return (0.790 * math.log(re) - 1.64) ** (-2.0)


def gnielinski_nu(re: float, pr: float) -> float:
    f = petukhov_friction_factor(re)
    return ((f / 8.0) * (re - 1000.0) * pr) / (
        1.0 + 12.7 * math.sqrt(f / 8.0) * (pr ** (2.0 / 3.0) - 1.0)
    )


def main() -> None:
    cases_dir = Path(__file__).resolve().parent / "cases"
    summaries = sorted(cases_dir.glob("*/postprocess_summary.json"))

    fluid = FluidProperties()
    pr = fluid.pr

    re_vals = np.linspace(3000.0, 40000.0, 200)
    nu_gn = np.array([gnielinski_nu(r, pr) for r in re_vals])
    nu_db = np.array([dittus_boelter_cooling(r, pr) for r in re_vals])

    fig, ax = plt.subplots(figsize=(8.5, 5.5))
    ax.plot(re_vals, nu_gn, label=f"Gnielinski (Pr = {pr:.2f})", linewidth=2.2, color="#1f77b4")
    ax.plot(re_vals, nu_db, label=f"Dittus-Boelter cooling (Pr = {pr:.2f})", linestyle="--", linewidth=1.8, color="#7f7f7f")

    for path in summaries:
        data = json.loads(path.read_text(encoding="utf-8"))
        name = data["case"].lower()
        if "circle" in name or "round" in name:
            marker = "o"
        elif "flat_oval" in name:
            marker = "D"
        elif "oval" in name:
            marker = "^"
        elif "rect" in name:
            marker = "s"
        else:
            marker = "o"

        is_turb = any(k in name for k in ("nodule", "rib", "turb"))
        facecolor = "none" if is_turb else None
        edgecolor = "#d62728" if is_turb else "#2ca02c"
        ax.scatter(
            data["Re"],
            data["Nu"],
            s=52,
            marker=marker,
            alpha=0.82,
            linewidths=1.4,
            facecolors=facecolor if is_turb else edgecolor,
            edgecolors=edgecolor,
            zorder=5,
            label=f"CFD: {data['case']} (Nu={data['Nu']:.1f})",
        )

    ax.set_title("Nusselt Number: OpenFOAM CFD vs. Gnielinski Correlation (50/50 Water-Glycol)")
    ax.set_xlabel("Reynolds Number (Re)")
    ax.set_ylabel("Nusselt Number (Nu)")
    ax.grid(True, alpha=0.3)
    ax.legend(loc="upper left", fontsize=8.5)
    fig.tight_layout()

    out_png = cases_dir / "nusselt_vs_gnielinski.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out_png, dpi=150)
    print(f"Saved plot: {out_png}")


if __name__ == "__main__":
    main()
