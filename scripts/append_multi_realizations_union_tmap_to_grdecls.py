from __future__ import annotations

import argparse
import json
from collections import defaultdict
from pathlib import Path

from append_best_fit_tmap_to_grdecls import normalized_property_key
from grdecl_utils import (
    grdecl_keyword,
    path_for_io,
    require_consistent_provenance,
    tokenize_grdecl,
    write_property,
)

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GRDECL_DIR = ROOT / "data" / "MVP_Gassum_mvp" / "original_grdecl"
DEFAULT_POINTSET_DIR = ROOT / "data" / "MVP_Gassum_mvp" / "Multi-realization union approach" / "02_union_pointsets_with_tmap_data"
DEFAULT_OUTPUT_DIR = ROOT / "data" / "MVP_Gassum_mvp" / "Multi-realization union approach" / "03_augmented_grdecls_from_union_lookup"
NO_VALUE = "-77777"
IDENTITY_COLUMNS = {"x", "y", "z", "facies", "realization", "cellindex", "point_id", "pointid", "controlcolumn"}
MANIFEST_SUFFIX = ".manifest.json"


def provenance_suffix(provenance: str) -> str:
    """Output-name marker matching Best-fit's ``_with_synthetic_...`` convention."""
    return {"synthetic": "_synthetic", "mixed": "_mixed"}.get(provenance, "")


def is_pointset_file(path: Path) -> bool:
    try:
        found_begin = False
        with open(path_for_io(path), "r", encoding="utf-8", errors="ignore") as handle:
            for _ in range(300):
                line = handle.readline()
                if not line:
                    break
                marker = line.strip()
                if marker == "BEGIN HEADER":
                    found_begin = True
                elif found_begin and marker == "END HEADER":
                    return True
    except OSError:
        return False
    return False


def tmap_pointset_files(pointset_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in pointset_dir.iterdir()
        if path.is_file()
        and path.suffix.lower() not in {".md", ".xml", ".json", ".png", ".jpg", ".jpeg"}
        and is_pointset_file(path)
    )


def cell_count(grdecl_path: Path) -> int:
    specgrid = tokenize_grdecl(grdecl_path, {"SPECGRID"})["SPECGRID"]
    nx, ny, nz = (int(float(v)) for v in specgrid[:3])
    return nx * ny * nz


def selected_property_indices(columns: list[str], start_index: int, include_columns: set[str] | None = None) -> list[tuple[int, str]]:
    selected = {normalized_property_key(column) for column in include_columns or set()}
    property_indices = [(index, column) for index, column in enumerate(columns) if index >= start_index and column.lower() not in IDENTITY_COLUMNS]
    if selected:
        property_indices = [(index, column) for index, column in property_indices if normalized_property_key(column) in selected]
    return property_indices


def read_union_tmap_pointsets(pointset_dir: Path, include_columns: set[str] | None = None) -> tuple[list[str], dict[int, dict[int, dict[str, str]]]]:
    attrs_by_realization: dict[int, dict[int, dict[str, str]]] = defaultdict(dict)
    property_columns: list[str] = []
    found_any = False

    for path in tmap_pointset_files(pointset_dir):
        found_any = True
        columns: list[str] = []
        in_header = False
        with open(path_for_io(path), "r", encoding="utf-8", errors="replace") as handle:
            for raw in handle:
                line = raw.strip()
                if not line:
                    continue
                if line == "BEGIN HEADER":
                    in_header = True
                    continue
                if line == "END HEADER":
                    in_header = False
                    continue
                if in_header:
                    columns.append(line.split(",", 1)[-1].strip().strip('"'))
                    continue
                if line.startswith("#") or line == "VERSION 1":
                    continue

                if columns[:6] != ["X", "Y", "Z", "Facies", "Realization", "CellIndex"]:
                    raise ValueError(f"{path.name} must contain X,Y,Z,Facies,Realization,CellIndex before T>Map properties")
                property_indices = selected_property_indices(columns, 6, include_columns)
                for _, column in property_indices:
                    if column not in property_columns:
                        property_columns.append(column)

                parts = line.split()
                realization = int(float(parts[4]))
                cell_index = int(float(parts[5]))
                attrs_by_realization[realization][cell_index] = {column: parts[index] for index, column in property_indices}

    if not found_any:
        raise SystemExit(f"No union T>Map point sets found in {pointset_dir}")
    return property_columns, attrs_by_realization


def manifest_realizations(path: Path) -> dict[int, str]:
    """Return ``{realization id: source GRDECL filename}`` from a union manifest."""
    try:
        payload = json.loads(Path(path_for_io(path)).read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"Could not read union realization manifest {path}: {exc}") from exc
    entries = payload.get("realizations") if isinstance(payload, dict) else None
    if not isinstance(entries, list) or not entries:
        raise ValueError(f"{path} does not contain a 'realizations' list")
    mapping: dict[int, str] = {}
    for entry in entries:
        if not isinstance(entry, dict) or "id" not in entry or "grdecl" not in entry:
            raise ValueError(f"{path}: every realization entry needs 'id' and 'grdecl'")
        realization = int(entry["id"])
        name = Path(str(entry["grdecl"])).name
        if realization in mapping and mapping[realization] != name:
            raise ValueError(f"{path}: Realization {realization} is mapped to both {mapping[realization]} and {name}")
        mapping[realization] = name
    if len(set(mapping.values())) != len(mapping):
        raise ValueError(f"{path}: the same GRDECL filename is mapped to more than one Realization id")
    return mapping


def load_union_manifest(pointset_dir: Path, manifest_path: Path | None = None) -> dict[int, str] | None:
    """Load the realization manifest: an explicit path, else ``*.manifest.json`` sidecars in the point-set folder.

    All discovered manifests must agree.  ``None`` means no manifest is available
    (legacy point sets), in which case the caller falls back to positional order.
    """
    candidates = [manifest_path] if manifest_path is not None else sorted(pointset_dir.glob(f"*{MANIFEST_SUFFIX}"))
    mapping: dict[int, str] | None = None
    for candidate in candidates:
        current = manifest_realizations(candidate)
        if mapping is not None and current != mapping:
            raise ValueError(f"Union realization manifests disagree ({candidate.name}); remove stale manifests or pass --manifest")
        mapping = current
    return mapping


def resolve_realizations(
    grdecls: list[Path],
    pointset_realizations: set[int],
    manifest: dict[int, str] | None,
    explicit_selection: bool = False,
) -> list[tuple[int, Path]]:
    """Pair every GRDECL with the union Realization id it was exported as.

    With a manifest, ids are resolved by filename and any mismatch raises.
    Without one, the legacy positional order is used (sorted folder, or the
    --grdecl order, matching the builder), but only when it is consistent.
    """
    if manifest is None:
        print(
            "WARNING: no union realization manifest found; attributing Realization ids by GRDECL order. "
            "Pass --manifest (written by the union builder) to verify the mapping.",
            flush=True,
        )
        unknown = sorted(realization for realization in pointset_realizations if realization < 1 or realization > len(grdecls))
        if unknown:
            raise ValueError(
                f"Union point sets reference Realization ids {unknown} but only {len(grdecls)} GRDECL files were selected; "
                "the realization order cannot be resolved without a manifest"
            )
        return list(enumerate(grdecls, start=1))

    unknown = sorted(pointset_realizations - set(manifest))
    if unknown:
        raise ValueError(f"Union point sets reference Realization ids {unknown} that are not in the realization manifest")
    id_by_name = {name: realization for realization, name in manifest.items()}
    names = [grdecl.name for grdecl in grdecls]
    if len(set(names)) != len(names):
        raise ValueError("Selected GRDECL files must have unique filenames to resolve union realizations")
    not_in_manifest = [name for name in names if name not in id_by_name]
    if not_in_manifest:
        raise ValueError(f"GRDECL files not listed in the union realization manifest: {', '.join(not_in_manifest)}")
    missing = sorted(name for name in id_by_name if name not in names)
    if missing:
        message = f"Union realization manifest lists GRDECL files that were not selected: {', '.join(missing)}"
        if not explicit_selection:
            raise ValueError(message)
        print(f"NOTE: {message}", flush=True)
    return [(id_by_name[grdecl.name], grdecl) for grdecl in grdecls]


def append_to_grdecls(
    grdecl_dir: Path,
    pointset_dir: Path,
    output_dir: Path,
    include_columns: set[str] | None = None,
    grdecls: list[Path] | None = None,
    manifest_path: Path | None = None,
    allow_mixed: bool = False,
) -> None:
    explicit_selection = bool(grdecls)
    if not grdecls:
        grdecls = sorted(path for path in grdecl_dir.iterdir() if path.is_file() and path.suffix.lower() == ".grdecl")
    if not grdecls:
        raise SystemExit(f"No GRDECL files found in {grdecl_dir}")
    property_columns, attrs_by_realization = read_union_tmap_pointsets(pointset_dir, include_columns)
    if not property_columns:
        raise ValueError("No selected union T>Map properties were found")
    provenance = require_consistent_provenance(tmap_pointset_files(pointset_dir), allow_mixed=allow_mixed)
    manifest = load_union_manifest(pointset_dir, manifest_path)
    assignments = resolve_realizations(grdecls, set(attrs_by_realization), manifest, explicit_selection)
    Path(path_for_io(output_dir)).mkdir(parents=True, exist_ok=True)

    for progress_index, (realization_index, grdecl_path) in enumerate(assignments, start=1):
        print(f"PROGRESS {progress_index}/{len(assignments)} Appending to {grdecl_path.name} (Realization {realization_index})", flush=True)
        n_cells = cell_count(grdecl_path)
        attrs_by_cell = attrs_by_realization.get(realization_index, {})
        out_of_range = [cell_index for cell_index in attrs_by_cell if cell_index < 0 or cell_index >= n_cells]
        if out_of_range:
            raise ValueError(
                f"{grdecl_path.name}: Realization {realization_index} has CellIndex values outside 0..{n_cells - 1} "
                f"(e.g. {sorted(out_of_range)[:5]}); the union point sets do not belong to this GRDECL"
            )
        output_path = output_dir / f"{grdecl_path.with_suffix('').name}_with{provenance_suffix(provenance)}_union_tmap_properties.grdecl"
        with grdecl_path.open("r", encoding="utf-8") as source, open(path_for_io(output_path), "w", encoding="utf-8", newline="\n") as out:
            out.write(source.read().rstrip() + "\n")
            out.write("\n-- T>Map-style properties mapped from union facies point sets.\n")
            out.write(f"-- Point-set provenance: {provenance}\n")
            out.write(f"-- Source point-set folder: {pointset_dir}\n")
            out.write(f"-- Missing cells use Continuous NoValue: {NO_VALUE}\n")
            for column in property_columns:
                values = (
                    attrs_by_cell[cell_index].get(column, NO_VALUE) if cell_index in attrs_by_cell else NO_VALUE
                    for cell_index in range(n_cells)
                )
                write_property(out, grdecl_keyword(column), values)
        print(f"{grdecl_path.name}: populated {len(attrs_by_cell)}/{n_cells} cells -> {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="Append T>Map properties from union facies point sets back to source GRDECLs.")
    parser.add_argument("--grdecl-dir", type=Path, default=DEFAULT_GRDECL_DIR)
    parser.add_argument("--grdecl", action="append", type=Path, help="Source GRDECL to append to; repeat to select a subset. Defaults to all files in --grdecl-dir.")
    parser.add_argument("--pointset-dir", type=Path, default=DEFAULT_POINTSET_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument(
        "--manifest",
        type=Path,
        help="Union realization manifest (<pointset>.manifest.json written by the union builder). "
        "Defaults to *.manifest.json sidecars in --pointset-dir; without one, GRDECL order is used.",
    )
    parser.add_argument("--allow-mixed", action="store_true", help="Allow a mix of real and synthetic T>Map point sets in --pointset-dir.")
    parser.add_argument("--include-columns", nargs="+", help="Returned T>Map property columns to append. Defaults to all non-identity columns.")
    args = parser.parse_args()
    append_to_grdecls(
        args.grdecl_dir,
        args.pointset_dir,
        args.output_dir,
        set(args.include_columns) if args.include_columns else None,
        grdecls=args.grdecl,
        manifest_path=args.manifest,
        allow_mixed=args.allow_mixed,
    )


if __name__ == "__main__":
    main()
