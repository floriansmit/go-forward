# Siliciclastics Workflow (FSM $\to$ T>Map $\to$ DFM)

The siliciclastics workflow models the evolution of clastic reservoirs from depositional basin filling through diagenesis to tectonic fracturing.

Start with [Pre-processing](depth-preprocessing.md) to bulk-import RESQML grids,
preview top/base horizons and fit depositional layers to present-day depths.

```mermaid
graph TD
    A["1. Stratigraphic Forward Modelling<br/>(DionisosFlow or Badlands GRDECL)"] --> B["2. 3D Point Set Construction<br/>(Choose: Best-fit / Union / Control / Uber)"]
    B --> C["3. Forward Diagenesis Modelling<br/>(T>Map / Geocosm Simulation)"]
    C --> D["4. Property Appending & Interpolation<br/>(PORO, PERM, Cements, Stress)"]
    D --> E["5. Geomechanics Preparation<br/>(E, ν, μ, Gc, Dip Azimuth)"]
    E --> F["6. DFM Fracture Propagation<br/>(DFMGenerator_GRDECL.exe)"]
```

---

## 1. Stratigraphic Forward Modelling (FSM)

Source models originate as DionisosFlow 3D basin grids exported in Eclipse corner-point `.grdecl` format. Each model must contain:
- `SPECGRID`: Grid dimensions ($N_X, N_Y, N_Z$).
- `COORD`: Pillar line coordinates.
- `ZCORN`: Corner depths (positive depth in GRDECL; elevation $Z < 0$ in visualization).
- `MAPAXES`: Coordinate transformation from local grid to projected world coordinates.
- `FACIES`: Numeric integer facies code per cell.

Alternatively, the Siliciclastics profile's initial **FSM · pyBadlands** tab
prepares/runs Badlands and converts its regular stratal HDF5 output to GRDECL.
Select a depth datum and explicitly map environmental proxies to project facies
codes before adopting a model. See [Badlands FSM](badlands-fsm.md) for setup,
supported outputs and scientific limitations. This does not change the existing
DionisosFlow import or any T>Map append-back approach.

![Siliciclastics Model Preparation](../assets/images/siliciclastics_tab1_prepare.png)

### Interactive grid-cell viewer

Choose **Cross-plot** in the shared viewer to compare two properties from the
same cells. Select the axes and colour property, filter facies or a numeric
range (for example, Bathymetry 0–10), and optionally add threshold lines.
Linear, logarithmic and signed-log axes are available; signed log retains zero
and negative values. Hover shows the original property values and cell indices.
Drag to pan, scroll to zoom and double-click to reset.

GRDECL comparisons use the full active grid, independently of point-preview
sampling. Displays above 75,000 matching cells use a reproducible sample;
counts, cell fractions and **Download matching cells (CSV)** use every match.
Cell fractions are counts, not thickness-weighted proportions. Scalar units are
used as stored. This view is shared by the MVP and Carbonates workflows too.

Select the original or an augmented GRDECL in the Viewer to display its actual
corner-point cells. The default **3D viewer** supports drag-to-orbit, scroll zoom
and hover inspection of I/J/K, CellIndex and the selected property. **Grid display**
offers the full model, a movable I/J cutaway, or a single I, J or K layer. The
K-layer range clips the volume, and **Visible facies** filters categorical values
and exposes their internal boundaries. Vertical exaggeration changes the display
aspect only; coordinates and property values remain unchanged.

**Map viewer** displays a selected K layer's top faces; **Cross-section** displays
a complete I/J/K cell slice that can also be rotated. This replaces the former
experimental K-layer preview checkbox. Converted and reduced point sets continue
to use point views because they do not contain cell geometry.

Grid-cell rendering uses all cells from the GRDECL, independently of **Maximum
plotted rows**. Shared coincident internal faces are removed before sending the
mesh to the browser. Fault-side faces, inclined pillars, MAPAXES and inactive
ACTNUM cells are respected. Missing property values are omitted. Returned DFN
table properties are joined by CellIndex and display only cells with results.
Large, heavily faulted or heavily filtered grids can produce more exposed faces
and require more browser memory; clip the grid to inspect a smaller region.

The viewer accepts inline SPECGRID/COORD/ZCORN geometry and numeric cell
properties, with optional MAPAXES, GRIDUNIT, MAPUNITS and ACTNUM. Units default
to metres when GRIDUNIT is absent. Its cached geometry reloads when the file's
size or modification time changes. Camera orientation is retained while changing
filters and slices within a view.

All 3D grid, horizon, comparison, point-cloud and fracture viewers share the
GeoDecision-style controls: **left-drag orbit**, **middle-drag pan**, and **wheel
zoom**. **Reset camera** restores the starting view; **Top** and **Front** provide
view presets. Three-dimensional viewers use perspective without a projection
toggle. Plan-view maps retain their top-down view and left-drag panning. Each
viewer retains its own camera while properties or displayed cells change.

---

## 2. Diagenesis Modelling Approaches (T>Map)

GO-Forward provides four alternative strategies to bridge the source grids to T>Map:

| Approach | Description | Use Case | Append-back Method |
| :--- | :--- | :--- | :--- |
| **Best-fit** | Direct cell-center export for each realization independently. | High-resolution single realization runs. | Exact `CellIndex` matching. |
| **Union** | Aggregates all actual facies cells across all realizations into one file per facies. | Full-fidelity multi-realization diagenesis. | Exact lookup by `Realization` and `CellIndex`. |
| **Control** | Extracts a shared top/bottom facies envelope per $(I, J)$ column across realizations with regular vertical controls. | Workload reduction while capturing the multi-realization facies envelope. | Vertical column interpolation into each realization. |
| **Uber** | Regular 3D grid lookup library per facies spanning the entire model depth. | Reusable diagenesis library across future realizations. | 3D vertical interpolation. |

---

## 3. Geomechanical Parameter Preparation

Before launching discrete fracture network growth, empirical rock-physics formulas translate porosity, cement fractions, and effective stress into linear elastic and fracture mechanics properties.

![Geomechanical Parameter Preparation](../assets/images/dashboard_tab2_geomechanics.png)

### Clean Sandstone & Carbonate Critical Porosity Model
Based on critical porosity rock physics (Nur et al., Mavko et al.):

$$E = E_{\text{ref}} \left(\max\left(0, 1 - \frac{\phi}{\phi_c}\right)\right)^m \left(1 + c_f C_{\text{cement}}\right) \left(1 + s_f \frac{\sigma'}{\sigma'_{\text{ref}}}\right)$$

- $\phi$: Total porosity (fraction).
- $\phi_c$: Critical porosity ($\sim 0.38 - 0.42$).
- $m$: Porosity exponent.
- $C_{\text{cement}}$: Volume fraction of quartz/carbonate cement.
- $\sigma'$: Effective stress (MPa).

### Shale Compaction & Stiffening Model
Empirical exponential stiffening with porosity reduction:

$$E = E_{\text{ref}} e^{-m \phi}$$

### Top-Horizon Dip Azimuth Calculation
Local down-dip azimuth $\theta$ is derived by fitting a Gaussian-weighted local plane to the model-top depth:

$$\theta = \text{atan2}\left(\frac{\partial z_{\text{depth}}}{\partial x}, \frac{\partial z_{\text{depth}}}{\partial y}\right) \pmod{360^\circ}$$

---

## 4. DFM / DFN Fracture Modelling

The geomechanically prepared GRDECL is passed to Michael Welch's `DFMGenerator_GRDECL.exe`. The generator models subcritical fracture propagation, layer-bound joint development, and regional tectonic deformation episodes:

1. **Subgrid Cropping:** Generates structurally complete, smaller test grids using `crop_grdecl.py` to accelerate testing.
2. **Execution:** Launched via `scripts/run_dfn_generator.py` with real-time stdout streaming and status tracking in `run_status.json`.
3. **Outputs:** Produces fracture network geometry (`.fab` files) and upscaled equivalent continuous fracture properties (`PERMX`, `PERMY`, `PERMZ`, `P32`, `P33`).

![DFM Generator Runner](../assets/images/dashboard_tab3_dfm_run.png)

