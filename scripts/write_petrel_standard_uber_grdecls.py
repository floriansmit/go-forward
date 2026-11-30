from __future__ import annotations

import argparse
import math
from pathlib import Path

from append_best_fit_tmap_to_grdecls import normalized_property_key
from append_multi_realizations_uber_tmap_to_grdecls import (
    DEFAULT_GRDECL_DIR,
    DEFAULT_POINTSET_DIR,
    NO_VALUE,
    expanded_facies_values,
    interpolate,
    read_uber_tmap_pointsets,
)
from grdecl_utils import grdecl_cell_centers, path_for_io

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_OUTPUT_DIR = ROOT / "data" / "MVP_Gassum_mvp" / "Multi-realization Uber approach" / "04_petrel_standard_grdecls_from_uber_lookup"
PETREL_PROPERTY_COLUMNS = (
    ("total_porosity_mean", "PORO", "total_porosity_mean"),
    ("total_porosity_stdev", "POROSTD", "total_porosity_stdev"),
    ("total_porosity_p10", "PORO10", "total_porosity_p10"),
    ("total_porosity_p50", "PORO50", "total_porosity_p50"),
    ("total_porosity_p90", "PORO90", "total_porosity_p90"),
    ("permeability_mean", "PERMMEAN", "permeability_mean"),
    ("permeability_stdev", "PERMSTD", "permeability_stdev"),
    ("permeability_p10", "PERM10", "permeability_p10"),
    ("permeability_p50", "PERM50", "permeability_p50"),
    ("permeability_p90", "PERM90", "permeability_p90"),
)
PERMEABILITY_MEAN_COLUMN = "permeability_mean"
# Geocosm/synthetic exports often carry only percentiles/geomeans.  When a
# *_mean column is absent, its Petrel keyword is filled from the first
# available central estimate below.  *_stdev has no honest substitute and is
# skipped instead.
COLUMN_FALLBACKS = {
    "total_porosity_mean": ("total_porosity_p50", "total_porosity_geomean"),
    "permeability_mean": ("permeability_p50", "permeability_geomean"),
}
POROSITY_PREFIX = "total_porosity"
SENTINEL_VALUES = {-77777.0, -999.0}
UNIT_CHOICES = ("auto", "fraction", "percent")


def write_petrel_property(handle, keyword: str, property_name: str, values, values_per_line: int = 6) -> None:
    handle.write(f"\n{keyword:<39}-- Generated : Petrel-compatible export\n")
    handle.write(f"-- Property name in Petrel : {property_name}\n")
    line: list[str] = []
    for value in values:
        line.append(value)
        if len(line) == values_per_line:
            handle.write("  ".join(line) + "\n")
            line = []
    if line:
        handle.write("  ".join(line) + "\n")
    handle.write("/\n")


def without_keyword_block(text: str, keyword: str) -> str:
    lines = text.splitlines()
    kept: list[str] = []
    skipping = False
    for line in lines:
        stripped = line.strip()
        head = stripped.split()[0] if stripped else ""
        if not skipping and head == keyword:
            skipping = "/" not in stripped
            continue
        if skipping:
            if "/" in stripped:
                skipping = False
            continue
        kept.append(line)
    return "\n".join(kept).rstrip()


def finite_value(text) -> float | None:
    """Return a usable float, or None for -77777/-999/NaN/inf/non-numeric tokens."""
    try:
        value = float(text)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(value) or value in SENTINEL_VALUES:
        return None
    return value


def filtered_interpolate(series, z: float, column: str, no_extrapolate: bool) -> str:
    """Vertical interpolation that ignores sentinel/non-finite samples.

    Invalid samples are dropped before interpolating so they can never be
    blended into neighbouring values; an invalid result is masked as NO_VALUE.
    """
    usable = [(sample_z, {column: attrs[column]}) for sample_z, attrs in series if column in attrs and finite_value(attrs[column]) is not None]
    value = interpolate(usable, z, column, no_extrapolate)
    return value if finite_value(value) is not None else NO_VALUE


def resolve_petrel_columns(selected_specs, available_keys: set[str]) -> tuple[list[tuple[str, str, str, str]], list[str]]:
    """Map Petrel specs to available source columns, applying *_mean fallbacks.

    Returns ``(resolved, skipped)`` where each resolved item is
    ``(spec_column, source_key, keyword, property_name)``.
    """
    resolved: list[tuple[str, str, str, str]] = []
    skipped: list[str] = []
    for column, keyword, property_name in selected_specs:
        candidates = (column, *COLUMN_FALLBACKS.get(column, ()))
        source = next((candidate for candidate in candidates if candidate in available_keys), None)
        if source is None:
            skipped.append(column)
            continue
        resolved.append((column, source, keyword, property_name if source == column else source))
    return resolved, skipped


def region_numbers(facies_values: list[int]) -> tuple[list[str], dict[int, int] | None]:
    """Return Eclipse region numbers (>= 1) for SATNUM/ROCKNUM/FIPNUM.

    Facies codes >= 1 are always used unchanged.  Codes < 1 (e.g. facies 0
    or -77777 cells), which are not valid region numbers, are each given a
    new region above the largest facies code; the mapping is returned so it
    can be documented in the output (None when no remapping was needed).
    """
    codes = sorted(set(facies_values))
    invalid = [code for code in codes if code < 1]
    if not invalid:
        return [str(value) for value in facies_values], None
    next_region = max([0, *(code for code in codes if code >= 1)]) + 1
    mapping = {code: next_region + offset for offset, code in enumerate(invalid)}
    return [str(mapping.get(value, value)) for value in facies_values], mapping


def porosity_is_percent(table, source_keys: list[str], unit: str = "auto") -> bool:
    """Decide once, for the whole point-set table, whether porosity is in vol %."""
    if unit not in UNIT_CHOICES:
        raise ValueError(f"Unknown porosity unit {unit!r}; expected one of {', '.join(UNIT_CHOICES)}")
    if unit != "auto":
        return unit == "percent"
    maximum = None
    is_porosity_key: dict[str, bool] = {}
    for xy_table in table.values():
        for series in xy_table.values():
            for _, attrs in series:
                for key, text in attrs.items():
                    if key not in is_porosity_key:
                        is_porosity_key[key] = normalized_property_key(key) in source_keys
                    if is_porosity_key[key]:
                        value = finite_value(text)
                        if value is not None and (maximum is None or value > maximum):
                            maximum = value
    return maximum is not None and maximum > 1.0


def percent_to_fraction(values: list[str]) -> list[str]:
    """Convert vol % strings to [0, 1] fractions, keeping masked cells masked."""
    converted: list[str] = []
    for text in values:
        value = finite_value(text)
        converted.append(NO_VALUE if value is None else f"{value / 100.0:.6g}")
    return converted


def interpolated_property_values(
    centers: list[tuple[float, float, float]],
    facies_values: list[int],
    table,
    property_columns: list[str],
    no_extrapolate: bool,
    petrel_property_columns=PETREL_PROPERTY_COLUMNS,
) -> tuple[dict[str, list[str]], int]:
    """Interpolate each source column per cell; result is keyed by source column key."""
    if len(centers) != len(facies_values):
        raise ValueError(f"{len(centers)} centres but {len(facies_values)} facies values")
    source_by_key = {normalized_property_key(column): column for column in property_columns}
    values_by_column = {column: [] for column, _, _ in petrel_property_columns}
    missing_series = 0

    for (x, y, z), facies in zip(centers, facies_values):
        series = table.get(facies, {}).get((f"{x:.2f}", f"{y:.2f}"))
        if not series:
            for values in values_by_column.values():
                values.append(NO_VALUE)
            missing_series += 1
            continue
        for column, values in values_by_column.items():
            values.append(filtered_interpolate(series, z, source_by_key[column], no_extrapolate))

    return values_by_column, missing_series


def write_petrel_standard_grdecls(
    grdecl_dir: Path,
    pointset_dir: Path,
    output_dir: Path,
    no_extrapolate: bool,
    include_columns: set[str] | None = None,
    property_keyword: str = "Facies",
    porosity_unit: str = "auto",
) -> None:
    selected_keys = {normalized_property_key(column) for column in include_columns or set()}
    selected_petrel_columns = [
        spec for spec in PETREL_PROPERTY_COLUMNS
        if not selected_keys or spec[0] in selected_keys
    ]
    read_columns = None
    if include_columns:
        # Also read the fallback columns so a missing *_mean can be substituted.
        read_columns = set(include_columns)
        for column, _, _ in selected_petrel_columns:
            read_columns.update(COLUMN_FALLBACKS.get(column, ()))
    property_columns, table = read_uber_tmap_pointsets(pointset_dir, read_columns)
    available_keys = {normalized_property_key(column) for column in property_columns}
    resolved, skipped = resolve_petrel_columns(selected_petrel_columns, available_keys)
    if not resolved:
        wanted = ", ".join(column for column, _, _ in selected_petrel_columns)
        raise ValueError(f"Uber T>Map point sets contain none of the required column(s): {wanted}")
    for column in skipped:
        print(f"Skipping {column}: column (and any P50/geomean fallback) not present in the Uber T>Map point sets", flush=True)
    for column, source, keyword, _ in resolved:
        if source != column:
            print(f"{keyword}: {column} not present; using {source} instead", flush=True)

    source_specs = [(source, keyword, name) for _, source, keyword, name in resolved]
    porosity_sources = sorted({source for source, _, _ in source_specs if source.startswith(POROSITY_PREFIX)})
    convert_porosity = bool(porosity_sources) and porosity_is_percent(table, porosity_sources, porosity_unit)
    permeability_source = next((source for column, source, _, _ in resolved if column == PERMEABILITY_MEAN_COLUMN), None)
    poro_source = next((source for column, source, _, _ in resolved if column == "total_porosity_mean"), None)

    Path(path_for_io(output_dir)).mkdir(parents=True, exist_ok=True)
    grdecls = sorted(grdecl_dir.glob("*.grdecl"))
    for realization_index, grdecl_path in enumerate(grdecls, start=1):
        print(f"PROGRESS {realization_index}/{len(grdecls)} Writing standard properties for {grdecl_path.name}", flush=True)
        centers = grdecl_cell_centers(grdecl_path)
        facies_values = expanded_facies_values(grdecl_path, property_keyword)
        if len(centers) != len(facies_values):
            raise ValueError(f"{grdecl_path.name}: {len(centers)} centres but {len(facies_values)} facies values")

        values_by_source, missing_series = interpolated_property_values(
            centers, facies_values, table, property_columns, no_extrapolate, source_specs
        )
        if convert_porosity:
            values_by_source = {
                source: percent_to_fraction(values) if source.startswith(POROSITY_PREFIX) else values
                for source, values in values_by_source.items()
            }
        permeability_mean_values = values_by_source.get(permeability_source) if permeability_source else None
        regions, region_mapping = region_numbers(facies_values)

        output_path = output_dir / f"{grdecl_path.with_suffix('').name}_with_uber_petrel_standard_properties.grdecl"
        with grdecl_path.open("r", encoding="utf-8") as source, open(path_for_io(output_path), "w", encoding="utf-8", newline="\n") as out:
            out.write(without_keyword_block(source.read(), property_keyword) + "\n")
            out.write("\n-- Petrel/Eclipse-standard properties interpolated from Uber facies point sets.\n")
            out.write(f"-- FACIES is copied from the original DionisosFlow/Petrel {property_keyword} keyword.\n")
            if poro_source:
                out.write(f"-- PORO is {poro_source}; PORO10/PORO50/PORO90 and POROSTD carry uncertainty summaries where available.\n")
            if convert_porosity:
                out.write("-- Porosity keywords (PORO*) were converted from T>Map vol % to fractions [0, 1].\n")
            if permeability_source:
                out.write(f"-- PERMMEAN is {permeability_source}; PERM10/PERM50/PERM90 and PERMSTD carry uncertainty summaries where available.\n")
                out.write(f"-- PERMX, PERMY, and PERMZ are {permeability_source} copied into each principal direction for Petrel/Eclipse compatibility.\n")
            for column in skipped:
                out.write(f"-- {column} was not present in the point sets and is not written.\n")
            if region_mapping:
                mapping_text = ", ".join(f"{code}->{rank}" for code, rank in region_mapping.items())
                out.write(f"-- SATNUM/ROCKNUM/FIPNUM: facies codes >= 1 are unchanged; codes < 1 are remapped to new regions: {mapping_text}\n")
            out.write(f"-- Source point-set folder: {pointset_dir}\n")
            out.write(f"-- Missing cells use Continuous NoValue: {NO_VALUE}\n")
            facies_text = [str(value) for value in facies_values]
            write_petrel_property(out, "FACIES", property_keyword, facies_text)
            write_petrel_property(out, "SATNUM", f"{property_keyword}_as_SATNUM", regions)
            # ROCK is an Eclipse PROPS table, not a cell array; ROCKNUM is the
            # per-cell rock-region selector.
            write_petrel_property(out, "ROCKNUM", f"{property_keyword}_as_ROCKNUM", regions)
            write_petrel_property(out, "FIPNUM", f"{property_keyword}_as_FIPNUM", regions)
            for source_key, keyword, property_name in source_specs:
                write_petrel_property(out, keyword, property_name, values_by_source[source_key])
            if permeability_mean_values is not None:
                write_petrel_property(out, "PERMX", f"{permeability_source}_X", permeability_mean_values)
                write_petrel_property(out, "PERMY", f"{permeability_source}_Y", permeability_mean_values)
                write_petrel_property(out, "PERMZ", f"{permeability_source}_Z", permeability_mean_values)

        print(f"{grdecl_path.name}: missing XY/facies series for {missing_series}/{len(centers)} cells -> {output_path}")


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Write Petrel/Eclipse-standard Uber GRDECLs with mean, P10/P50/P90, and standard-deviation properties."
    )
    parser.add_argument("--grdecl-dir", type=Path, default=DEFAULT_GRDECL_DIR)
    parser.add_argument("--pointset-dir", type=Path, default=DEFAULT_POINTSET_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--property", default="Facies", help="GRDECL facies/rock-type keyword used for the Uber lookup and region numbers.")
    parser.add_argument("--no-extrapolate", action="store_true", help="Use -77777 outside Uber Z range instead of nearest-level values.")
    parser.add_argument("--include-columns", nargs="+", help="Returned T>Map property columns to write. Defaults to all Petrel-standard properties.")
    parser.add_argument(
        "--porosity-unit",
        choices=UNIT_CHOICES,
        default="auto",
        help="Unit of the T>Map porosity columns. 'auto' (default) treats them as vol %% if their largest valid value exceeds 1.0; PORO* are always written as fractions.",
    )
    args = parser.parse_args()
    write_petrel_standard_grdecls(
        args.grdecl_dir,
        args.pointset_dir,
        args.output_dir,
        args.no_extrapolate,
        set(args.include_columns) if args.include_columns else None,
        args.property,
        args.porosity_unit,
    )


if __name__ == "__main__":
    main()
