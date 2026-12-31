"""
Generate engineering summary plots for the 20x1 mm e/Dh & p/e correlation DOE
from all currently completed cases in run/cases/.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

GEOMS = [
    ("mdoe_auto_20x1_smooth", "Smooth baseline (20×1 mm)", "k", "-", "o"),
    ("ed_auto_20x1_nodules_45deg_ed06_pe16", "Nodules e/Dh=0.06, p/e=16", "#1f77b4", "--", "s"),
    ("ed_auto_20x1_nodules_45deg_ed13_pe16", "Nodules e/Dh=0.13, p/e=16", "#1f77b4", "-", "s"),
    ("ed_auto_20x1_nodules_45deg_ed18_pe16", "Nodules e/Dh=0.18, p/e=16", "#0b3d91", "-", "^"),
    ("ed_auto_20x1_nodules_45deg_ed13_pe10", "Nodules e/Dh=0.13, p/e=10", "#17becf", ":", "D"),
    ("ed_auto_20x1_nodules_45deg_ed13_pe24", "Nodules e/Dh=0.13, p/e=24", "#6baed6", "-.", "v"),
    ("ed_auto_20x1_ribs_45deg_ed06_pe16", "Ribs e/Dh=0.06, p/e=16", "#d62728", "--", "s"),
    ("ed_auto_20x1_ribs_45deg_ed13_pe16", "Ribs e/Dh=0.13, p/e=16", "#d62728", "-", "s"),
    ("ed_auto_20x1_ribs_45deg_ed18_pe16", "Ribs e/Dh=0.18, p/e=16", "#8c1515", "-", "^"),
    ("ed_auto_20x1_ribs_45deg_ed13_pe10", "Ribs e/Dh=0.13, p/e=10", "#ff7f0e", ":", "D"),
    ("ed_auto_20x1_ribs_45deg_ed13_pe24", "Ribs e/Dh=0.13, p/e=24", "#fdae6b", "-.", "v"),
]


def load_data(cases_root: Path) -> dict[str, dict[float, dict]]:
    data: dict[str, dict[float, dict]] = {}
    for g, *_ in GEOMS:
        pts: dict[float, dict] = {}
        for p in sorted(cases_root.glob(f"{g}_*/postprocess_summary.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            pts[float(d["Re"])] = d
        if pts:
            data[g] = pts
    return data


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    cases_root = root / "run" / "cases"
    data = load_data(cases_root)
    smooth = data.get("mdoe_auto_20x1_smooth", {})

    total_cases = sum(len(v) for v in data.values())
    fig, axes = plt.subplots(2, 2, figsize=(14, 10), dpi=160)
    ax_nu, ax_f, ax_rat, ax_pec = axes.flat

    # Reference curves
    re_lam = np.linspace(500, 2000, 50)
    re_turb = np.linspace(3000, 20000, 100)
    f_pet = (0.790 * np.log(re_turb) - 1.64) ** (-2)
    pr = 9.058
    nu_gn = ((f_pet / 8.0) * (re_turb - 1000.0) * pr) / (
        1.0 + 12.7 * np.sqrt(f_pet / 8.0) * (pr ** (2.0 / 3.0) - 1.0)
    )
    ax_nu.plot(re_turb, nu_gn, color="gray", ls=":", lw=1.8, label="Gnielinski FD (smooth)")
    ax_f.plot(re_lam, 89.9 / re_lam, color="gray", ls=":", lw=1.5, label="Shah–London 20:1 FD (89.9/Re)")
    ax_f.plot(re_turb, f_pet, color="gray", ls="--", lw=1.5, label="Petukhov (smooth)")

    for g, label, color, ls, marker in GEOMS:
        if g not in data:
            continue
        pts = data[g]
        res = sorted(pts.keys())
        nus = [pts[r]["Nu"] for r in res]
        fs = [pts[r]["f_darcy"] for r in res]
        lw = 2.4 if g == "mdoe_auto_20x1_smooth" else 1.7
        ax_nu.plot(res, nus, color=color, ls=ls, marker=marker, ms=4.5, lw=lw, label=f"{label} ({len(res)}/10)")
        ax_f.plot(res, fs, color=color, ls=ls, marker=marker, ms=4.5, lw=lw)

        if g != "mdoe_auto_20x1_smooth":
            r_common = [r for r in res if r in smooth]
            nu_rat = [pts[r]["Nu"] / smooth[r]["Nu"] for r in r_common]
            f_rat = [pts[r]["f_darcy"] / smooth[r]["f_darcy"] for r in r_common]
            pec = [nr / (fr ** (1.0 / 3.0)) for nr, fr in zip(nu_rat, f_rat)]
            ax_rat.plot(r_common, nu_rat, color=color, ls=ls, marker=marker, ms=4.5, lw=lw)
            ax_pec.plot(r_common, pec, color=color, ls=ls, marker=marker, ms=4.5, lw=lw)

    for ax in (ax_nu, ax_f, ax_rat, ax_pec):
        ax.set_xscale("log")
        ax.grid(True, which="both", ls=":", alpha=0.45)
        ax.axvspan(2000, 3500, color="#f0f0f0", alpha=0.6, zorder=0)
        ax.set_xlabel("Reynolds Number, Re")

    ax_nu.set_ylabel("Nusselt Number, Nu")
    ax_nu.set_title("Heat Transfer (Nu vs. Re)")
    ax_f.set_yscale("log")
    ax_f.set_ylabel("Darcy Friction Factor, f")
    ax_f.set_title("Pressure Drop (f vs. Re)")
    ax_f.legend(fontsize=8, loc="upper right")

    ax_rat.axhline(1.0, color="k", ls=":", lw=1.0)
    ax_rat.set_ylabel("Enhancement Ratio, Nu / Nu₀")
    ax_rat.set_title("Heat Transfer Enhancement vs. Smooth")

    ax_pec.axhline(1.0, color="k", ls="--", lw=1.2)
    ax_pec.set_ylabel("PEC = (Nu/Nu₀) / (f/f₀)^(1/3)")
    ax_pec.set_title("Thermal Performance Factor (PEC > 1 = Net Gain)")

    handles, labels = ax_nu.get_legend_handles_labels()
    fig.suptitle(
        f"20×1 mm Automotive Flat-Oval Tube e/Dh & p/e DOE ({total_cases}/110 Cases Completed, Pr = 9.06, L/Dh = 20)",
        fontsize=13,
        fontweight="bold",
        y=0.98,
    )
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=8.5, frameon=True, bbox_to_anchor=(0.5, 0.01))
    fig.tight_layout(rect=(0.0, 0.13, 1.0, 0.95))

    out_path = root / "report" / "fig_ed_doe_preview.png"
    fig.savefig(out_path)
    print(f"Saved {out_path} ({total_cases} cases across {len(data)} geometries)")


if __name__ == "__main__":
    main()
