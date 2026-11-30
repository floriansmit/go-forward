# Pre-processing: depositional grids to present-day depth

The **Pre-processing** tab starts the MVP, Siliciclastics and Carbonates workflows.
It imports RESQML packages and fits their grid geometry between two depth horizons.

Open **Property cross-plot** below the depositional-grid preview and enable
**Show property cross-plot** to compare imported properties before fitting.
You can colour by facies, filter a bathymetry interval, compare flow thresholds,
and download all matching cell values. Only properties included in the RESQML
export are offered; Water must be exported from DionisosFlow to compare it.
These controls run independently of the 3D preview.

For a terminal-only workflow without Streamlit, see the repository's
`standalone/README.md`, `scripts/convert_resqml_to_grdecl.py` and
`scripts/compress_grdecl.py`. The converter shares the same fitting engine and
needs only NumPy, SciPy and h5py; the compression script uses Python's standard
library. Standalone conversion writes fitted grids only, without dashboard previews.

1. Upload `.epc` files together with their matching `.h5`/`.hdf5` companions,
   then save the uploaded files. Multiple packages can be loaded together. On the
   desktop, local file paths can be added instead of uploading large HDF files.
   Referenced HDF companions must be alongside their EPC files.
   Browser uploads allow 2 GB per RESQML file. The server limit includes extra
   room for HTTP multipart headers. For large local batches, enter a **Local
   RESQML folder** using **Browse...** (or paste a path), then choose
   **Load RESQML folder**: all paired EPC/HDF packages
   in that folder are registered without uploading or copying their HDF arrays.
2. Select the grids to process. The fullest grid for each simulation in each
   package is selected by default, including when all simulations share one
   EPC/HDF pair; other time snapshots can be added. Dimensions and
   declared units are shown for every selected grid.
3. Import depth horizons as ZMAP grids (`.dat`, `.zmap`, `.grd`) or numeric XYZ/CSV
   files with three columns, no header: X, Y, Z. Set the horizon units (metres or
   feet) and Z sign convention. Automatic selection ranks median positive-down
   depths over the previewed grid footprint, choosing the shallowest surface as
   top and deepest as base. A depth-distribution table shows the result; crossing
   or touching surfaces are rejected. Turn automatic selection off for manual
   surface selection. Every fitted grid is checked for coverage and separation.
   **Browse horizon files...** opens a native multi-file picker; choose the files,
   then click **Add selected horizons**. Their paths are registered in place.
4. Preview each depositional grid and the selected horizons. Grid previews offer
   full geometry, cutaways and perpendicular I/J/K slices. Vertical exaggeration
   affects the view only. Source CRS units and offsets are applied automatically;
   all output coordinates and depths are in metres.
5. **Fit selected grids and preview** creates a staged batch with an interactive
   before/after comparison for each selected model. Each corner keeps its original
   fractional depth between the source top and base. Local layer pinchouts remain
   pinched. The resulting top and base match the sampled target horizons.
6. Enter a **Grid base name** and review the proposed filenames. For example,
   `name` with grid title `StratGrid_Simu_36_88` becomes `name_sim_36.GRDECL`,
   regardless of the EPC filename. Titles with `Sim_36` or `Simulation 36` also
   work. Numeric EPC names are a fallback for older individual exports. An
   unnumbered grid in a shared package blocks naming instead of guessing which
   simulation it belongs to. A single unnumbered standalone grid defaults to 1.
   Multiple snapshots of one simulation also include `_k_N`.
   The name can change after fitting without recomputing geometry.
7. Choose **Browse export folder...** and select **Export format**:
   **GRDECL files (uncompressed)** writes individual named `.GRDECL` files;
   **ZIP archive** compresses them into a standard ZIP (DEFLATE level 9).
   Then click **Export present-day grids to folder**. A fresh batch subfolder
   is created under the selected destination. For portal uploads, select ZIP. The EU portal
   accepts ZIP and 7z; TAR archives are not accepted. ZIP preserves the exact
   GRDECL bytes, contains only the named grid files, and is streamed to disk.
   `export_manifest.json` is saved alongside the export for provenance.
   The progress bar reports each grid; the completed export reports the location,
   output size and uncompressed size. Exporting does not install workflow
   grids, and can be repeated into a new batch subfolder.
8. To continue in this dashboard instead,
   **Use present-day grids in workflow** installs the completed batch in the
   project's source folder. They then appear in
   the model selectors used by the subsequent diagenesis and fracture workflows.
   Existing sources are never overwritten. A batch installs only if every selected
   model was fitted successfully. Changed input selections or file timestamps
   invalidate the staged preview and require a new fit.

Inputs and staged batches are retained under the project's `Pre-processing`
folder. Each successful batch has a `manifest.json` recording source identifiers,
K reversal, properties, horizon file hashes, input units, method, thickness ranges
and output paths. Installation is recorded separately in `installed.json`.

Progress bars show package validation, metadata inspection and HDF geometry/
property loading. Saving uploads reports the current file; depth fitting reports
each grid's horizon sampling, deformation and output-writing stages.
All selected grid dataset references are checked before any batch output is
written. Renaming EPC/HDF files in Explorer does not update the HDF filename
stored inside the EPC. If that reference fails, the loader accepts a same-stem
HDF companion only when every referenced geometry and scalar-property dataset
ID exists. It reports and records the resolution without modifying the inputs.

The inventory distinguishes **EPC source units** from **geometry working/output
units**. An exporter can store feet even when the original simulation used metres.
The importer follows the EPC metadata and converts feet using exactly
`1 ft = 0.3048 m`; all geometry previews and GRDECL geometry use metres. Imported
horizontal grid spacing is also displayed in metres as a consistency check.
Scalar property values keep their source units and are not rescaled with geometry.

## Geometry and property handling

The importer supports explicit unsplit IJK point grids with no K gaps, scalar
cell properties, constant fully defined geometry, easting/northing coordinates
and zero local CRS rotation. It matches arrays to grids using EPC UUID references,
not HDF dataset order. When K runs upward, geometry and all supported properties
are reversed together. Facies codes, porosity and other scalar values are retained
without recalculation. Declared null facies are inactive; facies zero is preserved.

GRDECL conversion supports straight pillars. Horizon fitting currently requires
vertical pillars and positive total source thickness at every pillar. Inclined
grids need an explicit lateral deformation model and are rejected for fitting.
Parametric grids, split pillars, K gaps and rotated local CRSs need conversion
before import. Unsupported layouts produce an explanation rather than guessed
geometry. The importer preserves scalar property numbers; their units are not
changed when geometry is converted to metres.

Grids and horizons must already share a projected map CRS and a depth datum.
The RESQML export can have an unknown CRS identifier; unit conversion does not
establish CRS compatibility. This tool performs no reprojection or datum shift.
XYZ depths use linear triangulation; ZMAP depths use bilinear interpolation in
their regular grid, respecting no-data nodes. Missing coverage, source inversions,
collapsed total-thickness pillars, or crossing/equal top and base horizons stop
the batch. No extrapolation is applied.

The fit is a geometric stretching and squeezing operation, not a mechanical
compaction, burial-history or volume-conservation calculation.
