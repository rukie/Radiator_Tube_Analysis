# Radiator Tube Analysis — Project Overview

## Goal

Develop a generic, reproducible, open-source workflow to generate parameterized radiator tube geometries, mesh their internal fluid domains, run CFD simulations in OpenFOAM, and evaluate Nusselt numbers ($Nu$) and pressure drop against established heat transfer correlations.

A core objective is to independently verify manufacturer performance claims for enhanced radiator tubes (turbulators, dimples, ribs, non-circular cross-sections, and surface roughness) using first-principles CFD.

## Scope & Workflow

1. **Parametric CAD Generation (`geometry/`)**
   - All geometry is generated programmatically with **CadQuery**.
   - Build the solid tube, add internal turbulators/features, and extract the **negative fluid volume** for internal CFD.
   - Export watertight surface meshes (e.g., STL) scaled appropriately for OpenFOAM (meters vs. millimeters).
2. **Meshing (`mesh/`)**
   - Automated meshing using OpenFOAM's `blockMesh` + `snappyHexMesh` (with optional evaluation of `cfMesh` or Gmsh if needed).
   - Automatic patch/boundary naming (`inlet`, `outlet`, `wall`, and symmetry/periodic faces if used).
   - Consistent near-wall boundary layer / $y^+$ strategy across geometries.
3. **CFD Simulation (`run/`)**
   - Automated OpenFOAM case setup, solving, and post-processing driven from Python (executed in WSL).
   - Steady-state incompressible flow with heat transfer (e.g., `simpleFoam` + passive scalar or `buoyantSimpleFoam` / `chtMultiRegionSimpleFoam` depending on thermal boundary condition choice).
   - Extract bulk fluid temperatures, wall heat flux, pressure drop ($\Delta P$), friction factor ($f$), Reynolds number ($Re$), Prandtl number ($Pr$), and Nusselt number ($Nu$).
4. **Correlation & Comparison**
   - Compare baseline smooth tubes against standard correlations (e.g., Dittus–Boelter, Gnielinski, Petukhov, Sieder–Tate, Shah–London for laminar/non-circular).
   - Compare enhanced tubes (turbulators, aspect ratios, roughness) against baseline tubes and manufacturer claims using metrics such as:
     - $Nu / Nu_0$ (heat transfer enhancement)
     - $f / f_0$ (friction factor penalty)
     - Thermal Performance Factor / PEC: $(Nu / Nu_0) / (f / f_0)^{1/3}$

## Planned Geometry Matrix

### Tube Cross-Section Shapes
- Circle
- Oval
- Rectangle
- Flat Oval (Rounded Rectangle)

### Baseline Simulation Settings
- **Working fluid:** 50/50 water-glycol mix (typical automotive coolant), configurable for future fluids
- **Thermal boundary condition:** Constant wall temperature ($T_w$)
- **OpenFOAM version:** OpenFOAM Foundation 14 (`openfoam14`)
- **Tube length strategy:** Configurable $L/D_h$ ratio (entry length + test section)

### Geometric Parameters (TBD)
- Hydraulic diameter ($D_h$)
- Aspect ratio ($W/H$)
- Entry length & test section $L/D_h$ values
- Wall thickness (if conjugate heat transfer is added later)

### Turbulator Types
- None (smooth baseline)
- Square nodules
- Ribs
- *(Future candidates: dimples, louvers, wavy/corrugated walls)*

### Turbulator Patterns
- Rectilinear grid
- 30° angle
- 45° angle
- 60° angle

### Surface Roughness (Future / Exploratory)
- Smooth wall baseline
- Equivalent sand-grain roughness ($k_s$) via OpenFOAM wall functions (`nutkRoughWallFunction` / `alphatJayatillekeWallFunction`) vs. explicitly resolved roughness geometry.

## Repository Structure

```text
Radiator_Tube_Analysis/
├── geometry/       # CadQuery scripts generating fluid-domain CAD / STLs
├── mesh/           # Automated meshing scripts and OpenFOAM mesh templates
├── run/            # OpenFOAM case runners, templates, and post-processing
├── .gitignore      # Excludes generated STLs, large mesh/case outputs, etc.
├── README.md       # Quick summary of the repository
├── PROJECT.md      # Detailed project goals, matrix, and methodology (this file)
├── MACHINE_SETUP.md# Generic environment & WSL/OpenFOAM setup guide
└── AI_NOTES.md     # AI collaboration rules, branching policy, and decision log
```

## Guiding Principles

- **Generic & Portable:** Avoid hard-coded user paths, machine-specific settings, or proprietary tools so other users can clone and run the project.
- **No Secrets in Repo:** Never commit credentials, tokens, SSH keys, or personal login information.
- **Working Milestones:** Commit cleanly and push to GitHub only at working, verified steps.
- **Open-Source Stack:** CadQuery (CAD), OpenFOAM + snappyHexMesh (CFD/meshing), Python (orchestration & analysis), ParaView (visualization).

## Open Decisions

See [AI_NOTES.md](AI_NOTES.md) for the active list of open design questions (working fluid, $Re$ range, thermal boundary conditions, turbulence model, and tube length strategy).
