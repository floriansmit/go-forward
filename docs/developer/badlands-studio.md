# Badlands Studio for Windows x64

Extract the portable folder and open **Badlands Studio.cmd**. The workbench uses native PySide6 widgets, a resizable three-pane workspace and an embedded VTK/PyVista renderer. The bundled Python runtime starts the GUI directly.

The left tree contains project data, runs and ensembles. Expand a run to see its input files, exported grids and calibration data. Use **Copy** to make an independent prepared run, then **Edit** its scalar solver inputs or property script, **Save changes to run**, and **Run**. Editing a completed run starts with a copy. **New** opens the model builder.

The middle navigator switches between **Model setup** and **Post-processing**. Model setup follows the order Domain, Age framework, Sediment classes, Structural evolution, Eustasy, Sediment supply, Transport, Uncertainty and risk, Simulation parameters and Run model. The Property calculator is under Post-processing. Its script derives grid properties during GRDECL export. **Post-processing → Open results** lists grids from the selected run. Double-click one to open the 3D viewer. **Calibration** opens the well comparison in that same workspace.

**Model domain** shows the square mesh, node spacing, origin and imported terrain. Overlay regular XYZ seismic horizons, projected GeoJSON linework or polygon outlines, and a wells CSV with columns `well,x_m,y_m`. Use the same projected coordinate system in metres for each layer. Generated domains can be positioned by clicking on the map. A terrain XYZ defines its own bounds and spacing. Prepared models retain their mesh registration.

**Age framework** defines named markers in Ma and well picks in metres below a common datum. Choose the corresponding marker in each pick. **Eustasy** overlays the markers on the reference and composite sea level. Select a bundled Haq or Miller reference, set an offset and add cycles by period, amplitude and phase. A second curve can be displayed for comparison. Reference coverage must include the simulation ages.

Open **Initial terrain and background subsidence** in **Structural evolution** for the synthetic slope, terrain DEM and background-rate inputs. Structural evolution also accepts an initial bathymetry in metres below starting sea level. Dated XYZ maps specify cumulative subsidence since the initial age, positive down. Studio interpolates a regular grid onto the domain, differences consecutive maps and writes one Badlands displacement event per interval. Dated maps replace the background subsidence rate. An increase in cumulative subsidence moves the basement down. A decrease moves it up. Movement stops at the last map. On the right of the triangle, select a marker point to attach or inspect a present-day depth grid. These are observational horizons for comparison.

**Sediment supply** assigns each river a location, older and younger age, water discharge in m³/s, total sediment in Mt/yr and a mass percentage for each class. Use **Show interval totals** to sum water and sediment over active inlet locations. Large imported schedules open in this view. Clear the checkbox to edit individual intervals. Use the map to locate the selected interval. Adjacent intervals meet at their shared age. The solver receives separate per-class inputs whose sum equals the specified discharge and load. A prepared Gassum run can also have a separate distributed sediment source.

Use **Prepare geological variant** to write edits to a separate runnable folder. Studio reads legacy displacement, eustasy and river inputs from model.xml and preserves other solver controls and run-local hooks. New geological inputs and observational files travel with the run under the geology folder.

Select the project folder containing `FSM pyBadlands` and `original_grdecl`. Select a model in the tree to inspect its XML inputs or start it. **Solver settings** configures the managed WSL2 solver, an existing WSL solver, or an external Python with Badlands installed. Jobs use independent worker processes and write to the project. Reopen the project to inspect them after closing Studio.

**Uncertainty and risk** starts from a selected prepared model. Set the number of cases including the reference, uncertain parameters, their ranges and the maximum simultaneous cases. A Latin-hypercube study samples the factors jointly. One-factor-at-a-time studies use two perturbations per input plus one reference. An optional observations CSV takes `x_m,y_m,observed_m` and optional `elapsed_years` for marker height. Review each case, stop or resume a study in **Run model**. Completed Latin-hypercube studies show threshold probability and ascending percentiles of the sampled runs. Every concurrent case needs memory for a complete solver instance.

**VTK viewer** opens exported GRDECL cells and supports property selection, 3D, I/J sections, fence diagrams and vertical exaggeration. Keep the companion `.badlands.json` for the property list. **Calibration → Open well LAS** samples the active facies grid along a vertical well and displays native colour tracks using the Stenlille detailed or regional Petrel legend. Enter well coordinates in the grid CRS and a depth index tied to the grid datum. Deviated measured depths require conversion to vertical depth first.

To build from source on Windows x64, install uv and a managed Python 3.12. Choose an unused destination.

```powershell
pwsh -File packaging/build_badlands_windows.ps1 -Destination dist/Badlands-Native-Windows
```
