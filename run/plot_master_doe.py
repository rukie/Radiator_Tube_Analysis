"""
Generate publication-grade summary charts for the Radiator Tube Analysis monograph:
  1. report/fig_h_vs_re.png            (Heat transfer coefficient h vs. Re)
  2. report/fig_f_vs_re.png            (Darcy friction factor f vs. Re)
  3. report/fig_nu_vs_re.png           (Nusselt number Nu vs. Re + Gnielinski / Dittus-Boelter)
  4. report/fig_dp_vs_re.png           (Pressure drop dP vs. Re)
  5. report/fig_correlation_parity.png (CFD vs. Classical Correlation Predicted Nu)

All legends are placed cleanly BELOW the plot area so they never obscure data.
"""

from __future__ import annotations

import glob
import json
import math
from collections import defaultdict
from pathlib import Path

import matplotlib.pyplot as plt
import numpy as np

REPO_ROOT = Path(__file__).resolve().parent.parent
CASES_DIR = REPO_ROOT / "run" / "cases"
REPORT_DIR = REPO_ROOT / "report"

# Group definitions: prefix -> (display label, color, marker, linestyle)
SERIES_MAP = {
    "mdoe_shape_circle_10mm_smooth": ("Circle 10 mm (Smooth)", "#1f77b4", "o", "-"),
    "mdoe_shape_oval_20x6_smooth": ("Oval 20x6 (Smooth)", "#ff7f0e", "s", "-"),
    "mdoe_shape_rect_20x6_smooth": ("Rect 20x6 (Smooth)", "#2ca02c", "^", "-"),
    "mdoe_shape_flat_oval_20x6_smooth": ("Flat Oval 20x6 (Smooth)", "#d62728", "D", "-"),
    "ar_04_flat_oval_dh10_smooth": ("Flat Oval AR=4 (Dh=10)", "#9467bd", "v", "--"),
    "ar_12_flat_oval_dh10_smooth": ("Flat Oval AR=12 (Dh=10)", "#8c564b", "<", "--"),
    "ar_20_flat_oval_dh10_smooth": ("Flat Oval AR=20 (Dh=10)", "#e377c2", ">", "--"),
    "mdoe_flat_oval_20x6_nodules_45deg": ("Flat Oval 20x6 (Nodules 45 deg)", "#17becf", "P", "-."),
    "mdoe_flat_oval_20x6_ribs_45deg": ("Flat Oval 20x6 (Ribs 45 deg)", "#bcbd22", "X", "-."),
    "mdoe_auto_20x1_smooth": ("Auto Flat Oval 20x1 (Smooth)", "#000000", "*", ":"),
    "mdoe_auto_20x1_nodules_45deg": ("Auto Flat Oval 20x1 (Nodules 45 deg)", "#006400", "P", "--"),
    "mdoe_auto_20x1_ribs_45deg": ("Auto Flat Oval 20x1 (Ribs 45 deg)", "#8b0000", "X", "-."),
}


def load_master_series() -> dict[str, list[dict]]:
    grouped: dict[str, list[dict]] = defaultdict(list)
    for p in sorted(glob.glob(str(CASES_DIR / "*" / "postprocess_summary.json"))):
        d = json.loads(Path(p).read_text(encoding="utf-8"))
        name = d["case"]
        if not name.endswith(("_lam", "_sst")):
            continue
        for prefix in SERIES_MAP:
            if name.startswith(prefix + "_"):
                grouped[prefix].append(d)
                break
    for k in grouped:
        grouped[k].sort(key=lambda x: x["Re"])
    return grouped


def _style_and_save(fig, ax, xlabel: str, ylabel: str, title: str, out_path: Path, log_y: bool = False) -> None:
    ax.set_xlabel(xlabel, fontsize=11)
    ax.set_ylabel(ylabel, fontsize=11)
    ax.set_title(title, fontsize=12, fontweight="bold", pad=10)
    ax.set_xscale("log")
    if log_y:
        ax.set_yscale("log")
    ax.grid(True, which="both", linestyle=":", alpha=0.5)
    ax.legend(
        loc="upper center",
        bbox_to_anchor=(0.5, -0.16),
        ncol=2,
        frameon=True,
        fontsize=8.5,
    )
    fig.tight_layout()
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {out_path}")


def plot_metric_vs_re(grouped: dict[str, list[dict]], key: str, ylabel: str, title: str, filename: str, log_y: bool = False, add_correlations: bool = False) -> None:
    fig, ax = plt.subplots(figsize=(8.2, 5.4))
    for prefix, (label, color, marker, ls) in SERIES_MAP.items():
        pts = grouped.get(prefix, [])
        if not pts:
            continue
        xs = [p["Re"] for p in pts]
        ys = [p[key] for p in pts]
        ax.plot(xs, ys, label=label, color=color, marker=marker, linestyle=ls, linewidth=1.7, markersize=6)

    if add_correlations:
        re_turb = np.geomspace(3000, 12000, 60)
        pr = 9.058
        f_pet = (0.790 * np.log(re_turb) - 1.64) ** -2
        nu_gn = ((f_pet / 8.0) * (re_turb - 1000.0) * pr) / (1.0 + 12.7 * np.sqrt(f_pet / 8.0) * (pr ** (2.0 / 3.0) - 1.0))
        nu_db = 0.023 * (re_turb ** 0.8) * (pr ** 0.3)
        ax.plot(re_turb, nu_gn, "k--", linewidth=1.5, alpha=0.8, label="Gnielinski FD (Smooth Circle)")
        ax.plot(re_turb, nu_db, "k:", linewidth=1.5, alpha=0.8, label="Dittus-Boelter (Cooling)")

    _style_and_save(fig, ax, "Reynolds Number, Re (-)", ylabel, title, REPORT_DIR / filename, log_y=log_y)


def plot_correlation_parity(grouped: dict[str, list[dict]]) -> None:
    fig, ax = plt.subplots(figsize=(7.2, 5.6))

    # 1. Laminar developing circle vs. Hausen (1943)
    pr = 9.058
    l_over_dh = 20.0
    lam_pred, lam_cfd = [], []
    for p in grouped.get("mdoe_shape_circle_10mm_smooth", []):
        if p["Re"] <= 2000:
            gz = p["Re"] * pr / l_over_dh
            nu_h = 3.66 + (0.0668 * gz) / (1.0 + 0.04 * (gz ** (2.0 / 3.0)))
            lam_pred.append(nu_h)
            lam_cfd.append(p["Nu"])
    ax.scatter(lam_pred, lam_cfd, color="#1f77b4", marker="o", s=70, label="Laminar Circle vs. Hausen (1943)")

    # 2. Option 1 FD Pr=1.0 (AR=1 circle) vs. Shah & London (3.66)
    ax.scatter([3.66], [3.83], color="#2ca02c", marker="^", s=85, label="FD Circle (Re=100, Pr=1) vs. Shah & London")

    # 3. Turbulent smooth shapes (Re=5k, 10k) vs. Gnielinski FD
    turb_pred, turb_cfd = [], []
    for prefix in (
        "mdoe_shape_circle_10mm_smooth",
        "mdoe_shape_oval_20x6_smooth",
        "mdoe_shape_rect_20x6_smooth",
        "mdoe_shape_flat_oval_20x6_smooth",
        "ar_04_flat_oval_dh10_smooth",
        "ar_12_flat_oval_dh10_smooth",
        "ar_20_flat_oval_dh10_smooth",
    ):
        for p in grouped.get(prefix, []):
            if p["Re"] >= 5000 and p.get("Nu_Gnielinski_FD"):
                turb_pred.append(p["Nu_Gnielinski_FD"])
                turb_cfd.append(p["Nu"])
    ax.scatter(turb_pred, turb_cfd, color="#d62728", marker="D", s=55, alpha=0.85, label="Turbulent Smooth Tubes vs. Gnielinski FD")

    # 1:1 line and +/- 15% bands
    line_x = np.linspace(2, 105, 100)
    ax.plot(line_x, line_x, "k-", linewidth=1.3, label="1:1 Exact Agreement")
    ax.plot(line_x, 1.15 * line_x, "k--", linewidth=0.9, alpha=0.5, label="+/- 15% Band")
    ax.plot(line_x, 0.85 * line_x, "k--", linewidth=0.9, alpha=0.5)

    ax.set_xlabel("Correlation Predicted Nusselt Number, Nu_pred (-)", fontsize=11)
    ax.set_ylabel("OpenFOAM 14 CFD Nusselt Number, Nu_CFD (-)", fontsize=11)
    ax.set_title("CFD Validation Parity: Predicted vs. Simulated Nusselt Number", fontsize=12, fontweight="bold", pad=10)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 100)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2, frameon=True, fontsize=8.5)
    fig.tight_layout()
    out_path = REPORT_DIR / "fig_correlation_parity.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {out_path}")


def plot_correlation_parity_all(grouped: dict[str, list[dict]]) -> None:
    """Predicted (smooth-tube Hausen/Gnielinski) vs. CFD Nu for ALL tubes (smooth + enhanced)."""
    fig, ax = plt.subplots(figsize=(7.6, 5.8))
    pr = 9.058
    l_over_dh = 20.0

    def _pred_nu(p: dict) -> float | None:
        re = p["Re"]
        if re <= 2000:
            gz = re * pr / l_over_dh
            return 3.66 + (0.0668 * gz) / (1.0 + 0.04 * (gz ** (2.0 / 3.0)))
        return p.get("Nu_Gnielinski_FD")

    groups = [
        ("Smooth Tubes (Shapes & AR 1-20)", "#1f77b4", "o", [
            "mdoe_shape_circle_10mm_smooth", "mdoe_shape_oval_20x6_smooth",
            "mdoe_shape_rect_20x6_smooth", "mdoe_shape_flat_oval_20x6_smooth",
            "ar_04_flat_oval_dh10_smooth", "ar_12_flat_oval_dh10_smooth", "ar_20_flat_oval_dh10_smooth",
        ]),
        ("20x6 Nodules (45 deg)", "#17becf", "P", ["mdoe_flat_oval_20x6_nodules_45deg"]),
        ("20x6 Ribs (45 deg)", "#bcbd22", "X", ["mdoe_flat_oval_20x6_ribs_45deg"]),
        ("Auto 20x1 Smooth", "#000000", "*", ["mdoe_auto_20x1_smooth"]),
        ("Auto 20x1 Nodules (45 deg)", "#006400", "^", ["mdoe_auto_20x1_nodules_45deg"]),
        ("Auto 20x1 Ribs (45 deg)", "#8b0000", "s", ["mdoe_auto_20x1_ribs_45deg"]),
    ]

    for label, color, marker, prefixes in groups:
        xs, ys = [], []
        for pref in prefixes:
            for p in grouped.get(pref, []):
                pred = _pred_nu(p)
                if pred and pred > 0:
                    xs.append(pred)
                    ys.append(p["Nu"])
        if xs:
            ax.scatter(xs, ys, color=color, marker=marker, s=65, alpha=0.9, label=label)

    line_x = np.linspace(0, 125, 100)
    ax.plot(line_x, line_x, "k-", linewidth=1.3, label="1:1 Smooth Baseline")
    ax.plot(line_x, 1.5 * line_x, "k--", linewidth=0.9, alpha=0.5, label="+50% Enhancement Line")

    ax.set_xlabel("Smooth-Tube Correlation Predicted Nu (Hausen / Gnielinski FD)", fontsize=10.5)
    ax.set_ylabel("OpenFOAM 14 CFD Nusselt Number, Nu_CFD (-)", fontsize=10.5)
    ax.set_title("Predicted (Smooth) vs. Simulated Nu: All Tubes (Smooth & Enhanced)", fontsize=11.5, fontweight="bold", pad=10)
    ax.set_xlim(0, 100)
    ax.set_ylim(0, 125)
    ax.grid(True, linestyle=":", alpha=0.5)
    ax.legend(loc="upper center", bbox_to_anchor=(0.5, -0.15), ncol=2, frameon=True, fontsize=8.5)
    fig.tight_layout()
    out_path = REPORT_DIR / "fig_correlation_parity_all.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {out_path}")


def plot_auto_comparison(grouped: dict[str, list[dict]]) -> None:
    """Dedicated 2-panel comparison for production 20x1 mm automotive tubes: Nu and PEC."""
    smooth = {p["Re"]: p for p in grouped.get("mdoe_auto_20x1_smooth", [])}
    nod = {p["Re"]: p for p in grouped.get("mdoe_auto_20x1_nodules_45deg", [])}
    ribs = {p["Re"]: p for p in grouped.get("mdoe_auto_20x1_ribs_45deg", [])}
    res = sorted(set(smooth) & set(nod) & set(ribs))
    if not res:
        return

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(10.5, 4.6))
    ax1.plot(res, [smooth[r]["Nu"] for r in res], "k-o", linewidth=1.8, label="20x1 Smooth Baseline")
    ax1.plot(res, [nod[r]["Nu"] for r in res], color="#006400", marker="P", linestyle="--", linewidth=1.8, label="20x1 Nodules 45 deg (e=0.25 mm)")
    ax1.plot(res, [ribs[r]["Nu"] for r in res], color="#8b0000", marker="X", linestyle="-.", linewidth=1.8, label="20x1 Ribs 45 deg (e=0.25 mm)")
    ax1.set_xscale("log")
    ax1.set_xlabel("Reynolds Number, Re (-)", fontsize=10.5)
    ax1.set_ylabel("Nusselt Number, Nu (-)", fontsize=10.5)
    ax1.set_title("Heat Transfer (Nu) vs. Re", fontsize=11, fontweight="bold")
    ax1.grid(True, which="both", linestyle=":", alpha=0.5)

    pec_nod = [(nod[r]["Nu"] / smooth[r]["Nu"]) / ((nod[r]["f_darcy"] / smooth[r]["f_darcy"]) ** (1.0 / 3.0)) for r in res]
    pec_rib = [(ribs[r]["Nu"] / smooth[r]["Nu"]) / ((ribs[r]["f_darcy"] / smooth[r]["f_darcy"]) ** (1.0 / 3.0)) for r in res]
    ax2.axhline(1.0, color="k", linestyle=":", linewidth=1.2, label="Smooth Baseline (PEC = 1.0)")
    ax2.plot(res, pec_nod, color="#006400", marker="P", linestyle="--", linewidth=1.8, label="Nodules 45 deg PEC")
    ax2.plot(res, pec_rib, color="#8b0000", marker="X", linestyle="-.", linewidth=1.8, label="Ribs 45 deg PEC")
    ax2.set_xscale("log")
    ax2.set_xlabel("Reynolds Number, Re (-)", fontsize=10.5)
    ax2.set_ylabel("Thermal Performance Factor, PEC (-)", fontsize=10.5)
    ax2.set_title("PEC = (Nu/Nu0) / (f/f0)^(1/3)", fontsize=11, fontweight="bold")
    ax2.grid(True, which="both", linestyle=":", alpha=0.5)

    handles, labels = ax1.get_legend_handles_labels()
    fig.legend(handles, labels, loc="lower center", bbox_to_anchor=(0.5, -0.06), ncol=3, frameon=True, fontsize=9)
    fig.suptitle("Production Automotive 20x1 mm Flat-Oval Tube: Smooth vs. Nodules vs. Ribs", fontsize=12, fontweight="bold", y=1.02)
    fig.tight_layout()
    out_path = REPORT_DIR / "fig_auto_20x1_comparison.png"
    fig.savefig(out_path, dpi=220, bbox_inches="tight")
    plt.close(fig)
    print(f"Wrote {out_path}")


def main() -> None:
    grouped = load_master_series()
    plot_metric_vs_re(grouped, "h_W_m2K", "Heat Transfer Coefficient, h (W/m^2-K)", "Convective Heat Transfer Coefficient vs. Reynolds Number", "fig_h_vs_re.png", log_y=True)
    plot_metric_vs_re(grouped, "f_darcy", "Darcy Friction Factor, f (-)", "Darcy Friction Factor vs. Reynolds Number", "fig_f_vs_re.png", log_y=True)
    plot_metric_vs_re(grouped, "Nu", "Nusselt Number, Nu (-)", "Nusselt Number vs. Reynolds Number (Master DOE)", "fig_nu_vs_re.png", log_y=True, add_correlations=True)
    plot_metric_vs_re(grouped, "dP_Pa", "Pressure Drop, dP (Pa)", "Pressure Drop vs. Reynolds Number (L/Dh = 20)", "fig_dp_vs_re.png", log_y=True)
    plot_correlation_parity(grouped)
    plot_correlation_parity_all(grouped)
    plot_auto_comparison(grouped)


if __name__ == "__main__":
    main()
