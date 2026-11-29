"""Convert a folder of RESQML simulations between two present-day horizons.

Run with --help for the folder layout and options. No dashboard is required.
"""

from __future__ import annotations

import argparse
import json
import sys
import tempfile
from pathlib import Path
from zipfile import BadZipFile

from depth_preprocessing import (
    catalogue,
    default_grid_indices,
    horizon_depth_order,
    prepare_batch,
    read_resqml,
    validate_companions,
)


def convert(
    project, name, *, horizon_unit="m", positive_down=True, output=None, progress=None
):
    project = Path(project).expanduser().resolve()
    simulations = project / "simulations"
    horizons_folder = project / "horizons"
    output = (
        Path(output).expanduser().resolve() if output else project / "output" / "grdecl"
    )
    if output.exists():
        raise ValueError(
            f"Output already exists: {output}. Choose a new --output folder."
        )
    if not simulations.is_dir() or not horizons_folder.is_dir():
        raise ValueError(
            "Create horizons/ and simulations/ folders inside the project folder"
        )
    packages = sorted(
        p for p in simulations.iterdir() if p.is_file() and p.suffix.lower() == ".epc"
    )
    if not packages:
        raise ValueError(f"No EPC files found in {simulations}")
    horizons = sorted(
        p
        for p in horizons_folder.iterdir()
        if p.is_file()
        and p.suffix.lower() in {".xyz", ".csv", ".txt", ".dat", ".zmap", ".grd"}
    )
    if len(horizons) != 2:
        raise ValueError(
            f"Put exactly two horizon files in {horizons_folder}; found {len(horizons)}"
        )
    rows = []
    for index, epc in enumerate(packages):
        if progress:
            progress(
                0.1 * index / len(packages),
                f"Inspecting package {index + 1}/{len(packages)}: {epc.name}",
            )
        group = catalogue(epc)
        validate_companions(group)
        rows.extend(group)
    selected = [rows[i] for i in default_grid_indices(rows)]
    for row in selected:
        for fix in row.get("hdf_reference_fixes", {}).values():
            if progress:
                progress(
                    0.1,
                    f"Verified renamed companion: {Path(row['epc']).name} -> {Path(fix['resolved']).name}",
                )
    if progress:
        progress(0.1, f"Selected {len(selected)} simulations; comparing horizon depths")
    nodes, _, _, _ = read_resqml(selected[0])
    top, base, stats = horizon_depth_order(
        horizons, horizon_unit, positive_down, nodes[0, ..., :2]
    )
    del nodes
    if progress:
        progress(0.1, f"Top: {Path(top).name}; base: {Path(base).name}")
    output.parent.mkdir(parents=True, exist_ok=True)
    # Publish only a successful batch. A failed fit leaves no partial output folder.
    with tempfile.TemporaryDirectory(
        prefix=".depth-fit-", dir=output.parent
    ) as staging:
        stage = Path(staging) / "grdecl"
        manifest = prepare_batch(
            selected,
            top,
            base,
            stage,
            horizon_unit=horizon_unit,
            positive_down=positive_down,
            write_previews=False,
            name_prefix=name,
            progress=(
                lambda fraction, message: progress(0.1 + 0.85 * fraction, message)
            )
            if progress
            else None,
        )
        manifest["horizon_depth_statistics"] = stats
        for record in manifest["models"]:
            record["fitted"] = str(output / Path(record["fitted"]).name)
        (stage / "manifest.json").write_text(
            json.dumps(manifest, indent=2), encoding="utf-8"
        )
        if output.exists():
            raise ValueError(
                f"Output appeared during conversion: {output}; no files were replaced"
            )
        stage.rename(output)
    if progress:
        progress(1.0, f"Complete: {len(selected)} GRDECL files in {output}")
    return manifest


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Convert job/horizons/ and job/simulations/ into present-day-depth GRDECL files."
    )
    parser.add_argument(
        "--project",
        type=Path,
        default=Path("job"),
        help="Folder containing horizons/ and simulations/ (default: job)",
    )
    parser.add_argument(
        "--name",
        required=True,
        help="Output base name, e.g. Gassum creates Gassum_sim_1.GRDECL",
    )
    parser.add_argument(
        "--output", type=Path, help="New output folder (default: PROJECT/output/grdecl)"
    )
    parser.add_argument(
        "--horizon-unit",
        choices=["m", "ft"],
        default="m",
        help="Units of horizon X, Y and Z (default: m)",
    )
    parser.add_argument(
        "--z-up",
        action="store_true",
        help="Horizon Z values are elevations positive upward (default: depths positive downward)",
    )
    args = parser.parse_args(argv)
    try:
        convert(
            args.project,
            args.name,
            horizon_unit=args.horizon_unit,
            positive_down=not args.z_up,
            output=args.output,
            progress=lambda fraction, message: print(
                f"[{fraction:6.1%}] {message}", flush=True
            ),
        )
    except (ValueError, OSError, KeyError, BadZipFile) as exc:
        print(f"Conversion failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
