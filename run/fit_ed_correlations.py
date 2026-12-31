"""
Fit anchored e/Dh & p/e enhancement correlations for 45-deg square nodules
and 45-deg ribs on the 20x1 mm automotive flat-oval tube (110-case DOE),
compare against Ravigururajan & Bergles (1996), and generate publication plots.
"""

from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from scipy.optimize import curve_fit


GEOM_META = [
    ("mdoe_auto_20x1_smooth", "smooth", 0.0, 0.0),
    ("ed_auto_20x1_nodules_45deg_ed06_pe16", "nodules", 0.115 / 1.923639, 16.0),
    ("ed_auto_20x1_nodules_45deg_ed13_pe16", "nodules", 0.250 / 1.923639, 16.0),
    ("ed_auto_20x1_nodules_45deg_ed18_pe16", "nodules", 0.350 / 1.923639, 16.0),
    ("ed_auto_20x1_nodules_45deg_ed13_pe10", "nodules", 0.250 / 1.923639, 10.0),
    ("ed_auto_20x1_nodules_45deg_ed13_pe24", "nodules", 0.250 / 1.923639, 24.0),
    ("ed_auto_20x1_ribs_45deg_ed06_pe16", "ribs", 0.115 / 1.923639, 16.0),
    ("ed_auto_20x1_ribs_45deg_ed13_pe16", "ribs", 0.250 / 1.923639, 16.0),
    ("ed_auto_20x1_ribs_45deg_ed18_pe16", "ribs", 0.350 / 1.923639, 16.0),
    ("ed_auto_20x1_ribs_45deg_ed13_pe10", "ribs", 0.250 / 1.923639, 10.0),
    ("ed_auto_20x1_ribs_45deg_ed13_pe24", "ribs", 0.250 / 1.923639, 24.0),
]


def anchored_model(X: tuple[np.ndarray, np.ndarray, np.ndarray], C: float, a: float, b: float, d: float) -> np.ndarray:
    ed, pe, re = X
    return 1.0 + C * (ed ** a) * (pe ** b) * (re ** d)


def ravigururajan_bergles_1996(ed: np.ndarray, pe: np.ndarray, re: np.ndarray, pr: float = 9.058, alpha_deg: float = 45.0):
    """Ravigururajan & Bergles (1996) general enhanced-tube correlation (turbulent)."""
    p_over_d = pe * ed
    alpha_ratio = alpha_deg / 90.0
    # Nu / Nu0
    nu_ratio = (
        1.0
        + (
            2.64
            * (re ** 0.036)
            * (ed ** 0.212)
            * (p_over_d ** -0.21)
            * (alpha_ratio ** 0.29)
            * (pr ** -0.024)
        )
        ** 7
    ) ** (1.0 / 7.0)
    # f / f0
    f_ratio = (
        1.0
        + (
            29.1
            * (re ** (0.67 - 0.06 * p_over_d - 0.49 * alpha_ratio))
            * (ed ** (1.37 - 0.157 * p_over_d))
            * (p_over_d ** (-1.66e-6 * re - 0.33 * alpha_ratio))
            * (alpha_ratio ** (4.59 + 4.11e-6 * re - 0.15 * p_over_d))
        )
        ** (15.0 / 16.0)
    ) ** (16.0 / 15.0)
    return nu_ratio, f_ratio


def fit_subset(rows: list[dict], target_key: str) -> dict:
    ed = np.array([r["ed"] for r in rows], dtype=float)
    pe = np.array([r["pe"] for r in rows], dtype=float)
    re = np.array([r["Re"] for r in rows], dtype=float)
    y = np.array([r[target_key] for r in rows], dtype=float)

    p0 = [5.0, 0.5, -0.5, -0.1] if target_key == "nu_ratio" else [5.0, 0.8, -0.5, 0.1]
    bounds = ([1e-4, 0.0, -3.0, -1.5], [1e4, 3.0, 1.0, 1.5])
    popt, _ = curve_fit(anchored_model, (ed, pe, re), y, p0=p0, bounds=bounds, maxfev=50000)
    y_pred = anchored_model((ed, pe, re), *popt)

    rel_err = np.abs(y_pred - y) / y * 100.0
    ss_res = float(np.sum((y - y_pred) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r2 = 1.0 - ss_res / ss_tot if ss_tot > 0 else 1.0

    return {
        "C": float(popt[0]),
        "a": float(popt[1]),
        "b": float(popt[2]),
        "d": float(popt[3]),
        "R2": r2,
        "MAPE_pct": float(np.mean(rel_err)),
        "MaxErr_pct": float(np.max(rel_err)),
        "n_points": len(rows),
    }


def main() -> None:
    root = Path(__file__).resolve().parent.parent
    cases_root = root / "run" / "cases"
    report_dir = root / "report"

    # Load all 110 cases
    smooth: dict[float, dict] = {}
    for p in sorted(cases_root.glob("mdoe_auto_20x1_smooth_*/postprocess_summary.json")):
        d = json.loads(p.read_text(encoding="utf-8"))
        smooth[float(d["Re"])] = d

    rows: list[dict] = []
    for g, kind, ed, pe in GEOM_META:
        if kind == "smooth":
            continue
        for p in sorted(cases_root.glob(f"{g}_*/postprocess_summary.json")):
            d = json.loads(p.read_text(encoding="utf-8"))
            re = float(d["Re"])
            s = smooth[re]
            nu_rat = d["Nu"] / s["Nu"]
            f_rat = d["f_darcy"] / s["f_darcy"]
            pec = nu_rat / (f_rat ** (1.0 / 3.0))
            rows.append({
                "geom": g,
                "kind": kind,
                "ed": ed,
                "pe": pe,
                "Re": re,
                "regime": "laminar" if re <= 2000.0 else "turbulent",
                "Nu": d["Nu"],
                "Nu0": s["Nu"],
                "f": d["f_darcy"],
                "f0": s["f_darcy"],
                "nu_ratio": nu_rat,
                "f_ratio": f_rat,
                "PEC": pec,
                "mass_err_pct": d.get("mass_balance_err_pct", 0.0),
            })

    print(f"Loaded {len(smooth)} smooth + {len(rows)} enhanced = {len(smooth) + len(rows)} total cases.")

    # Fit correlations
    fits: dict[str, dict] = {}
    for kind in ("nodules", "ribs"):
        sub_all = [r for r in rows if r["kind"] == kind]
        sub_lam = [r for r in sub_all if r["regime"] == "laminar"]
        sub_turb = [r for r in sub_all if r["regime"] == "turbulent"]
        fits[kind] = {
            "all_Nu": fit_subset(sub_all, "nu_ratio"),
            "all_f": fit_subset(sub_all, "f_ratio"),
            "lam_Nu": fit_subset(sub_lam, "nu_ratio"),
            "lam_f": fit_subset(sub_lam, "f_ratio"),
            "turb_Nu": fit_subset(sub_turb, "nu_ratio"),
            "turb_f": fit_subset(sub_turb, "f_ratio"),
        }

    # Ravigururajan & Bergles (1996) comparison on turbulent ribs
    turb_ribs = [r for r in rows if r["kind"] == "ribs" and r["regime"] == "turbulent"]
    rb_nu, rb_f = ravigururajan_bergles_1996(
        np.array([r["ed"] for r in turb_ribs]),
        np.array([r["pe"] for r in turb_ribs]),
        np.array([r["Re"] for r in turb_ribs]),
    )
    rb_nu_mape = float(np.mean(np.abs(rb_nu - np.array([r["nu_ratio"] for r in turb_ribs])) / np.array([r["nu_ratio"] for r in turb_ribs]) * 100.0))
    rb_f_mape = float(np.mean(np.abs(rb_f - np.array([r["f_ratio"] for r in turb_ribs])) / np.array([r["f_ratio"] for r in turb_ribs]) * 100.0))

    summary = {
        "total_cases": len(smooth) + len(rows),
        "max_mass_balance_err_pct": max(r["mass_err_pct"] for r in rows),
        "fits": fits,
        "ravigururajan_bergles_1996_vs_turb_ribs": {
            "Nu_ratio_MAPE_pct": rb_nu_mape,
            "f_ratio_MAPE_pct": rb_f_mape,
        },
    }
    out_json = report_dir / "ed_correlations_summary.json"
    out_json.write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(summary, indent=2))

    # --- Plot 1: Parity plots (2x2: Nodules Nu/Nu0, Nodules f/f0, Ribs Nu/Nu0, Ribs f/f0) ---
    fig, axes = plt.subplots(2, 2, figsize=(12, 10), dpi=160)
    configs = [
        (axes[0, 0], "nodules", "nu_ratio", "Nodules: Nu / Nu₀ Parity"),
        (axes[0, 1], "nodules", "f_ratio", "Nodules: f / f₀ Parity"),
        (axes[1, 0], "ribs", "nu_ratio", "Ribs: Nu / Nu₀ Parity"),
        (axes[1, 1], "ribs", "f_ratio", "Ribs: f / f₀ Parity"),
    ]
    for ax, kind, key, title in configs:
        sub_lam = [r for r in rows if r["kind"] == kind and r["regime"] == "laminar"]
        sub_turb = [r for r in rows if r["kind"] == kind and r["regime"] == "turbulent"]
        fit_key = "Nu" if key == "nu_ratio" else "f"
        f_lam = fits[kind][f"lam_{fit_key}"]
        f_turb = fits[kind][f"turb_{fit_key}"]

        for sub, fdict, color, marker, lbl in (
            (sub_lam, f_lam, "#1f77b4", "o", f"Laminar fit (MAPE {f_lam['MAPE_pct']:.1f}%)"),
            (sub_turb, f_turb, "#d62728", "s", f"Turbulent fit (MAPE {f_turb['MAPE_pct']:.1f}%)"),
        ):
            y_cfd = np.array([r[key] for r in sub])
            y_pred = anchored_model(
                (np.array([r["ed"] for r in sub]), np.array([r["pe"] for r in sub]), np.array([r["Re"] for r in sub])),
                fdict["C"], fdict["a"], fdict["b"], fdict["d"],
            )
            ax.scatter(y_cfd, y_pred, color=color, marker=marker, s=36, alpha=0.85, label=lbl, zorder=3)

        if kind == "ribs":
            y_cfd_t = np.array([r[key] for r in turb_ribs])
            y_rb = rb_nu if key == "nu_ratio" else rb_f
            rb_m = rb_nu_mape if key == "nu_ratio" else rb_f_mape
            ax.scatter(y_cfd_t, y_rb, color="#2ca02c", marker="x", s=34, alpha=0.75, label=f"Ravigururajan–Bergles 1996 (MAPE {rb_m:.1f}%)", zorder=2)

        lo = 0.9
        hi = max(ax.get_xlim()[1], ax.get_ylim()[1])
        xs = np.linspace(lo, hi, 50)
        ax.plot(xs, xs, "k-", lw=1.2, label="1:1 Parity")
        ax.plot(xs, 1.10 * xs, "k--", lw=0.9, alpha=0.6, label="±10%")
        ax.plot(xs, 0.90 * xs, "k--", lw=0.9, alpha=0.6)
        ax.set_xlim(lo, hi)
        ax.set_ylim(lo, hi)
        ax.set_xlabel("CFD Simulated")
        ax.set_ylabel("Correlation Predicted")
        ax.set_title(title)
        ax.grid(True, ls=":", alpha=0.45)
        ax.legend(fontsize=8, loc="upper left")

    fig.suptitle("Anchored e/Dh & p/e Correlation Parity vs. OpenFOAM 14 CFD (110-Case DOE)", fontsize=13, fontweight="bold")
    fig.tight_layout(rect=(0.0, 0.0, 1.0, 0.96))
    fig.savefig(report_dir / "fig_ed_correlation_parity.png")
    plt.close(fig)

    # --- Plot 2: Kays & London Colburn j-factor and Fanning f_F vs Re ---
    fig, (ax_j, ax_ff) = plt.subplots(1, 2, figsize=(13, 5.5), dpi=160)
    pr = 9.058
    styles = [
        ("mdoe_auto_20x1_smooth", "Smooth baseline", "k", "-", "o"),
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
    for g, lbl, col, ls, mk in styles:
        if g == "mdoe_auto_20x1_smooth":
            res = sorted(smooth.keys())
            js = [smooth[r]["Nu"] / (r * (pr ** (1.0 / 3.0))) for r in res]
            ffs = [smooth[r]["f_darcy"] / 4.0 for r in res]
            lw = 2.4
        else:
            sub = sorted([r for r in rows if r["geom"] == g], key=lambda x: x["Re"])
            res = [r["Re"] for r in sub]
            js = [r["Nu"] / (r["Re"] * (pr ** (1.0 / 3.0))) for r in sub]
            ffs = [r["f"] / 4.0 for r in sub]
            lw = 1.6
        ax_j.plot(res, js, color=col, ls=ls, marker=mk, ms=4.2, lw=lw, label=lbl)
        ax_ff.plot(res, ffs, color=col, ls=ls, marker=mk, ms=4.2, lw=lw)

    for ax in (ax_j, ax_ff):
        ax.set_xscale("log")
        ax.set_yscale("log")
        ax.grid(True, which="both", ls=":", alpha=0.45)
        ax.axvspan(2000, 3500, color="#f0f0f0", alpha=0.6, zorder=0)
        ax.set_xlabel("Reynolds Number, Re")
    ax_j.set_ylabel("Colburn Factor, j = Nu / (Re · Pr^(1/3))")
    ax_j.set_title("Colburn j-Factor vs. Re")
    ax_ff.set_ylabel("Fanning Friction Factor, f_F = f_D / 4")
    ax_ff.set_title("Fanning Friction Factor vs. Re")

    handles, labels = ax_j.get_legend_handles_labels()
    fig.suptitle("Kays & London Surface Performance Format (20×1 mm Flat-Oval Tubes, 110 Cases)", fontsize=12.5, fontweight="bold", y=0.98)
    fig.legend(handles, labels, loc="lower center", ncol=3, fontsize=8, frameon=True, bbox_to_anchor=(0.5, 0.01))
    fig.tight_layout(rect=(0.0, 0.17, 1.0, 0.94))
    fig.savefig(report_dir / "fig_kays_london_jf.png")
    plt.close(fig)
    print("Saved parity and Kays-London j/f plots.")


if __name__ == "__main__":
    main()
