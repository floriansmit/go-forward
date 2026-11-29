# RESQML to present-day-depth GRDECL: no dashboard

Use Python 3.12 or newer. The converter needs NumPy, SciPy and h5py. The compression
script needs only Python. In the downloadable bundle, all scripts are together.

## Windows: double-click workflow

1. Install Python 3.12 or newer once, including the Windows Python launcher.
2. Extract the entire ZIP. Put the two horizons in `job/horizons/` and the
   EPC/HDF files in `job/simulations/`, as illustrated below.
3. Double-click **Run_conversion.bat**. Enter a grid base name, choose the
   horizon units and Z direction. Press Enter to use the defaults: `model`,
   metres and positive-down depths. The launcher always creates a ZIP.

The launcher creates its own `.venv` folder and installs the dependencies there;
it does not change other Python environments. First use requires internet.
Later runs reuse the environment and check the requirements. Each run writes
its grids and archive into a new `job/output/run_.../` folder. The final message
shows exactly which archive to upload. Existing results are preserved.

The window stays open when finished or if a step fails. If conversion fails,
compression is not run. Extract the ZIP before double-clicking; do not run the
BAT file from inside the ZIP viewer. No administrator privileges or typed
terminal commands are needed once Python is installed.

The command-line workflow below remains available for batch jobs.

## 1. Set up once

Open a terminal in the extracted bundle folder and run:

```powershell
python -m pip install -r requirements.txt
```

When using the repository instead of the bundle, run commands from `scripts/`
and install with `python -m pip install -r ../standalone/requirements.txt`.

## 2. Put your inputs in this structure

```text
job/
  horizons/
    top.xyz
    base.xyz
  simulations/
    simulations.epc
    simulations.h5
```

Put exactly two horizon files in `horizons/`. Their filenames do not determine
top and base: the converter compares their depths over the first selected grid
and checks that they stay separated. Every simulation is checked during fitting.
Supported horizons: ZMAP `.dat/.zmap/.grd`, or numeric XYZ/CSV/TXT with X,Y,Z
columns and no header. Missing coverage is an error; there is no extrapolation.

Put EPC files and all their HDF companions alongside each other in `simulations/`.
One EPC/H5 pair containing all simulations works, as do several pairs. `.hdf5`
is also accepted. Do not change embedded EPC references by hand. If files were
renamed, a same-stem companion is accepted only after verifying dataset IDs.

Grid titles identify simulations, e.g. `StratGrid_Simu_1_88` and
`StratGrid_Simu_2_88`. The fullest K snapshot for each simulation is selected.
Numbers in titles take precedence over EPC filenames. Numeric EPC names are a
fallback for older individual exports. Ambiguous names or duplicate output
filenames stop conversion instead of overwriting grids.

## 3. Convert

```powershell
python convert_resqml_to_grdecl.py --project job --name Gassum
```

The terminal shows package validation, horizon selection, grid loading and
conversion progress. Successful output:

```text
job/output/grdecl/
  Gassum_sim_1.GRDECL
  Gassum_sim_2.GRDECL
  manifest.json
```

Only present-day GRDECL files are written; dashboard previews and depositional
copies are not generated. Geometry is converted to metres, including EPC files
declaring feet. Facies and scalar property values are preserved. The manifest
records the source grids, horizon hashes, units and thickness ranges.

Horizon coordinates/depths default to metres with Z positive downward. For
elevations positive upward, add `--z-up`. For horizon X,Y,Z in feet, add
`--horizon-unit ft`. The grid's own units are always read from the EPC.

Grids and horizons must share a projected map CRS and depth datum. No coordinate
reprojection or datum shift is performed. The fitter supports explicit unsplit
IJK grids without K gaps, vertical pillars and positive total thickness. Crossing
horizons, missing HDF datasets, unsupported geometry or missing coverage stop the
batch. A failed batch does not publish a partial output folder.

Existing output is never replaced. For another run, use
`--output job/output/another_run` or choose a different project folder.

## 4. Compress for upload

Standard ZIP:

```powershell
python compress_grdecl.py job/output/grdecl --format zip
```

This creates `job/output/grdecl.zip`. Compression is lossless; the archive
contains the named GRDECL files plus `manifest.json`. Original files are kept.
Use `--output path/to/new_archive.zip` to choose another filename.

The EU portal accepts only ZIP and 7z. This workflow produces ZIP; TAR/TAR.XZ
archives are not accepted there. The compression script retains TAR formats for
other uses. On one 89-layer example, GRDECL was 29.34 MB and ZIP was 6.67 MB.

Both scripts accept `--help`. They return exit code 0 on success and a nonzero
code with an error message on failure, so they can be run in batch jobs.

Maintainers can rebuild the shareable ZIP from the repository root with
`python standalone/build_bundle.py --output outputs/resqml-depth-converter.zip`.
Use a new archive filename if it already exists.
