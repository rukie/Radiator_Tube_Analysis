"""
Parse OpenFOAM 14 ``log.foamRun`` and plot initial residual convergence.

Generates ``<case_dir>/residuals.png`` and prints final initial residuals
so individual runs can be checked for convergence before correlation plots.

Usage (inside WSL Ubuntu):
    python3 run/plot_residuals.py run/cases/doe_20x6_smooth_re10k
    python3 run/plot_residuals.py --all
"""

from __future__ import annotations

import argparse
import re
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt


RESIDUAL_RE = re.compile(
    r"Solving for (\w+),\s*Initial residual = ([0-9.eE+-]+)"
)
TIME_RE = re.compile(r"^Time = ([0-9.eE+-]+)s?\s*$")


def parse_residuals(log_path: Path) -> dict[str, list[tuple[float, float]]]:
    data: dict[str, list[tuple[float, float]]] = {}
    current_time: float | None = None
    seen_p_this_iter = False

    for line in log_path.read_text(encoding="utf-8", errors="ignore").splitlines():
        m_time = TIME_RE.match(line)
        if m_time:
            current_time = float(m_time.group(1))
            seen_p_this_iter = False
            continue
        if current_time is None:
            continue
        m_res = RESIDUAL_RE.search(line)
        if m_res:
            field, val_str = m_res.group(1), m_res.group(2)
            # Only record the first (outer) pressure residual per SIMPLE iteration
            if field == "p":
                if seen_p_this_iter:
                    continue
                seen_p_this_iter = True
            data.setdefault(field, []).append((current_time, float(val_str)))
    return data


def plot_case_residuals(case_dir: Path) -> dict[str, float]:
    log_path = case_dir / "log.foamRun"
    if not log_path.exists():
        raise FileNotFoundError(f"Missing {log_path}")

    data = parse_residuals(log_path)
    final_residuals: dict[str, float] = {}

    fig, ax = plt.subplots(figsize=(8, 4.8))
    for field in ("Ux", "Uy", "Uz", "p", "k", "omega", "T"):
        if field not in data:
            continue
        pts = data[field]
        xs = [p[0] for p in pts]
        ys = [max(p[1], 1e-12) for p in pts]
        final_residuals[field] = ys[-1]
        ax.semilogy(xs, ys, label=f"{field} ({ys[-1]:.2e})", linewidth=1.3)

    ax.axhline(1e-4, color="gray", linestyle="--", linewidth=0.9, label="1e-4 target")
    ax.axhline(1e-5, color="black", linestyle=":", linewidth=0.9, label="1e-5 tight")
    ax.set_xlabel("Iteration")
    ax.set_ylabel("Initial Residual")
    ax.set_title(f"Residual Convergence: {case_dir.name}")
    ax.grid(True, which="both", alpha=0.3)
    ax.legend(fontsize=8, ncol=2)
    fig.tight_layout()

    out_png = case_dir / "residuals.png"
    fig.savefig(out_png, dpi=150)
    plt.close(fig)
    return final_residuals


def main() -> None:
    parser = argparse.ArgumentParser(description="Plot OpenFOAM residual convergence.")
    parser.add_argument("case_dir", nargs="?", type=Path, help="Case directory")
    parser.add_argument("--all", action="store_true", help="Plot all cases in run/cases/")
    args = parser.parse_args()

    if args.all:
        cases_root = Path(__file__).resolve().parent / "cases"
        targets = sorted(p for p in cases_root.iterdir() if p.is_dir() and (p / "log.foamRun").exists())
    elif args.case_dir is not None:
        targets = [args.case_dir]
    else:
        parser.error("Provide a case_dir or --all")

    for c in targets:
        res = plot_case_residuals(c)
        worst = max(res.values()) if res else float("nan")
        status = "CONVERGED (<1e-4)" if worst < 1e-4 else "NOT CONVERGED (>=1e-4)"
        print(f"{c.name}: worst={worst:.2e}  [{status}]  -> {c / 'residuals.png'}")


if __name__ == "__main__":
    main()
