# AI Development Notes & Conventions

This file documents how AI assistants and human contributors collaborate on **Radiator Tube Analysis**.

## Git & Branching Policy

- **Branch for all AI code development:** Create a dedicated feature branch (e.g., `ai/<short-topic>`) before making code changes. Never develop directly on `main`/`master`.
- **Push only at working steps:** Only push to GitHub once a change is tested and in a working state (geometry builds cleanly, mesh checks pass, scripts run without syntax/runtime errors).
- **Keep generated binaries out of Git:** Do not commit `*.stl`, `geometry/generated/`, `run/cases/` (OpenFOAM `polyMesh` and time-step folders), or `__pycache__/`.
- **Single project directory:** Store all generated geometries (`geometry/generated/`) and OpenFOAM CFD cases (`run/cases/`) inside the repository root so Windows ParaView can open `case.foam` directly without separate WSL directories.
- **No secrets or credentials:** Never store tokens, passwords, SSH keys, or personal paths in scripts, configs, or documentation.

## Code & Portability Guidelines

- Keep scripts **generic** so any user can run them after following [MACHINE_SETUP.md](MACHINE_SETUP.md).
- Avoid hard-coded absolute paths (e.g., `C:\Users\...`). Use `pathlib.Path` relative to the repository root or a single user-overridable config file.
- Parameterize dimensions explicitly (units clearly documented — CadQuery defaults to **mm**, OpenFOAM expects **meters**; scale explicitly during export or via `surfaceTransformPoints` / `snappyHexMesh`).
- Separate geometry generation (`geometry/`), meshing (`mesh/`), and CFD execution/post-processing (`run/`) cleanly.

## Technical Notes

- **CAD:** All tube and turbulator geometry should be generated with **CadQuery**.
- **Fluid domain:** CFD requires the negative (internal) fluid volume, not the solid tube wall. Ensure exported STLs are watertight with clean patch separation (`inlet`, `outlet`, `wall`).
- **WSL bridging:** Windows Python scripts calling OpenFOAM inside WSL should invoke `wsl -e bash -lc "..."` cleanly and handle path conversion between Windows and `/mnt/...`.
- **MPI core sizing (physical vs. logical cores):** When sizing `--n-procs` and parallel CFD workers, always size against **physical CPU cores** (not logical/SMT/hyper-threaded cores reported by `nproc`). OpenFOAM solvers (`GAMG`/`smoothSolver`) are memory-bandwidth-bound, so exceeding physical cores causes SMT contention with little or no speedup. Leave ~15–25% of physical cores free if the machine is used interactively.
- **Python version note:** As of initial inspection on this machine, `python.exe` points to Python 3.14; CadQuery typically needs a dedicated Python 3.11/3.12 environment (`conda` or `venv`).
- **Git CLI note:** `git` was not on the default Windows `PATH` in the initial shell check — verify whether Git is installed inside WSL or needs to be added to Windows `PATH`.

## Open Questions & Decision Log

Track key engineering decisions here so the project stays consistent:

| Topic | Question | Status / Decision |
| --- | --- | --- |
| Working Fluid | 50/50 water-glycol mix (typical automotive coolant) — configurable in case templates | Decided |
| Flow Regime / $Re$ | What Reynolds number range do we want to sweep (laminar, transitional, turbulent)? | Open |
| Tube Length ($L$) | Configurable $L/D_h$ ratio (entry length + test section) | Decided |
| Thermal BC | Constant wall temperature ($T_w$) | Decided |
| OpenFOAM Version | OpenFOAM Foundation **14** (`openfoam14`) | Decided |
| Turbulence Model | `kOmegaSST` (implemented in `run/run_cfd.py` with `incompressibleFluid` + `scalarTransport`) | Decided |
| Surface Roughness | Model via wall functions ($k_s$) first, resolved geometry, or both? | Open |
| Correlation Set | Gnielinski (FD & entrance-corrected, Petukhov $f$) and Dittus–Boelter implemented; planned additions: Sieder–Tate, Colburn $j$-factor, Hausen/developing, Shah–London (laminar non-circular), Colebrook–White/Haaland/Blasius ($f$), and Webb/Gee–Webb (ribbed/enhanced tubes) | Decided |
| Reporting | Reproducible LaTeX engineering white paper (`report/report.tex` → `report.pdf`, thesis-inspired style) with auto-generated `report/results_table.tex`, History of Correlations & Research Gap, CFD Risks & Lessons Learned, and a growing `\appendix` for per-case data tables, residual plots, and ParaView flow slices | Decided |
| Long-Term Scope | Coolant-side correlations for automotive radiator sizing; air-side correlations will be a separate project later | Decided |
| Bulk Temperature | Use `phi`-weighted (`weightedAverage`) cup-mixing bulk temperature at `inlet`/`outlet` instead of `areaAverage` | Decided |
| Entrance Length | Keep nominal smooth $D_h$ for apples-to-apples $Nu/Nu_0$; compare against both fully developed Gnielinski and entrance-corrected Gnielinski $(1 + (D_h/L)^{2/3})$ (optionally add an adiabatic entry section later) | Decided |
| Convergence Target | Initial residuals $< 10^{-4}$ (target $< 10^{-5}$) across `U`, `p`, `k`, `omega`, `T`; verify via `run/plot_residuals.py` before comparing correlations | Decided |

## Session Log

- **2026-12-20:** Initialized `PROJECT.md`, `MACHINE_SETUP.md`, and `AI_NOTES.md` to establish project scope, generic environment setup, and AI collaboration conventions.
- **2026-12-20:** Built parametric CadQuery tube/fluid-domain/DOE scripts (`geometry/`), OpenFOAM 14 `snappyHexMesh` meshing (`mesh/generate_mesh.py`), `foamRun` CFD runner (`run/run_cfd.py`), post-processing (`run/postprocess.py`), and Gnielinski comparison plot (`run/plot_correlations.py`). Generated 12 geometries in `geometry/generated/` and completed 5 cases in `run/cases/` (`verify_01_flat_oval_smooth`, `verify_02_flat_oval_nodules_35deg`, `doe_20x6_smooth_re10k`, `doe_24x8_smooth_re5k`, `doe_24x8_smooth_re20k`). Added untracked LaTeX report scaffolding in `report/`.
- **2026-12-20:** Diagnosed why `Nu` looked off in `run/postprocess.py` and `run/run_cfd.py`:
  1. `areaAverage` on `T_out` artificially tripled apparent $Nu$ vs. true `phi`-weighted cup-mixing bulk temperature (on `doe_20x6_smooth_re10k` at 500 iterations: `T_out_areaAvg_K = 358.471 K` vs. `T_out_bulk = 359.470 K`, dropping `Nu` from ~60 to `19.93`).
  2. `f_darcy = 0.0299` already matches smooth-tube Petukhov closely, confirming the momentum solution is in the right ballpark.
  3. `scalarTransport` with `nutkWallFunction` lacks a thermal wall function (`alphatJayatillekeWallFunction`). On a coarse mesh without prism layers at high Prandtl number ($Pr = 9.058$), the first-cell wall heat flux is controlled by molecular diffusivity only, severely underpredicting `Nu` (`19.93` vs. Gnielinski `87.52`). Next major upgrade: switch to a solver with `alphatJayatillekeWallFunction` or refine near-wall layers to $y^+ < 1$.
  4. Bumped default `--end-time` in `run/run_cfd.py` to `500` (with `residualControl 1e-4`).
- **2026-12-20:** Validated near-wall mesh independence and native thermal solver on `doe_20x6_smooth_re10k`:
  - 5-layer mesh (`148k` cells, `scalarTransport`): `Nu = 40.48`, `worst = 9.90e-05`
  - 10-layer $y^+ \approx 1$ mesh (`243k` cells, 9.35 avg layers, `scalarTransport`): `Nu = 40.14`, `worst = 9.76e-05` (proving mesh independence and isolating the gap to `scalarTransport`)
  - Same 10-layer mesh with **OpenFOAM 14 native `fluid` solver** (`run/run_cfd_thermal.py`, `compressible::alphatWallFunction`, `Prt = 0.85`, `postprocess.py --compressible`): **`Nu = 76.03`** (`Nu/DB = 1.077`, `Nu/Gnielinski_FD = 0.869`, `f_darcy = 0.03765`, `worst = 9.62e-05`). This is now the validated baseline setup for the radiator tube DOE.
  - Added **CFD Risks and Lessons Learned** section to `report/report.tex`. Remaining tracked risks: short $L/D_h$ (no adiabatic entry section), nominal vs. actual turbulated wetted area $A_w$, transitional $Re \le 5{,}000$, constant fluid properties vs. temperature-dependent viscosity (Sieder–Tate), and live `y+` logging via `foamRun -postProcess`.
- **2026-12-20:** Updated `geometry/run_doe.py` to default to `--l-over-dh 20.0` (with `--length` override). Archived the earlier 120 mm / coarse / `scalarTransport` runs to `run/cases_archive_v1_120mm/` (preserving history for the report) and started a clean validated $L/D_h = 20$ DOE in `run/cases/` (`20x6` and `24x8` smooth + 45° nodules at $Re = 10\text{k}$).
- **2026-12-20:** Additional generic workflow lessons learned:
  - **Optional MPI parallelism (`--n-procs N`):** Reuse `polyMesh` across Reynolds-number sweeps of the same geometry and use modest subdomain counts (e.g., 4–6 on 15 GiB RAM) to keep runs fast and portable without risking OOM.
  - **Headless Git pushes:** Non-interactive shells cannot answer HTTPS/SSH credential prompts; commit locally in automated steps and run `git push` interactively when credentials are required.
  - **Report readability & vector CAD:** Use `Run #`, `Shape`, and `Turbulator` columns in the main summary table with a `Run # → Case Name` traceability table in the appendix. Use CadQuery SVG exports (`2400×1600`, `showHidden: True`, light `hiddenColor`) converted via `rsvg-convert -f pdf` for sharp, transparent vector views inside LaTeX.
  - **Automated appendix slices:** Generate both top-down (`y = 0`) and 90°-rotated side-elevation (`x = 0`) `|U|`/`T` slices via OpenFOAM `cuttingPlane` (`surfaces` function object) so turbulator height, wakes, and boundary layers are visible without manual GUI exports.
- **2026-12-22:** Completed constant-$D_h$ (`10.0 mm`, `L/D_h = 20`) smooth flat-oval aspect ratio sweep (`AR = 1, 2, 4, 8, 12, 16`) via CadQuery in WSL `~/radiator-venv`, meshed all 6 geometries (`115k–817k` cells, all `Mesh OK`), and ran 18 laminar OpenFOAM cases (`Re = 500, 1000, 2000`, `simulationType laminar` via new `--laminar` flag in `run/run_cfd_thermal.py`).
  - **Key physical insight:** At $Pr = 9.058$, laminar thermal entrance lengths are $L_t/D_h \approx 0.05\,Re\,Pr = 226\text{–}906$, so real automotive radiator tubes ($L/D_h \approx 40\text{–}100$) operate predominantly in the **thermally developing regime**.
  - **Three-track validation process recorded** in `report/chapters/02_correlations.tex`:
    1. Low-$Re$/low-$Pr$ FD check (`run/run_cfd_thermal.py --laminar --re 100 --pr 1.0` on existing `L/D_h = 20` meshes → $L_h/D_h \approx L_t/D_h \approx 5$).
    2. Streamwise periodic (`cyclic`) short slice (`L/D_h = 1–2`) with `meanVelocityForce` for exact FD $f_D Re$ and $Nu_T$.
    3. Developing high-$Pr$ benchmark via `run/validate_laminar_ar.py` (comparing `AR = 1` vs. Hausen and documenting Shah & London 1978 rectangular/elliptic FD bounds).
  - **Industrial context added to `report/report.tex` Ch. 1:** Production automotive radiator tubes are often ~20 mm × 1 mm ($AR \approx 20$, $D_h \approx 1.9\text{ mm}$), reused across 20/40/80 mm core depths, custom lengths, and row counts. With realistic lengths of 400–600 mm, $L/D_h \approx 200\text{–}300$, bridging developing and near-fully-developed flow. End goal is an open, CFD-backed correlation library (smooth, ribbed, noduled) for rapid, scalable core sizing without large proprietary test datasets.
- **2026-12-24:** Completed the production automotive `20×1 mm` turbulated study (`e = 0.25 mm`, $e/H_i = 0.25$, $p/e = 16$), added Webb et al. (1971), Han et al. (1985), and Ligrani et al. (2003) to `report/references.bib`, added `fig_auto_20x1_comparison.png` ($Nu$ & $PEC$ vs. $Re$) and `fig_correlation_parity_all.png` (smooth-tube predicted vs. CFD $Nu$ across all smooth and enhanced tubes), and rebuilt the 72-page `report/report.pdf` (commits `b634f63`, `6533e18`, `5a95568`).
  - **Ribs vs. Nodules thermal & manufacturing trade-off:** In laminar/transitional flow (`Re = 500–5,000`), continuous 45° ribs beat nodules (`2.1×–2.8×` smooth $Nu$ for `+12–19%` $f$). At `Re = 10,000`, discrete 45° square nodules overtake ribs (`Nu = 101.77`, `+76%` over smooth, `+16% f` vs. ribs `+64% Nu`, `+27% f`). Crucially for manufacturing, discrete nodules preserve flat outer tube surface area for brazing external louvered air-side fins on thin (`0.20–0.40 mm`) clad aluminum, whereas continuous stamped ribs leave exterior grooves that reduce fin-braze contact area.
  - **Tracked assumption gaps for future refinement:** Constant fluid properties vs. Sieder–Tate $(\mu_b/\mu_w)^{0.14}$, constant $T_w$ vs. thin-wall aluminum conduction (`0.2–0.4 mm`), `kOmegaSST` transitional behavior (`Re = 2,300–5,000`), and smooth-tube numerical scale invariance (`mdoe_auto_20x1_smooth` vs. `ar_20`).
- **2026-12-25 (In Progress — Handoff to Desktop):** Started a **110-case $e/D_h$ and $p/e$ correlation DOE** (`--mode ed-correlation` in `geometry/run_doe.py`) on the production `20×1 mm` automotive flat-oval tube ($D_h = 1.924\text{ mm}$, $AR = 20$, $L/D_h = 20$) to fit Gnielinski/Webb/Han-style enhancement correlations anchored to smooth-tube theory:
  - **Target correlation form (anchored to smooth $Nu_0, f_0$ so it collapses smoothly as $e/D_h \to 0$):**
    $$\frac{Nu}{Nu_0} = 1 + C\left(\frac{e}{D_h}\right)^a\left(\frac{p}{e}\right)^b Re^d, \qquad \frac{f}{f_0} = 1 + C_f\left(\frac{e}{D_h}\right)^{a_f}\left(\frac{p}{e}\right)^{b_f} Re^{d_f}$$
  - **Geometry matrix (`build_ed_correlation_cases`, 11 tubes):** Smooth baseline (`mdoe_auto_20x1_smooth`) + 5 height/pitch combinations × 2 turbulator types (45° square nodules & 45° ribs):
    - $e/D_h = 0.06$ ($e = 0.115\text{ mm}$, $p/e = 16$, pitch $1.84\text{ mm}$)
    - $e/D_h = 0.13$ ($e = 0.250\text{ mm}$, $p/e = 16$, pitch $4.00\text{ mm}$)
    - $e/D_h = 0.18$ ($e = 0.350\text{ mm}$, $p/e = 16$, pitch $5.60\text{ mm}$)
    - Pitch checks at $e = 0.250\text{ mm}$ ($e/D_h = 0.13$): $p/e = 10$ (pitch $2.50\text{ mm}$) and $p/e = 24$ (pitch $6.00\text{ mm}$)
  - **Expanded `MASTER_FLOW_CONDITIONS` (`run/run_flow_doe.py`, 10 $Re$ points):** Laminar `500, 1000, 1500, 2000` + `kOmegaSST` `3500, 5000, 7500, 10000, 15000, 20000` (`11 × 10 = 110` cases). `ensure_mesh()` now auto-applies `--cell-size-mm 0.25 --n-layers 5` when `inner_height <= 2.0 mm`.
  - **Cleanup:** Removed legacy `geometry/Tube_Square_Turbulators.py` and `run/run_tube_square_turbulators.py`; added isometric tube renders (`report/iso_flat_oval_{smooth,ribs,nodules}.png`).
  - **Status at laptop restart:** All 11 `ed-correlation` STLs built cleanly; CFD completed `mdoe_auto_20x1_smooth` (all 10 $Re$), `ed_auto_20x1_nodules_45deg_ed06_pe16` (all 10 $Re$), and started `ed_auto_20x1_ribs_45deg_ed06_pe16` (`re500_lam`, `re1000_lam`).
  - **Next steps on desktop:**
    1. Pull `main` and regenerate the 11 `ed-correlation` STLs in WSL (since `geometry/generated/` and `run/cases/` are gitignored):
       `~/radiator-venv/bin/python geometry/run_doe.py --mode ed-correlation --l-over-dh 20`
    2. Run the 110-case sweep in WSL (sizing `--n-procs` for desktop cores/RAM):
       `source /opt/openfoam14/etc/bashrc && python3 run/run_flow_doe.py --mode master --n-procs <N> --run`
    3. Post-process results, fit and validate the anchored $e/D_h$ & $p/e$ correlations for $Nu/Nu_0$ and $f/f_0$ (nodules vs. ribs, compared against Webb/Han/Ligrani), add parity plots, and rebuild `report/report.pdf`.
- **2026-12-30 (Completed Clean 110-Case DOE & Correlation Fit):**
  - **Pipeline Audit Fixes:** Independent CFD/geometry audit caught and fixed 4 critical issues: (1) inverted `y_center` sign in `geometry/tube_geometry.py` (which had held protrusion constant at `embed = 0.10 mm` regardless of `pad_height`), (2) angled rib end-clipping near `inlet`/`outlet`, (3) `topoSetDict` `eps = 1e-5` in `mesh/generate_mesh.py`, and (4) TVD-bounded 2nd-order enthalpy (`bounded Gauss limitedLinear 1` + `cellLimited Gauss linear 1`), `residualControl 1e-5`, and `phi`-based mass-flow verification in `run/postprocess.py`.
  - **Clean 110/110 Execution:** Verified all 11 STLs programmatically (`actual_e = 0.000, 0.115, 0.250, 0.350 mm` exact), meshed `11/11` `Mesh OK`, and completed all 110 cases with continuous hourly QA (max mass-balance error `0.00016%`).
  - **Fitted Correlations & Literature Benchmark (`run/fit_ed_correlations.py`):** Regime-split anchored fits achieved **1.4%–8.3% MAPE** ($R^2 = 0.81\text{–}0.99$) vs. **16.0% / 32.5% MAPE** for Ravigururajan & Bergles (1996) on turbulent 45° ribs. Key design takeaway: optimize pitch (`p/e = 10`, `e/Dh = 0.13`: peak `PEC = 1.95` ribs, `1.87` nodules) rather than increasing height to `e/Dh = 0.18` (steep form drag `f/f0` up to `5.39×`).
  - **Report & Roadmap:** Added `fig_ed_doe_preview.png`, `fig_ed_correlation_parity.png`, `fig_kays_london_jf.png`, expanded literature/validity matrix, refreshed Ch. 6 conclusions & worked sizing example, added the 8-phase 2,000-case expansion roadmap, and rebuilt `report/report.pdf`.
