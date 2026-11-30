from __future__ import annotations

import argparse
import bisect
import math
import os
import re
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_GRDECL_DIR = ROOT / "data" / "MVP_Gassum_mvp" / "original_grdecl"
DEFAULT_POINTSET_DIR = ROOT / "data" / "MVP_Gassum_mvp" / "Best-fit approach" / "02_3d_points_with_tmap_data"
DEFAULT_OUTPUT_DIR = ROOT / "data" / "MVP_Gassum_mvp" / "Best-fit approach" / "03_augmented_grdecls_with_tmap_data"
NO_VALUE = "-77777"
MATCH_TOLERANCE_M = 0.05
IDENTITY_COLUMNS = {"x", "y", "z", "facies", "cellindex", "point_id", "pointid", "realization", "controlcolumn"}
GRDECL_KEYWORD_ALIASES = {
    "total_porosity_mean": "POROMEAN",
    "total_porosity_stdev": "POROSTD",
    "total_porosity_p10": "PORO10",
    "total_porosity_p25": "PORO25",
    "total_porosity_p50": "PORO50",
    "total_porosity_p75": "PORO75",
    "total_porosity_p90": "PORO90",
    "permeability_mean": "PERMMEAN",
    "permeability_stdev": "PERMSTD",
    "permeability_p10": "PERM10",
    "permeability_p25": "PERM25",
    "permeability_p50": "PERM50",
    "permeability_p75": "PERM75",
    "permeability_p90": "PERM90",
    "effective_stress_mpa": "EFFSTRESS",
    "intergranular_porosity_p50": "IGPORO50",
    "quartz_cement_p50": "QUARTZCM50",
    "total_cements_p50": "TOTCEM50",
    "total_carbonate_cmt_p50": "CARBCEM50",
    "total_clay_cmt_p50": "CLAYCEM50",
    "time": "TIME",
    "temperature": "TEMP",
    "burial_depth": "BURIAL",
    "effective_stress": "EFFSTRESS",
    "overpressure": "OVERPRESS",
    "grain_size_p50": "GRNSIZE50",
    "grain_sorting_p50": "GRNSORT50",
    "grain_coating_p50": "GRNCOAT50",
    "permeability_geomean": "PERMGEOM",
}


def path_for_io(path: Path) -> str:
    """Return a Windows extended-length path when required for file I/O."""
    text = str(path.resolve())
    if os.name != "nt" or text.startswith("\\\\?\\"):
        return text
    if text.startswith("\\\\"):
        return "\\\\?\\UNC\\" + text[2:]
    return "\\\\?\\" + text


PROVENANCE_HEADER_LINES = 30


def pointset_provenance(path: Path) -> str:
    """Classify a returned T>Map point set as ``"synthetic"`` or ``"real"``.

    A point set is synthetic when its file name contains ``synthetic``
    (case-insensitive) or when any of its first header/comment lines mention
    ``synthetic``.  Everything else, including arbitrarily named Geocosm
    returns such as ``gassum_base_tmap.txt``, is treated as real.
    """
    path = Path(path)
    if "synthetic" in path.name.lower():
        return "synthetic"
    if path.is_file():
        with open(path_for_io(path), "r", encoding="utf-8", errors="replace") as handle:
            for _, line in zip(range(PROVENANCE_HEADER_LINES), handle):
                if "synthetic" in line.lower():
                    return "synthetic"
    return "real"


def require_consistent_provenance(paths, allow_mixed: bool = False) -> str:
    """Return ``"real"``, ``"synthetic"`` or ``"mixed"`` for a group of point sets.

    Raises ``ValueError`` when the group mixes real and synthetic point sets,
    unless ``allow_mixed`` is true, and when ``paths`` is empty.
    """
    paths = [Path(path) for path in paths]
    if not paths:
        raise ValueError("No point sets supplied; cannot determine provenance")
    by_kind: dict[str, list[str]] = defaultdict(list)
    for path in paths:
        by_kind[pointset_provenance(path)].append(path.name)
    if len(by_kind) == 1:
        return next(iter(by_kind))
    if not allow_mixed:
        raise ValueError(
            "Refusing to mix real and synthetic T>Map point sets "
            f"(real: {by_kind['real']}; synthetic: {by_kind['synthetic']}). "
            "Remove one set or pass --allow-mixed."
        )
    return "mixed"


def tokenize_grdecl(path: Path, wanted: set[str], optional: set[str] | None = None) -> dict[str, list[str]]:
    """Return raw tokens for ``wanted`` (required) and ``optional`` keywords.

    A keyword record ends at the first ``/``; anything after it on the same
    line is ignored rather than ingested as data.
    """
    optional = set(optional or ()) - set(wanted)
    keywords = set(wanted) | optional
    values: dict[str, list[str]] = {}
    keyword: str | None = None
    with open(path_for_io(path), "r", encoding="utf-8") as handle:
        for raw in handle:
            # Eclipse/Petrel comments can appear after a keyword/value on the
            # same line (for example `SPECGRID -- Generated : Petrel`).
            # Remove that suffix before tokenising, rather than treating the
            # comment words as numeric data.
            line = raw.split("--", 1)[0].strip()
            if not line:
                continue
            data, slash, _ = line.partition("/")
            tokens = data.split()
            if keyword is None and tokens and tokens[0] in keywords:
                keyword = tokens[0]
                values.setdefault(keyword, [])
                tokens = tokens[1:]
            elif keyword is None:
                continue
            values[keyword].extend(tokens)
            if slash:
                keyword = None
    missing = set(wanted).difference(values)
    if missing:
        raise ValueError(f"{path} is missing required GRDECL keyword(s): {', '.join(sorted(missing))}")
    return values


def mapaxes_transform(mapaxes: list[float] | None, grid_unit: str | None = None):
    """Return a local-grid -> map-coordinate transform.

    MAPAXES is point-on-Y-axis, origin, point-on-X-axis.  The axis vectors are
    normalised by their own length, so any reference-axis length (for example
    1000 m or 6000 m) gives a unit-scale rotation.  Missing MAPAXES, or a
    GRIDUNIT that declares the grid already in MAP coordinates, gives identity.
    """
    if not mapaxes or (grid_unit and "MAP" in grid_unit.upper()):
        def identity(local_x: float, local_y: float) -> tuple[float, float]:
            return local_x, local_y

        return identity
    if len(mapaxes) < 6:
        raise ValueError(f"MAPAXES needs 6 values; got {len(mapaxes)}")
    origin_x, origin_y = mapaxes[2], mapaxes[3]
    x_vector = (mapaxes[4] - mapaxes[2], mapaxes[5] - mapaxes[3])
    y_vector = (mapaxes[0] - mapaxes[2], mapaxes[1] - mapaxes[3])
    x_length = math.hypot(*x_vector)
    y_length = math.hypot(*y_vector)
    if x_length == 0.0 or y_length == 0.0:
        raise ValueError(f"MAPAXES has a zero-length axis vector: {mapaxes[:6]}")
    x_unit = (x_vector[0] / x_length, x_vector[1] / x_length)
    y_unit = (y_vector[0] / y_length, y_vector[1] / y_length)

    def transform(local_x: float, local_y: float) -> tuple[float, float]:
        return (
            origin_x + local_x * x_unit[0] + local_y * y_unit[0],
            origin_y + local_x * x_unit[1] + local_y * y_unit[1],
        )

    return transform


def grdecl_cell_centers(path: Path) -> list[tuple[float, float, float]]:
    data = tokenize_grdecl(path, {"SPECGRID", "COORD", "ZCORN"}, optional={"MAPAXES", "GRIDUNIT"})
    nx, ny, nz = (int(float(v)) for v in data["SPECGRID"][:3])

    def expand_numeric(tokens: list[str]) -> list[float]:
        values: list[float] = []
        for token in tokens:
            if "*" in token:
                count, value = token.split("*", 1)
                values.extend([float(value)] * int(float(count)))
            else:
                values.append(float(token))
        return values

    coord = expand_numeric(data["COORD"])
    zcorn = expand_numeric(data["ZCORN"])
    mapaxes = expand_numeric(data.get("MAPAXES", []))
    grid_unit = " ".join(data.get("GRIDUNIT", []))

    expected_coord = (nx + 1) * (ny + 1) * 6
    expected_zcorn = nx * ny * nz * 8
    if len(coord) != expected_coord:
        raise ValueError(f"{path} has {len(coord)} COORD values; expected {expected_coord}")
    if len(zcorn) != expected_zcorn:
        raise ValueError(f"{path} has {len(zcorn)} ZCORN values; expected {expected_zcorn}")

    transform = mapaxes_transform(mapaxes, grid_unit)

    def pillar_xy(i: int, j: int) -> tuple[float, float]:
        idx = (j * (nx + 1) + i) * 6
        return coord[idx], coord[idx + 1]

    def z_value(i: int, j: int, k: int, di: int, dj: int, dk: int) -> float:
        return zcorn[(2 * k + dk) * (2 * ny) * (2 * nx) + (2 * j + dj) * (2 * nx) + (2 * i + di)]

    centers: list[tuple[float, float, float]] = []
    for k in range(nz):
        for j in range(ny):
            for i in range(nx):
                pillars = (pillar_xy(i, j), pillar_xy(i + 1, j), pillar_xy(i, j + 1), pillar_xy(i + 1, j + 1))
                local_x = sum(x for x, _ in pillars) / 4.0
                local_y = sum(y for _, y in pillars) / 4.0
                x, y = transform(local_x, local_y)
                z = -sum(z_value(i, j, k, di, dj, dk) for dk in (0, 1) for dj in (0, 1) for di in (0, 1)) / 8.0
                centers.append((x, y, z))
    return centers


def read_pointset(path: Path) -> tuple[list[str], list[tuple[float, float, float, list[str]]]]:
    columns: list[str] = []
    rows: list[tuple[float, float, float, list[str]]] = []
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
            parts = line.split()
            if len(parts) != len(columns):
                raise ValueError(f"{path} data row has {len(parts)} values; expected {len(columns)}")
            if columns[:3] != ["X", "Y", "Z"]:
                raise ValueError(f"{path} must begin with X,Y,Z columns")
            rows.append((float(parts[0]), float(parts[1]), float(parts[2]), parts[3:]))
    if columns[:3] != ["X", "Y", "Z"]:
        raise ValueError(f"{path} must begin with X,Y,Z columns")
    return columns[3:], rows


def bucket_key(x: float, y: float, z: float, bucket_size: float = 0.10) -> tuple[int, int, int]:
    return (round(x / bucket_size), round(y / bucket_size), round(z / bucket_size))


def spatial_bucket_size(tolerance: float) -> float:
    """Bucket edge so the 3x3x3 neighbourhood search covers ``tolerance``."""
    return max(float(tolerance), 1e-6)


def assign_points_to_cells(
    centers: list[tuple[float, float, float]],
    point_rows: list[tuple[float, float, float, list[str]]],
    tolerance: float = MATCH_TOLERANCE_M,
) -> tuple[list[list[str] | None], float]:
    bucket_size = spatial_bucket_size(tolerance)
    buckets: dict[tuple[int, int, int], list[int]] = defaultdict(list)
    for index, (x, y, z) in enumerate(centers):
        buckets[bucket_key(x, y, z, bucket_size)].append(index)

    attrs_by_cell: list[list[str] | None] = [None] * len(centers)
    assigned: set[int] = set()
    max_distance = 0.0
    tol2 = tolerance * tolerance

    for x, y, z, attrs in point_rows:
        base = bucket_key(x, y, z, bucket_size)
        best: tuple[float, int] | None = None
        for dx in (-1, 0, 1):
            for dy in (-1, 0, 1):
                for dz in (-1, 0, 1):
                    for candidate in buckets.get((base[0] + dx, base[1] + dy, base[2] + dz), []):
                        if candidate in assigned:
                            continue
                        cx, cy, cz = centers[candidate]
                        dist2 = (cx - x) ** 2 + (cy - y) ** 2 + (cz - z) ** 2
                        if dist2 <= tol2 and (best is None or dist2 < best[0]):
                            best = (dist2, candidate)
        if best is None:
            raise ValueError(f"Could not match point ({x:.2f}, {y:.2f}, {z:.2f}) within {tolerance} m")
        dist2, cell_index = best
        assigned.add(cell_index)
        attrs_by_cell[cell_index] = attrs
        max_distance = max(max_distance, dist2**0.5)

    return attrs_by_cell, max_distance


def normalized_property_key(column: str) -> str:
    label = column.split(",", 1)[1].strip() if "," in column else column
    key = re.sub(r"[^a-z0-9]+", "_", label.strip().strip('"').lower()).strip("_")
    for unit_suffix in ("_vol", "_area", "_md", "_ma", "_c", "_m", "_mpa"):
        key = key.removesuffix(unit_suffix)
    return key


def grdecl_keyword(column: str) -> str:
    key = normalized_property_key(column)
    if column in GRDECL_KEYWORD_ALIASES:
        return GRDECL_KEYWORD_ALIASES[column]
    if key in GRDECL_KEYWORD_ALIASES:
        return GRDECL_KEYWORD_ALIASES[key]
    keyword = re.sub(r"[^A-Za-z0-9_]", "_", key or column).upper()
    if not keyword:
        raise ValueError(f"Cannot convert empty column name {column!r} to GRDECL keyword")
    return keyword


def write_property(handle, keyword: str, values, values_per_line: int = 6) -> None:
    handle.write(f"\n{keyword}\n")
    line: list[str] = []
    for value in values:
        line.append(value)
        if len(line) == values_per_line:
            handle.write("  ".join(line) + "\n")
            line = []
    if line:
        handle.write("  ".join(line) + "\n")
    handle.write("/\n")


def selected_property_indices(columns: list[str], include_columns: set[str] | None = None) -> list[tuple[int, str]]:
    selected = {normalized_property_key(column) for column in include_columns or set()}
    property_indices = [(index, column) for index, column in enumerate(columns) if column.lower() not in IDENTITY_COLUMNS]
    if selected:
        property_indices = [(index, column) for index, column in property_indices if normalized_property_key(column) in selected]
    return property_indices


def cell_indices_to_attrs(
    point_rows: list[tuple[float, float, float, list[str]]],
    cell_index_attr: int,
    cell_count: int,
    source_name: str,
) -> list[list[str] | None]:
    """Place point attributes by CellIndex, failing on invalid or duplicate indices."""
    attrs_by_cell: list[list[str] | None] = [None] * cell_count
    for _, _, _, attrs in point_rows:
        raw_index = attrs[cell_index_attr]
        number = float(raw_index)
        if not math.isfinite(number) or not number.is_integer():
            raise ValueError(f"{source_name} has non-integer CellIndex {raw_index!r}")
        cell_index = int(number)
        if cell_index < 0 or cell_index >= cell_count:
            raise ValueError(f"{source_name} has CellIndex {cell_index}; valid range is 0..{cell_count - 1}")
        if attrs_by_cell[cell_index] is not None:
            raise ValueError(f"{source_name} has duplicate CellIndex {cell_index}")
        attrs_by_cell[cell_index] = attrs
    return attrs_by_cell


def append_properties(
    grdecl_path: Path,
    pointset_path: Path,
    output_path: Path,
    include_columns: set[str] | None = None,
    tolerance: float = MATCH_TOLERANCE_M,
) -> dict[str, int]:
    columns, point_rows = read_pointset(pointset_path)
    property_indices = selected_property_indices(columns, include_columns)
    if not property_indices:
        raise ValueError(f"{pointset_path.name} has no returned T>Map properties")
    centers = grdecl_cell_centers(grdecl_path)
    cell_index_attr = next((index for index, column in enumerate(columns) if column.lower() == "cellindex"), None)
    if cell_index_attr is not None:
        attrs_by_cell = cell_indices_to_attrs(point_rows, cell_index_attr, len(centers), pointset_path.name)
        max_distance = 0.0
    else:
        attrs_by_cell, max_distance = assign_points_to_cells(centers, point_rows, tolerance)
    matched = sum(attrs is not None for attrs in attrs_by_cell)
    provenance = pointset_provenance(pointset_path).capitalize()

    Path(path_for_io(output_path.parent)).mkdir(parents=True, exist_ok=True)
    with open(path_for_io(grdecl_path), "r", encoding="utf-8") as source, open(path_for_io(output_path), "w", encoding="utf-8", newline="\n") as out:
        out.write(source.read().rstrip() + "\n")
        out.write(f"\n-- {provenance} T>Map-style properties mapped from a 3D point set.\n")
        out.write(f"-- Source point set: {pointset_path.name}\n")
        out.write(f"-- Missing cells use Continuous NoValue: {NO_VALUE}\n")
        for attr_index, column in property_indices:
            keyword = grdecl_keyword(column)
            values = (attrs[attr_index] if attrs is not None else NO_VALUE for attrs in attrs_by_cell)
            write_property(out, keyword, values)

    return {"cells": len(centers), "points": len(point_rows), "matched": matched, "properties": len(property_indices), "max_distance": max_distance}


def read_tmap_table(path: Path) -> tuple[list[str], list[list[str]]]:
    """Read a T>Map pointset while retaining its full, arbitrary header."""
    columns: list[str] = []
    rows: list[list[str]] = []
    in_header = False
    with open(path_for_io(path), "r", encoding="utf-8", errors="ignore") as handle:
        for raw in handle:
            line = raw.strip()
            if line == "BEGIN HEADER":
                in_header = True
                continue
            if line == "END HEADER":
                in_header = False
                continue
            if in_header:
                columns.append(line.split(",", 1)[-1].strip().strip('"'))
                continue
            if not line or line.startswith("#") or line == "VERSION 1":
                continue
            values = line.split()
            if len(values) != len(columns):
                raise ValueError(f"{path.name} data row has {len(values)} values; expected {len(columns)}")
            rows.append(values)
    if columns[:3] != ["X", "Y", "Z"]:
        raise ValueError(f"{path.name} must begin with X, Y, Z columns")
    return columns, rows


INVALID_TMAP_VALUES = frozenset({-999.0, -77777.0})
Z_EPSILON = 1e-12


def valid_tmap_number(value: str) -> float | None:
    """Return a finite numeric T>Map value, or None for text/NaN/inf/no-value sentinels."""
    try:
        number = float(value)
    except (TypeError, ValueError):
        return None
    if not math.isfinite(number) or number in INVALID_TMAP_VALUES:
        return None
    return number


def append_column_interpolated_properties(
    grdecl_path: Path,
    pointset_path: Path,
    output_path: Path,
    include_columns: set[str] | None = None,
) -> None:
    """Append sparse returned T>Map values by I/J-column vertical interpolation.

    Real returns can omit original cells and may have a different facies label.
    For this MVP their X/Y/Z locations define the column and vertical sample
    positions; `Facies` and `point_id` are retained only as return metadata and
    never overwrite the original GRDECL facies property.
    """
    columns, rows = read_tmap_table(pointset_path)
    property_indices = selected_property_indices(columns, include_columns)
    if not property_indices:
        raise ValueError(f"{pointset_path.name} has no T>Map properties to append")

    spec = tokenize_grdecl(grdecl_path, {"SPECGRID"})["SPECGRID"]
    nx, ny, _ = (int(float(value)) for value in spec[:3])
    centers = grdecl_cell_centers(grdecl_path)
    # The I/J centre coordinates are invariant through K. Use 1 m buckets so
    # decimal rounding in external T>Map exports does not break a match.
    xy_buckets: dict[tuple[int, int], list[tuple[int, int, float, float]]] = defaultdict(list)
    for j in range(ny):
        for i in range(nx):
            x, y, _ = centers[j * nx + i]
            xy_buckets[(round(x), round(y))].append((i, j, x, y))

    samples: dict[tuple[int, int], list[tuple[float, list[str]]]] = defaultdict(list)
    unmatched_xy = 0
    for row in rows:
        x, y, z = (float(row[index]) for index in range(3))
        key = (round(x), round(y))
        candidates = [
            candidate
            for dx in (-1, 0, 1)
            for dy in (-1, 0, 1)
            for candidate in xy_buckets.get((key[0] + dx, key[1] + dy), [])
        ]
        if not candidates:
            unmatched_xy += 1
            continue
        i, j, cx, cy = min(candidates, key=lambda item: (item[2] - x) ** 2 + (item[3] - y) ** 2)
        if math.hypot(cx - x, cy - y) > 2.0:
            unmatched_xy += 1
            continue
        samples[(i, j)].append((z, row))
    if not samples:
        raise ValueError(f"Could not match any returned T>Map X/Y columns to {grdecl_path.name}")
    for series in samples.values():
        series.sort(key=lambda item: item[0])
    provenance = pointset_provenance(pointset_path)

    Path(path_for_io(output_path.parent)).mkdir(parents=True, exist_ok=True)
    with open(path_for_io(grdecl_path), "r", encoding="utf-8") as source, open(path_for_io(output_path), "w", encoding="utf-8", newline="\n") as out:
        out.write(source.read().rstrip() + f"\n\n-- Sparse {provenance} T>Map properties vertically interpolated within I/J columns.\n")
        out.write(f"-- Source point set: {pointset_path.name}; {len(rows) - unmatched_xy} of {len(rows)} rows matched by X/Y.\n")
        for property_index, column in property_indices:
            values: list[str] = []
            for cell_index, (_, _, z) in enumerate(centers):
                i = cell_index % nx
                j = (cell_index // nx) % ny
                series = [
                    (sample_z, value)
                    for sample_z, sample_row in samples.get((i, j), [])
                    if (value := valid_tmap_number(sample_row[property_index])) is not None
                ]
                if not series:
                    values.append(NO_VALUE)
                    continue
                pos = bisect.bisect_left([sample_z for sample_z, _ in series], z)
                if pos == 0:
                    value = series[0][1]
                elif pos == len(series):
                    value = series[-1][1]
                else:
                    z0, value0 = series[pos - 1]
                    z1, value1 = series[pos]
                    value = value0 if abs(z1 - z0) < Z_EPSILON else value0 + (z - z0) * (value1 - value0) / (z1 - z0)
                values.append(f"{value:.8g}")
            write_property(out, grdecl_keyword(column), values)


def scenario_token(path: Path) -> str:
    name = Path(path).name
    if name.lower().endswith(".grdecl"):
        name = name[: -len(".grdecl")]
    token = re.sub(r"[^A-Za-z0-9]+", "_", name).strip("_").lower()
    # Treat "MinSub"/"MaxSub" and "MinSubs"/"MaxSubs" as the same scenario
    # without turning an existing "MinSubs" into "MinSubss".
    return re.sub(r"(min|max)sub(?=_|$)", r"\1subs", token)


def _pointset_scenario_token(path: Path) -> str:
    return scenario_token(path).replace("ss_201_cleaned_5", "ss_201_5")


def _token_starts_with(candidate: str, token: str) -> bool:
    """Exact token-prefix match: ``model_1`` matches ``model_1_x`` but not ``model_10``."""
    return candidate == token or candidate.startswith(token + "_")


def _contains_token(candidate: str, token: str) -> bool:
    return re.search(rf"(?:^|_){re.escape(token)}(?:_|$)", candidate) is not None


def _unique(paths) -> list[Path]:
    return list(dict.fromkeys(paths))


def find_pointset_for_grdecl(grdecl_path: Path, pointset_dir: Path, reduced: bool = False) -> Path:
    """Find the returned point set for ``grdecl_path``.

    Real returns, including arbitrarily named Geocosm exports such as
    ``gassum_base_tmap.txt``, are preferred over ``*_tmap_synthetic`` files so a
    synthetic placeholder can never shadow real results.
    """
    token = scenario_token(grdecl_path)
    primary_patterns = (
        ["*_3d_pointset_control_*_tmap_synthetic", "*_3d_pointset_control_*_tmap_real*"]
        if reduced
        else ["*_3d_pointset_tmap_synthetic", "*_3d_pointset_tmap_real*", "*_3d_pointset_tmap_inferred_geocosm"]
    )
    candidates: list[Path] = []
    for pattern in primary_patterns:
        candidates.extend(p for p in sorted(pointset_dir.glob(pattern)) if _token_starts_with(_pointset_scenario_token(p), token))
    # Arbitrarily named real returns (not following the *_3d_pointset* naming).
    candidates.extend(
        p
        for p in sorted(pointset_dir.iterdir())
        if p.is_file()
        and "tmap" in p.name.lower()
        and "_3d_pointset" not in p.name.lower()
        and _token_starts_with(_pointset_scenario_token(p), token)
        and pointset_provenance(p) == "real"
    )
    candidates = _unique(candidates)
    if not candidates:
        # Legacy fallback for existing synthetic files; new exports use _3d_pointset.
        candidates = [p for p in sorted(pointset_dir.glob("*_tmap_*")) if _token_starts_with(_pointset_scenario_token(p), token)]
    if not candidates:
        # Fallback to the scenario suffix, e.g. "1_Base" or "4_MinSupply".
        parts = token.split("_fsm_fdm_")
        suffix = parts[-1] if len(parts) > 1 else token
        files = [p for p in sorted(pointset_dir.iterdir()) if p.is_file() and _contains_token(_pointset_scenario_token(p), suffix)]
        candidates = [p for p in files if "_3d_pointset_tmap_" in p.name.lower()]
        if not candidates:
            candidates = [p for p in files if "_tmap_" in p.name.lower()]
    real = [p for p in candidates if pointset_provenance(p) == "real"]
    if real:
        candidates = real
    if len(candidates) != 1:
        raise ValueError(f"Could not uniquely match {grdecl_path.name} to a point set; candidates: {[p.name for p in candidates]}")
    return candidates[0]


def append_interpolated_properties(
    grdecl_path: Path,
    pointset_path: Path,
    output_path: Path,
    facies_property: str,
    include_columns: set[str] | None = None,
) -> None:
    """Append sparse Best-fit results by vertical interpolation within facies/I/J columns."""
    columns, rows = read_pointset(pointset_path)
    if not any(column.lower() == "cellindex" for column in columns):
        append_column_interpolated_properties(grdecl_path, pointset_path, output_path, include_columns)
        return
    facies_attr = next((index for index, column in enumerate(columns) if column.lower() == "facies"), None)
    if facies_attr is None:
        raise ValueError(f"{pointset_path.name} must contain a Facies column for reduced Best-fit interpolation")
    property_indices = selected_property_indices(columns, include_columns)
    if not property_indices:
        raise ValueError(f"{pointset_path.name} has no returned T>Map properties")
    table: dict[tuple[int, str, str], list[tuple[float, list[str]]]] = defaultdict(list)
    for x, y, z, attrs in rows:
        facies = int(float(attrs[facies_attr]))
        table[(facies, f"{x:.2f}", f"{y:.2f}")].append((z, attrs))
    for series in table.values():
        series.sort(key=lambda item: item[0])
    centers = grdecl_cell_centers(grdecl_path)
    facies_values = [
        int(float(value))
        for token in tokenize_grdecl(grdecl_path, {facies_property})[facies_property]
        for value in ([token.split("*", 1)[1]] * int(token.split("*", 1)[0]) if "*" in token else [token])
    ]
    if len(facies_values) != len(centers):
        raise ValueError(f"{grdecl_path.name}: {len(centers)} cells but {len(facies_values)} {facies_property} values")
    Path(path_for_io(output_path.parent)).mkdir(parents=True, exist_ok=True)
    with open(path_for_io(grdecl_path), "r", encoding="utf-8") as source, open(path_for_io(output_path), "w", encoding="utf-8", newline="\n") as out:
        out.write(source.read().rstrip() + "\n\n-- T>Map properties vertically interpolated from reduced Best-fit points.\n")
        out.write(f"-- Source point set: {pointset_path.name} ({pointset_provenance(pointset_path)}).\n")
        for attr_index, column in property_indices:
            values = []
            for (x, y, z), facies in zip(centers, facies_values):
                # Keep only finite, non-sentinel samples; retain the raw text so
                # boundary values are written exactly as returned.
                series = [
                    (sample_z, number, attrs[attr_index])
                    for sample_z, attrs in table.get((facies, f"{x:.2f}", f"{y:.2f}"), [])
                    if (number := valid_tmap_number(attrs[attr_index])) is not None
                ]
                if not series:
                    values.append(NO_VALUE)
                    continue
                pos = bisect.bisect_left([item[0] for item in series], z)
                if pos == 0:
                    value = series[0][2]
                elif pos == len(series):
                    value = series[-1][2]
                else:
                    z0, a0, raw0 = series[pos - 1]
                    z1, a1, _ = series[pos]
                    value = raw0 if abs(z1 - z0) < Z_EPSILON else f"{a0 + (z - z0) / (z1 - z0) * (a1 - a0):.6g}"
                values.append(value)
            write_property(out, grdecl_keyword(column), values)


def main() -> None:
    parser = argparse.ArgumentParser(description="Append Best-fit T>Map point-set properties to matching GRDECL grids.")
    parser.add_argument("--grdecl-dir", type=Path, default=DEFAULT_GRDECL_DIR)
    parser.add_argument("--pointset-dir", type=Path, default=DEFAULT_POINTSET_DIR)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    parser.add_argument("--single-grdecl", type=Path, help="Append properties to only this GRDECL file.")
    parser.add_argument("--single-pointset", type=Path, help="Point set to use with --single-grdecl.")
    parser.add_argument("--vertical-interpolate", action="store_true", help="Interpolate sparse reduced Best-fit point-set results vertically within facies/I/J columns.")
    parser.add_argument("--property", default="Facies", help="Facies keyword used for reduced Best-fit interpolation.")
    parser.add_argument("--include-columns", nargs="+", help="Returned T>Map property columns to append. Defaults to all non-identity columns.")
    parser.add_argument("--tolerance", type=float, default=MATCH_TOLERANCE_M, help="XYZ matching tolerance in metres for point sets without CellIndex.")
    parser.add_argument("--allow-mixed", action="store_true", help="Allow a run to combine real and synthetic T>Map point sets.")
    args = parser.parse_args()
    include_columns = set(args.include_columns) if args.include_columns else None

    if args.single_grdecl:
        if not args.single_pointset:
            raise SystemExit("--single-pointset is required with --single-grdecl")
        grdecls = [(args.single_grdecl, args.single_pointset)]
    else:
        source_grdecls = sorted(path for path in args.grdecl_dir.iterdir() if path.is_file() and path.suffix.lower() == ".grdecl")
        grdecls = [(path, find_pointset_for_grdecl(path, args.pointset_dir, args.vertical_interpolate)) for path in source_grdecls]
    if grdecls:
        try:
            run_provenance = require_consistent_provenance([pointset for _, pointset in grdecls], args.allow_mixed)
        except ValueError as exc:
            raise SystemExit(str(exc)) from exc
        if run_provenance == "mixed":
            print("WARNING: combining real and synthetic T>Map point sets (--allow-mixed).")

    for grdecl_path, pointset_path in grdecls:
        if pointset_provenance(pointset_path) == "synthetic":
            provenance = "_synthetic"
        elif "_tmap_inferred_geocosm" in pointset_path.name:
            provenance = "_inferred_geocosm"
        else:
            provenance = ""
        output_name = grdecl_path.with_suffix("").name + f"_with{provenance}_tmap_properties.grdecl"
        output_path = args.output_dir / output_name
        if args.vertical_interpolate:
            append_interpolated_properties(grdecl_path, pointset_path, output_path, args.property, include_columns)
            print(f"{grdecl_path.name} <- {pointset_path.name}: vertically interpolated -> {output_path}")
            continue
        stats = append_properties(grdecl_path, pointset_path, output_path, include_columns, args.tolerance)
        print(
            f"{grdecl_path.name} <- {pointset_path.name}: "
            f"{stats['matched']}/{stats['cells']} cells populated, {stats['properties']} properties, "
            f"max match distance {stats['max_distance']:.3f} m -> {output_path}"
        )


if __name__ == "__main__":
    main()
