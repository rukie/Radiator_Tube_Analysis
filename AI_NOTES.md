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
| Turbulence Model | `kOmegaSST` (standard for internal flow / separation over turbulators) or laminar / transitional? | Open |
| Surface Roughness | Model via wall functions ($k_s$) first, resolved geometry, or both? | Open |
| Correlation Set | Which baseline correlations to compare against (Dittus–Boelter, Gnielinski, Petukhov, Shah–London)? | Open |

## Session Log

- **2026-12-20:** Initialized `PROJECT.md`, `MACHINE_SETUP.md`, and `AI_NOTES.md` to establish project scope, generic environment setup, and AI collaboration conventions.
