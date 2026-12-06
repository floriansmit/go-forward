# Badlands Studio for Windows x64

Extract the portable folder and open **Badlands Studio.cmd**. The workbench uses native PySide6 widgets, a resizable three-pane workspace and an embedded VTK/PyVista renderer. The bundled Python runtime starts the GUI directly.

The left tree contains project data, runs and ensembles. Expand a run to see its input files, exported grids and calibration data. Use **Copy** to make an independent prepared run, then **Edit** its scalar solver inputs or property script, **Save changes to run**, and **Run**. Editing a completed run starts with a copy. **New** opens the model builder.

The middle navigator switches between **Model setup** and **Post-processing**. Select a section to load it in the right workspace. **Post-processing → Open results** lists grids from the selected run. Double-click one to open the 3D viewer. **Calibration** opens the well comparison in that same workspace.

**Model setup** prepares fresh models with synthetic or imported XYZ topography, optional spatial subsidence, a constant or Haq/Miller sea-level curve, simulation and layer intervals, sediment classes, river inputs and calculated export properties. River schedule CSVs use columns `class,x_m,y_m,start_yr,end_yr,water_m3_yr,load_Mt_yr`. XYZ subsidence rates are metres per year, positive down. Imported maps must match the terrain grid. Prepared XML models with additional forcing can be opened through **Open prepared model**.

Select the project folder containing `FSM pyBadlands` and `original_grdecl`. Select a model in the tree to inspect its XML inputs or start it. **Solver settings** configures the managed WSL2 solver, an existing WSL solver, or an external Python with Badlands installed. Jobs use independent worker processes and write to the project. Reopen the project to inspect them after closing Studio.

**Sensitivity and risk** starts from a selected prepared model. Set the number of cases including the reference, uncertain parameters, their ranges and the maximum simultaneous cases. A Latin-hypercube study samples the factors jointly. One-factor-at-a-time studies use two perturbations per input plus one reference. An optional observations CSV takes `x_m,y_m,observed_m` and optional `elapsed_years` for marker height. Review each case, stop or resume a study in **Run control**. Completed Latin-hypercube studies show threshold probability and ascending percentiles of the sampled runs. Every concurrent case needs memory for a complete solver instance.

**VTK viewer** opens exported GRDECL cells and supports property selection, 3D, I/J sections, fence diagrams and vertical exaggeration. Keep the companion `.badlands.json` for the property list. **Calibration → Open well LAS** samples the active facies grid along a vertical well and displays native colour tracks using the Stenlille detailed or regional Petrel legend. Enter well coordinates in the grid CRS and a depth index tied to the grid datum. Deviated measured depths require conversion to vertical depth first.

To build from source on Windows x64, install uv and a managed Python 3.12. Choose an unused destination.

```powershell
pwsh -File packaging/build_badlands_windows.ps1 -Destination dist/Badlands-Native-Windows
```
