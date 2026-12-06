# Badlands Stratigraphic Forward Modelling

The `dev-siliciclastics` branch adds **FSM · pyBadlands** before **FSM → FDM**
in the Siliciclastics profile. DionisosFlow import remains available in the
next tab. MVP, Carbonates and Crystalline profiles retain their existing routes.
The published v0.1.0 portable executable predates this stage; use this branch's
source dashboard until a new executable release is built.

## From a Badlands run to FDM

In **Structural evolution**, enable plate bending to choose a local, regional or broad loading response. The plate settings explain the effective elastic thickness and load densities. Under surface processes, start with a uniform substrate or a west–east contact, then paint local changes. Bulk runs map erodibility multipliers. With sediment tracking enabled, the map selects the rock type in the uppermost substrate layer.

1. Run the model and use **Compare model with seismic and wells** to assess thickness and marker ties.
2. Select an exported GRDECL and open **Inspect facies and prepare for FDM**. For a seismic tie, upload top and base depth surfaces in the model coordinate system. Inspect the thickness multiplier and the map of thickness change. The fit keeps each layer’s proportional position within the interval. Cells touching a pillar with zero total model thickness are excluded and counted.
3. Enable **Define discrete facies**, choose a model property, and give each range a name, colour and project code. Each boundary belongs to the class beginning there. Use the 2D section to inspect a transect, the 3D model for the outer geometry, or the fence diagram for intersecting sections.
4. **Save prepared grid** selects the new named GRDECL. Use **Add to source GRDECLs**, then select it in **FSM → FDM**. The grid retains modelled thickness in `BDLTHICK`; a seismic tie adds `FITTHICK` in metres. The companion JSON records the horizons, fitting statistics and facies rules.

## Sediment transport and environment calculator

New models start with **Track sediment classes through erosion and deposition** selected and editable sand and mud classes. Clear the checkbox to run a bulk model. Set river loads and erodibility per class. **Sort sediment classes during downslope transport** adds separate land and marine mobility for each class. Choose equal mobility or an editable finer-grain scenario. Each slider multiplies the corresponding reference diffusion coefficient for transfers originating on that side of sea level. The surface processes tab shows the resulting coefficients in m²/year. This extension uses Badlands stream-power and slope-driven transport. The grain-size preset is a sensitivity scenario that needs calibration.

New tracked runs record each class at the same instant and layer boundary as regular stratigraphy. The exporter maps the class thicknesses to the regular nodes using the solver’s interpolation, then weights the local mixtures by preserved layer thickness at the cell corners. **BDLP1**, **BDLP2** and subsequent properties hold volume percentages. The manifest maps each keyword to its sediment name. **BDLCOV** is the percentage of cell volume with class information. Cells with incomplete support receive −1 for class percentages. Older exports and bulk runs can still use their available properties.

Under **Define discrete facies → Environment calculator**, combine sediment percentage, depositional water depth, slope, porosity, preserved accumulation rate or thickness. Positive water depth is offshore. Preserved accumulation rate is modelled thickness divided by layer duration. Fitting the model to seismic preserves its interpreted composition and depositional attributes. Choose **All** or **Any** conditions per environment. Earlier rules take priority and a named fallback captures the remaining cells. Starter rules and cutoffs are editable interpretations.

**Calculate properties** accepts named arithmetic expressions, including a sum of sediment percentages or a sand-to-mud ratio. Undefined ratios and missing inputs cannot satisfy numerical conditions. Calculated properties, FDM codes and the rule recipe are saved with the prepared GRDECL. Calculated properties use −1e30 for missing values in the export.

### Water flow, sediment supply and erosion

Open **Explore river flow by layer** after a new run, or choose one of the three properties in the **Environment calculator**. **BDLQW** is routed water discharge (m³/s), including upstream rainfall runoff and specified inlet water. **BDLQS** is the native transported sediment volume flux (m³/s), including upstream sediment sources. **BDLERO** is gross local erosion by the fluvial solver (m/yr), positive for removal. A reach can carry high sediment load with little local erosion. Offshore, the native water-routing algorithm carries the largest upstream donor discharge through a receiving node, so interpret it as river influence rather than marine current speed.

The recorder averages accepted solver timesteps within each depositional layer and averages the interpolated nodal fields over the exported cell footprint. An unobserved layer has a missing value (−1); a measured zero is valid. Older snapshots without this history remain usable for their recorded properties. In Badlands 2.3.1 the runner converts inlet volume per year into equivalent rainfall per unit node area before native routing, so changing mesh resolution does not multiply the prescribed inlet supply by cell area.

## Runtime

The default is **Managed (automatic)**. End users do not enter interpreter
paths, install Python/uv manually, or open terminals. First use requires consent
to download the solver and create a local managed environment. Internet access
and several GB of disk space are needed during setup. Subsequent runs reuse the
verified environment without downloading it again.

On Windows x64, the app imports its own Ubuntu Base environment as
`GO-Forward-Badlands` under `%LOCALAPPDATA%\GO-Forward\badlands-runtime`.
Existing WSL distributions and dashboard Python packages are not modified.
If WSL 2 is disabled, the dashboard offers **Enable Windows simulation support**,
which requests Windows administrator approval. A restart or enabling hardware
virtualization may be necessary. The app never restarts Windows automatically.
After restarting, use **Retry simulation** to reuse the saved input parameters.
The WSL feature/UAC/restart path depends on Windows policy and cannot bypass
institutional administrator restrictions.
This uses Microsoft's [WSL import mechanism](https://learn.microsoft.com/en-us/windows/wsl/use-custom-distro)
and a verified [Ubuntu Base image](https://cdimage.ubuntu.com/ubuntu-base/releases/24.04/release/).

The Ubuntu image and uv bootstrap archive are version-pinned and SHA256-checked
before use. Setup installs build tools only inside the dedicated Linux
environment, downloads managed Python 3.11.18, and installs Badlands 2.3.1,
NumPy 1.26.4 and the tested open-source meshplex fork. Other scientific packages
are also pinned; exact resolved packages are recorded inside the runtime.
Shared OS-backed locking prevents concurrent projects from installing the same
runtime twice. Setup can be retried safely, and failed setup never marks the
solver as ready. A pre-existing WSL distribution with the reserved name but no
GO-Forward ownership record is not changed.

The solver remains separate because Badlands requires NumPy <2 while the
dashboard uses NumPy 2. It is downloaded on first use, not embedded in the
application EXE. The same button-driven flow works from the portable application
when built from this branch. The old v0.1.0 download is unchanged.

Native Linux x64 can also prepare a managed runtime when GCC, GFortran and Git
are already available. Other architectures/platforms can use a separately
installed solver through **Advanced solver settings**. That panel retains
External Python and External WSL options for expert-managed installations.

Managed runtime v2 builds the checksum-verified Badlands 2.3.1 source with
GO-Forward's `drainage-chain-1` correction in both Fortran basin-routing
routines. Existing managed users get a separate v2 environment when they
approve solver setup after updating GO-Forward. The installer checks the
patch identifier before recording a successful installation.

To install the same patched solver for external use on Linux x64 or WSL,
run the following from the GO-Forward checkout with the build prerequisites
installed:

```bash
python3 scripts/bootstrap_badlands_linux.py ~/.local/share/go-forward/external-badlands-v2
```

Select `~/.local/share/go-forward/external-badlands-v2/env/bin/python`
(expanded to its absolute path) under advanced external runtime settings. The
current PyPI meshplex package is not a substitute for the tested historical
open-source fork. Do not install the Badlands solver into GO-Forward's `.venv`.

## River mixtures and flood episodes

In **Sediment supply**, choose **River mixtures** and select a dated interval or the full model. Enter mean water discharge in m³/s and total sediment in Mt/year. Percentages describe the mass mixture. Use the schedule editor for multiple rivers, migrating inlets or different mixtures between sequences. The prescribed budget uses class densities to report solid volumes. Water is shared across class rows in proportion to mass, so summing the rows counts each river once.

In **Transport processes**, steady delivery is the default. Flood episodes set the recurrence, percentage of time in flood, and fractions of total water and sediment carried during that time. Sand and mud can have different flood shares while retaining their separate mass totals. Each inlet interval starts its own cycle. A shorter last cycle retains the same fractions. These episodes represent prescribed variations in river forcing over geological time. Badlands routes both phases using its native fluvial law. Stream-power exponents control the incision response to discharge and slope, while optional alluvial deposition allows settling in low-gradient reaches. Background hillslope diffusion retains the existing class settings.

Prepared inputs include the native river schedule in `model.xml` and `river_supply_budget.csv` with amounts by interval, inlet, class and phase. GO-Forward limits transport steps at river transitions. Completed runs with layer-flow recording write the integrated inlet water and solid volumes in `runtime.json`. These are incoming volumes before erosion, downstream routing and deposition.

## Prepare And Run

1. Select or create a Siliciclastics project.
2. Define the model in the setup tabs described below.
3. Set the depth datum, environmental facies mapping and thickness threshold
   under **Output properties**, and approve first-use setup if needed.
4. Click **Run simulation**. The app saves inputs, prepares the managed runtime
   if necessary, simulates stratigraphy and automatically exports the latest
   regular HDF5 snapshot to GRDECL. Status/logs update automatically.
5. Inspect the result and choose **Add to source GRDECLs**.
6. Continue in **FSM → FDM** using Best-fit, Union, Control or Uber as before.

**Prepare run** saves inputs without executing the solver. The manual import/
export panel remains available for external `sed.timeN.hdf5` snapshots. It is
not required for a normal simulation. **Stop simulation** also cancels setup,
but an in-progress package transaction is allowed to finish safely first.

Stop an active WSL model before closing the Windows launcher: Linux processes
may outlive the Windows client. Each prepared run is single-use once the solver
starts; use a new prepared run after a failed numerical simulation.

Generated topography is a sloping upstream-to-basin surface with seeded
roughness, not a calibrated basin reconstruction. All lengths are metres and
simulation times are years. Duration must divide into whole output intervals;
each output interval must divide into whole layer intervals. The DEM needs
at least 3 x 3 nodes with equal X and Y spacing. An N x M nodal stratal grid
produces (N-1) x (M-1) GRDECL columns, not N x M cells.

### Model building

| Tab | Inputs and effect |
| --- | --- |
| Model domain | Set the projected origin, equal XY spacing, node counts, oldest and youngest ages in Ma, for the simulation. An uploaded DEM supplies its own XY domain. |
| Age framework | Enter or import named marker ages (CSV columns `marker,age_Ma`). Review elapsed time and the nearest recorded boundary. Optional whole-year alignment reduces the solver layer interval so every marker falls on a boundary. Check the displayed layer count before running. |
| Sediment classes | Optionally enable native Badlands rock tracking. Define substrate layers from top to bottom, initial thickness, erodibility, density and active-layer thickness. Grain diameter documents each class. The regular GRDECL export still classifies environmental facies from depositional elevation. |
| Structural evolution | Create a four-corner initial elevation surface, add local highs or depressions, or import an XYZ grid. Enter successive tectonic intervals with four corner rates or upload a separate rate grid per interval. Inspect contours, 3D surfaces, easting sections and the age timeline. Rates are positive down in m/Myr. Badlands receives signed cumulative vertical displacement in metres for each interval. |
| Eustasy & cyclicity | Select a bundled Haq 1987, Haq 2024 hybrid, Miller 2005/Sahagian or Miller 2024 reference offline. Both Haq families include long-term versions. You can also choose a constant, edit age/elevation tie points, or import a two-column curve. On a Windows workstation with OpenFlow installed in the standard location the editor also lists the locally installed Haq and Miller/Sahagian tables. Select a covered age interval, add an offset and optional sinusoidal cycles with period in years, amplitude in metres and phase in degrees. The composite plotted in the editor is written to the run. |
| Sediment supply | Define named inlets over elapsed years or geological ages. Bulk sources use a solid density of 2,650 kg/m³; with class tracking enabled, select the supplied class. Assign annual water discharge in m³/yr and sediment load in Mt/yr. Use coincident rows to mix classes and apportion the total water discharge across those rows. |
| Transport processes | Set stream-power erodibility and aerial and marine hillslope diffusion. |
| Waves impact | Enable Badlands wave-driven redistribution. Set wave-grid spacing, median grain diameter, update interval, wave base and directional climates by elapsed time or geological age. Give rows the same interval for a mixture of wave heights and directions, with activity percentages totalling at most 100. Directions are measured counterclockwise from east and indicate where waves come from. |
| Climate | Set constant rainfall or a series of rainfall rates in m/yr covering the simulation. |
| Simulation parameters | New runs span 5 Myr. Choose 10, 50 (default), or 100 kyr per layer for 500, 100, or 50 layers. Snapshots default to every 100 kyr. Transport advances adaptively with a default ceiling of 1,000 years, reduced when necessary to one tenth of the effective layer interval. |
| Output properties | Set initial porosity and compaction, the GRDECL depth datum, minimum active thickness and environmental facies mapping. |

![Simulation timing controls for a five-million-year run](../assets/badlands-simulation-timing.png)

The editor follows the clastic workflow documented in the DionisosFlow 2026 XES tutorial. Its controls generate [Badlands XML](https://badlands.readthedocs.io/en/latest/xml.html). The run directory contains the DEM, displacement maps, sea-level time series, any substrate maps and the saved settings. Reference curve files from the local OpenFlow installation are read on demand.

### Drawing structural maps

In **Structural evolution**, enable **Edit initial surface on map** or choose a structural interval and enable **Edit interval subsidence rate on map**. Bathymetry uses elevation in metres (positive up); interval maps use m/Myr (positive down).

Drag with **Brush set** or **Brush offset**. Set a value and radius in metres, then choose **Apply to map**. For **Polygon fill**, click successive vertices. For **Interpolate picks**, enter a value before each click; applying builds a surface from the nearest eight control points using inverse-square distance weighting. **Smooth** uses a Gaussian with the specified radius as its standard deviation. Offset, scale and upper/lower bounds operate across the whole grid.

Review applied operations and use **Undo** or **Redo** while editing. The canvas previews up to 160 nodes along each axis. Edits and downloaded XYZ grids use the full model resolution. Preparing a run saves the resulting grids and the operation history in its settings.

### Comparing seismic and well observations

Choose a saved run and a regular stratigraphy snapshot. Open **Compare model with seismic and wells**. Use projected XY in the same CRS and units as the model.

- **Age–depth markers** uses the saved framework for a run or an explicitly supplied time origin and layer interval for an external regular snapshot. Enter or import well picks (`well,marker,x_m,y_m,depth_m`) in a common vertical datum. Each dated horizon is tied to the top of its preserved interval (or to the initial layer base for the oldest boundary). By default off-boundary ages are flagged; optional snapping reports both requested and modelled ages. Out-of-grid, younger-than-snapshot and unpreserved horizons are excluded from residuals. Export the entire table, including unresolved picks. This is a fixed-layer, non-restart correlation workflow.
- **Seismic thickness** sums the selected depositional layers and interpolates thickness at the XY locations in an interpreted isopach file. Supply XYZ in metres or interval two-way time in milliseconds with an interval velocity. The residual map and table use model minus observed thickness. Picks outside the grid are excluded from the statistics.
- **Well logs** accepts LAS or named-column CSV. Choose the vertical depth and observed curve, enter the well XY and elevation of the log zero, and select metres or feet. Use TVD or a vertical well; convert deviated-well MD beforehand. Compare porosity (fraction or percent), project environmental facies codes, or a synthetic gamma-ray response with editable environmental end members. Only overlapping finite samples contribute to the scores. Export the matched values and residuals as CSV.

The managed runtime is shared across projects and remains outside the source
repository and model folders. `GO_FORWARD_RUNTIME_HOME` can override its host
location for development/testing. Windows normally uses the LocalAppData path
above; Linux uses `~/.local/share/go-forward/badlands-runtime`. No application
updates or project deletion automatically unregister a Linux distribution.

## Output Layout

```text
data/<project>_siliciclastics/
  FSM pyBadlands/runs/<name>_<timestamp>/
    settings.json         # Model settings and DEM hash
    model.xml             # Generated Badlands model
    dem.csv               # Ordered SW-to-NE, X varies fastest
    tectonics.csv         # Optional cumulative vertical displacement
    run_model.py          # Versioned runner copied into the run
    run_status.json       # Supervisor status
    export_settings.json  # Immutable automatic-export parameters
    execution_settings.json # Runtime choice and first-use download permission
    launcher.log
    setup.log
    badlands.log
    runtime.json          # Actual solver/Python versions after success
    output/h5/...         # Real Badlands outputs
    grdecl/
      <model>.grdecl
      <model>.badlands.json
  original_grdecl/        # Only explicitly adopted models are copied here
```

## Geometry And Properties

The converter follows upstream
[`strataMesh.layerMesh` and `write_hdf5_stratal`](https://github.com/badlands-model/badlands/blob/master/src/badlands/underland/strataMesh.py):
`coords` supplies regular grid nodes, `layDepth` contains **basal elevations**,
`layThick` supplies thickness, and `layElev` records depositional elevation
relative to contemporaneous sea level. Despite its name, `layDepth` is not
positive-down burial depth. Each nodal quad becomes a corner-point column;
the converter does not treat nodes as cell centres or interpolate the TIN.

- GRDECL Z is `datum_elevation_m - Badlands elevation`, positive downward.
  No seismic stretch/squeeze, burial shift, CRS reprojection or unit conversion
  is inferred. Supply appropriate absolute elevations before handing to T>Map.
- K=1 is the youngest/topmost layer. `BDLLAYER` preserves the original
  oldest-first HDF5 layer index, starting at 1.
- Globally empty layers are omitted. Local pinchouts retain their true corner
  depths and become inactive when mean cell thickness is below the threshold.
  Best-fit point export honours `ACTNUM` without compacting original CellIndex
  identities; the other standard routes exclude the inactive Facies=0 cells.
- `Facies` is an explicitly selected **environmental proxy**, based on mean
  corner `layElev`: terrestrial at >=0 m, shallow marine between 0 and the
  specified palaeowater-depth threshold, offshore below it. These are not
  automatically equivalent to Gassum lithofacies or grain-size predictions.
  Map them deliberately to project codes or create a separate Badlands project.
- `BDLPALEO` retains mean depositional elevation; `BDLTHICK` records mean
  present layer thickness. `PORO`, when available, comes from `layPoro` as
  fractions in [0,1]. No permeability or T>Map diagenesis is invented.
- The manifest records source SHA256, conversion settings, datum and mapping.
  Exporting refuses to overwrite a prior grid. Adoption preserves existing
  grids and facies definitions, and rejects codes missing from an existing
  project dictionary. A new dictionary is created only for a project without one.

Only complete, regular, serial `sed.timeN.hdf5` outputs are supported. TIN
`stratal.time*`, partitioned `*.pN.hdf5`, irregular grids, inconsistent layer
bases or thicknesses, invalid porosity and empty depositional models are
rejected rather than silently resampled. Multi-lithology fractions are not
currently converted.

## Command Line

```powershell
uv run python scripts/export_badlands_to_grdecl.py path/to/sed.time10.hdf5 path/to/model.grdecl --datum-elevation 0 --shallow-depth 30 --facies-codes 8 4 1
```

The run supervisor can also be used independently:

```powershell
uv run python scripts/run_badlands_fsm.py --run-dir "path/to/prepared/run" --backend wsl --distribution Ubuntu-24.04 --python /home/yourname/badlands-env/bin/python --probe
```

Remove `--probe` to execute the prepared model. See the upstream
[XML reference](https://badlands.readthedocs.io/en/latest/xml.html) for the
meaning and units of model parameters. Badlands remains separately licensed;
this integration does not redistribute its solver source or binaries.

## Validation

A real WSL run with Badlands 2.3.1 used a 15 x 15 node DEM, 20,000 years,
10,000-year outputs, 5,000-year layer recording, erodibility 1e-5 and
subsidence 0.002 m/year (remaining settings at the dashboard defaults).
Its final snapshot exported to a 14 x 14 x 3 GRDECL containing 261 active cells.
Best-fit export produced 261 points with original CellIndex identities, and
synthetic T>Map returns reattached 30 properties to all 261 active cells.
The remaining 327 inactive cells retain the full original grid indexing.

Automated tests cover analytic layer geometry, coordinate ordering and datum,
pinchouts, missing/invalid data, non-overwrite handoff, process supervision,
cancellation, all four profile tab layouts and the dashboard's setup/export/
adoption/preview sequence. This verifies integration and geometry handling,
not geological calibration or equivalence to DionisosFlow sedimentology.

Managed first-use setup was also exercised from a clean app-owned Ubuntu Base
image on a Windows host with WSL 2 already enabled. It installed the compiler
prerequisites and solver, simulated the same test model, and automatically
exported its GRDECL. A browser-only Run simulation test and a compiled Windows
worker test (without Python/uv on PATH) also completed using the managed solver.
The Windows feature-enablement/UAC path is covered by mocked tests rather than
disabling/re-enabling WSL on the development computer. Institutional deployment
should still test that prerequisite path on a representative clean machine.

## Simulation controls and post-run scripts

Choose a snapshot interval or save every one, two or five deposited layers. The last snapshot retains the preserved layers. Numerical precision settings control the minimum adaptive step and the generated terrain seed. Output properties can additionally record peak routed discharge, time exposed or in shallow water, and the share of gross fluvial deposition in shallow water. Time percentages use actual step durations. The deposition share includes fluvial deposits subsequently eroded. Unobserved or unsupported values are marked missing. The chosen shallow-water threshold is stored with the history.

In **Calculation scripts**, load or edit ordered arithmetic assignments such as `NETSAND = BDLTHICK * BDLP1 / 100` when BDLP1 is sand. These additional properties are calculated at export, written to the GRDECL, and available for facies rules. A script can be reused for a manual export. Studies with a scripted baseline export each case and expose the volume-weighted mean of each calculated property over its valid active cells as a response.

## Uncertainty and risk analysis

In **FSM · pyBadlands**, select **Uncertainty and risk analysis**. Set baseline ranges beforehand in **Uncertainty parameters**, or choose them in **Design a study**. Choose a prepared baseline, including a calibrated run with its local solver hooks. Each study saves a copy of the inputs in the project's `FSM pyBadlands/studies` folder. Input ranges are percentages of the effective baseline forcing. A range of 75–125% on rainfall scales each climate interval by the same sampled factor.

- **One factor at a time** runs the reference plus a low and high case for each selected input. Select a response to compare the changes from the reference.
- **Latin hypercube** runs the reference plus the requested number of joint samples. Each input has an independent uniform distribution over its selected range. The seed reproduces the input design. P10, P50 and P90 are ascending sample percentiles. Risk is the fraction of sampled cases strictly above or below the decision threshold. A spatial risk map shows the probability of falling below a minimum preserved thickness at each cell.
- **Response surface** fits linear effects and pairwise interactions to the sampled runs. Leave-one-case-out prediction error and Q² describe its predictive performance. The probability summaries use the full simulation results.

Select **Stenlille seismic and held-out markers** when working with that project's local XY and age framework. For other models, upload local `x_m`, `y_m` and `observed_m` columns. A blank `elapsed_years` compares full preserved thickness. A time on a saved layer boundary compares preserved height above base at that time. The fine-sediment response counts tracked classes whose names contain silt, clay or mud and weights their proportions by preserved thickness where class history is available.

**Study results** shows progress, failures, exports and completed cases after reopening the project. **Stop study** stops the current solver and the remaining queue. **Retry unfinished cases** uses fresh case directories and retains successfully scored cases.
