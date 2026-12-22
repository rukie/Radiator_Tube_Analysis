"""
Compare laminar aspect-ratio CFD results against classical heat transfer theory:
  1. Shah & London (1978) fully developed laminar bounds (rectangle & ellipse)
     for uniform wall temperature (Nu_T) and friction factor (f * Re).
  2. Hausen (1943) thermally developing circular-tube correlation vs. Graetz
     number Gz = Re * Pr * Dh / L (for the existing L/Dh = 20, Pr = 9.058 runs).

Usage:
    python3 run/validate_laminar_ar.py
"""

from __future__ import annotations

import math

# Classical Shah & London (1978) / Incropera & DeWitt Table 8.1
# Fully developed laminar flow, uniform wall temperature (Nu_T) and Poiseuille (f_D * Re)
SHAH_LONDON_RECT = {
    1: (2.98, 56.92),
    2: (3.39, 62.19),
    4: (4.44, 72.93),
    8: (5.60, 82.34),
    16: (6.49, 89.68),  # approx interpolated toward parallel plates
}

SHAH_LONDON_ELLIPSE = {
    1: (3.66, 64.00),
    2: (3.74, 67.28),
    4: (3.79, 72.96),
    8: (3.72, 76.60),
    16: (3.65, 78.16),
}

PARALLEL_PLATES = (7.54, 96.00)

# Completed L/Dh = 20, Pr = 9.058 laminar CFD results from run/cases/ar_*
CFD_DEVELOPING = {
    (1, 500): (9.54, 0.1841),
    (1, 1000): (12.44, 0.1197),
    (1, 2000): (16.43, 0.0760),
    (2, 500): (9.74, 0.1841),
    (2, 1000): (12.32, 0.1105),
    (2, 2000): (15.59, 0.0714),
    (4, 500): (10.23, 0.1841),
    (4, 1000): (12.79, 0.1105),
    (4, 2000): (16.28, 0.0691),
    (8, 500): (10.88, 0.1841),
    (8, 1000): (13.56, 0.1197),
    (8, 2000): (17.37, 0.0714),
    (12, 500): (11.11, 0.2210),
    (12, 1000): (13.80, 0.1197),
    (12, 2000): (17.67, 0.0714),
    (16, 500): (11.26, 0.2210),
    (16, 1000): (13.95, 0.1197),
    (16, 2000): (17.86, 0.0714),
}


def hausen_developing_circle(re: float, pr: float, l_over_dh: float) -> float:
    """
    Hausen (1943) correlation for thermally developing laminar flow in a
    circular tube with uniform wall temperature (constant properties):
        Nu = 3.66 + (0.0668 * Gz) / (1 + 0.04 * Gz^(2/3))
    where Gz = Re * Pr * (Dh / L).
    """
    gz = re * pr / l_over_dh
    return 3.66 + (0.0668 * gz) / (1.0 + 0.04 * (gz ** (2.0 / 3.0)))


def main() -> None:
    pr = 9.058
    l_over_dh = 20.0

    print("=== Option 3: Developing Laminar Circle (AR=1, L/Dh=20, Pr=9.058) vs. Hausen ===")
    print(f"{'Re':>6} {'Gz':>8} {'CFD Nu':>8} {'Hausen':>8} {'Ratio':>8}")
    for re in (500, 1000, 2000):
        gz = re * pr / l_over_dh
        nu_cfd, _ = CFD_DEVELOPING[(1, re)]
        nu_h = hausen_developing_circle(re, pr, l_over_dh)
        print(f"{re:6d} {gz:8.1f} {nu_cfd:8.2f} {nu_h:8.2f} {nu_cfd / nu_h:8.3f}")

    print("\n=== Option 1/2 Reference: Shah & London (1978) Fully Developed Laminar Bounds ===")
    print(f"{'AR':>6} {'Rect Nu_T':>10} {'Rect f*Re':>10} {'Ellip Nu_T':>11} {'Ellip f*Re':>11}")
    for ar in (1, 2, 4, 8, 16):
        rn, rf = SHAH_LONDON_RECT[ar]
        en, ef = SHAH_LONDON_ELLIPSE[ar]
        print(f"{ar:6d} {rn:10.2f} {rf:10.2f} {en:11.2f} {ef:11.2f}")
    print(f"{'inf':>6} {PARALLEL_PLATES[0]:10.2f} {PARALLEL_PLATES[1]:10.2f} {'--':>11} {'--':>11}")


if __name__ == "__main__":
    main()
