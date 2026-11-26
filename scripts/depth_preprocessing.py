"""RESQML explicit IJK import and vertical horizon fitting, in metres.

Supported RESQML: unsplit explicit points, no K gaps, scalar cell properties.
Source geometry and properties are reversed together when K runs upward.
Horizon interpolation never extrapolates or bridges ZMAP no-data holes.
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

import h5py
import numpy as np
from grdecl_mesh import Grid
from scipy.interpolate import LinearNDInterpolator, RegularGridInterpolator


def text(root, path):
    return root.findtext("/".join("{*}" + p for p in path.split("/")))


def unit_scale(unit):
    value = unit.strip().lower()
    if value in ("m", "metres", "meters"):
        return 1.0
    if value in ("ft", "feet"):
        return 0.3048
    raise ValueError(f"Unsupported unit: {unit}")


def digest(path):
    h = hashlib.sha256()
    with Path(path).open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()


def discover_packages(folder, progress=None, catalogue_reader=None):
    """Find paired EPC packages without copying or loading their HDF arrays."""
    folder = Path(folder).expanduser().resolve()
    if not folder.is_dir():
        raise ValueError(f"RESQML folder not found: {folder}")
    packages = sorted(
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".epc"
    )
    if not packages:
        raise ValueError("No EPC files found in this folder")
    for index, epc in enumerate(packages):
        if progress:
            progress(
                index / len(packages),
                f"Checking package {index + 1}/{len(packages)}: {epc.name}",
            )
        rows = (catalogue_reader or catalogue)(epc)
        validate_companions(rows)
    if progress:
        progress(1.0, f"{len(packages)} EPC/HDF packages validated")
    return [str(p) for p in packages]


def validate_companions(rows):
    """Check unique HDF references, including files removed after cataloguing."""
    companions = set()
    for row in rows:
        for proxy in (row["proxy"], *(p["proxy"] for p in row["properties"])):
            path = row["proxies"].get(proxy)
            if not path:
                raise ValueError(
                    f"{Path(row['epc']).name}: missing matching HDF companion reference"
                )
            companions.add(path)
    for path in companions:
        if not Path(path).is_file():
            raise ValueError(
                f"missing matching HDF companion: {path}. Re-add the EPC/HDF pair or load their local folder."
            )


def catalogue(epc):
    epc = Path(epc)
    with zipfile.ZipFile(epc) as z:
        roots = [
            ET.fromstring(z.read(n))
            for n in z.namelist()
            if n.startswith("obj_") and n.endswith(".xml")
        ]
        proxies = {}
        for r in roots:
            if not r.tag.endswith("}EpcExternalPartReference"):
                continue
            rel = f"_rels/obj_EpcExternalPartReference_{r.attrib['uuid']}.xml.rels"
            if rel in z.namelist():
                targets = [
                    e.attrib.get("Target", "")
                    for e in ET.fromstring(z.read(rel))
                    if e.attrib.get("TargetMode") == "External"
                ]
                if len(targets) == 1:
                    target = targets[0].replace("\\", "/")
                    if "/" in target or ":" in target:
                        raise ValueError(
                            "HDF companions must be alongside the EPC; external paths are unsupported"
                        )
                    proxies[r.attrib["uuid"]] = str(epc.parent / target)
    objects = {r.attrib["uuid"]: r for r in roots}
    rows = []
    for g in roots:
        if not g.tag.endswith("}IjkGridRepresentation"):
            continue
        properties = []
        for r in roots:
            if (
                not r.tag.endswith(("}DiscreteProperty", "}ContinuousProperty"))
                or text(r, "SupportingRepresentation/UUID") != g.attrib["uuid"]
            ):
                continue
            if text(r, "IndexableElement") != "cells" or text(r, "Count") != "1":
                continue
            properties.append(
                {
                    "title": text(r, "Citation/Title"),
                    "path": text(r, "PatchOfValues/Values/Values/PathInHdfFile"),
                    "proxy": text(r, "PatchOfValues/Values/Values/HdfProxy/UUID"),
                    "null": text(r, "PatchOfValues/Values/NullValue"),
                }
            )
        crs = objects[text(g, "Geometry/LocalCrs/UUID")]
        row = {
            "epc": str(epc),
            "uuid": g.attrib["uuid"],
            "title": text(g, "Citation/Title"),
            "shape": [int(text(g, n)) for n in ("Nk", "Nj", "Ni")],
            "path": text(g, "Geometry/Points/Coordinates/PathInHdfFile"),
            "proxy": text(g, "Geometry/Points/Coordinates/HdfProxy/UUID"),
            "properties": properties,
            "proxies": proxies,
            "crs": {
                n: text(crs, n)
                for n in (
                    "ProjectedUom",
                    "VerticalUom",
                    "XOffset",
                    "YOffset",
                    "ZOffset",
                    "ArealRotation",
                    "ProjectedAxisOrder",
                    "ZIncreasingDownward",
                )
            },
            "split": g.find(".//{*}SplitCoordinateLines") is not None
            or g.find(".//{*}KGaps") is not None,
            "geometry_defined": text(g, "Geometry/CellGeometryIsDefined/Value"),
            "pillar_defined": text(g, "Geometry/PillarGeometryIsDefined/Value"),
        }
        rows.append(row)
    if not rows:
        raise ValueError(f"{epc.name}: no IJK grids found")
    return sorted(rows, key=lambda r: (r["shape"][0], r["title"]))


def _array(row, proxy, path):
    filename = row["proxies"].get(proxy)
    if not filename or not Path(filename).is_file():
        raise ValueError(
            f"Missing HDF companion for {Path(row['epc']).name}; import the matching .h5 file too"
        )
    if not path:
        raise ValueError(
            "Only explicit HDF point geometry and HDF scalar cell properties are supported"
        )
    with h5py.File(filename, "r") as h:
        return h[path][()]


def read_resqml(row):
    if row["split"]:
        raise ValueError("Split pillars and K gaps are unsupported by the depth fitter")
    if row["geometry_defined"] != "true" or row["pillar_defined"] != "true":
        raise ValueError(
            "This importer requires constant, fully defined cell and pillar geometry"
        )
    crs = row["crs"]
    if (
        abs(float(crs["ArealRotation"] or 0)) > 1e-12
        or crs["ProjectedAxisOrder"] != "easting northing"
    ):
        raise ValueError(
            "Export coordinates with zero CRS rotation and easting/northing axis order"
        )
    nk, nj, ni = row["shape"]
    a = _array(row, row["proxy"], row["path"])
    if a.shape not in ((nk + 1, (nj + 1) * (ni + 1), 3), (nk + 1, nj + 1, ni + 1, 3)):
        raise ValueError(f"Unexpected point array shape {a.shape}")
    nodes = np.asarray(a, dtype=float).reshape(nk + 1, nj + 1, ni + 1, 3).copy()
    xy_scale, z_scale = unit_scale(crs["ProjectedUom"]), unit_scale(crs["VerticalUom"])
    nodes[..., :2] += [float(crs["XOffset"] or 0), float(crs["YOffset"] or 0)]
    nodes[..., 2] += float(crs["ZOffset"] or 0)
    nodes[..., :2] *= xy_scale
    nodes[..., 2] *= z_scale
    if crs["ZIncreasingDownward"] == "false":
        nodes[..., 2] *= -1
    elif crs["ZIncreasingDownward"] != "true":
        raise ValueError("Missing depth direction in the source CRS")
    if not np.isfinite(nodes).all():
        raise ValueError("Nonfinite grid coordinates")
    dz = np.diff(nodes[..., 2], axis=0)
    reverse = bool(np.all(dz <= 1e-8) and np.any(dz < -1e-8))
    if reverse:
        nodes = nodes[::-1].copy()
    if np.any(np.diff(nodes[..., 2], axis=0) < -1e-8):
        raise ValueError("Grid contains inverted layers or mixed K direction")
    props = {}
    metadata = {}
    for item in row["properties"]:
        values = _array(row, item["proxy"], item["path"])
        if values.size != nk * nj * ni:
            raise ValueError(f"{item['title']}: property size does not match grid")
        key = re.sub("[^A-Z0-9_]", "_", item["title"].upper())
        if (
            not key
            or key in props
            or key in {"SPECGRID", "COORD", "ZCORN", "ACTNUM", "MAPAXES", "GRIDUNIT"}
        ):
            raise ValueError(f"Unsupported or duplicate property name: {item['title']}")
        values = values.reshape(nk, nj, ni)
        props[key] = values[::-1].copy() if reverse else values.copy()
        metadata[key] = item
    active = np.ones((nk, nj, ni), dtype=bool)
    for key, item in metadata.items():
        if "FACIES" in key and item["null"] is not None:
            active &= props[key] != float(item["null"])
    return (
        nodes,
        props,
        active,
        {"source": row, "k_reversed": reverse, "properties": metadata, "units": "m"},
    )


def grid_from_nodes(nodes, active):
    nk, nj, ni = active.shape
    corners = np.empty((nk, nj, ni, 8, 3))
    for dk in range(2):
        for dj in range(2):
            for di in range(2):
                corners[..., 4 * dk + 2 * dj + di, :] = nodes[
                    dk : nk + dk, dj : nj + dj, di : ni + di, :
                ]
    return Grid(corners, active, "m")


def write_grdecl(path, nodes, props, active):
    # COORD straight pillars cannot reproduce curved trajectories.
    nk, nj, ni = active.shape
    coord = np.concatenate((nodes[0], nodes[-1]), axis=-1)
    for k in range(nk + 1):
        dz = nodes[-1, ..., 2] - nodes[0, ..., 2]
        fraction = np.divide(
            nodes[k, ..., 2] - nodes[0, ..., 2],
            dz,
            out=np.zeros_like(dz),
            where=abs(dz) > 1e-12,
        )
        xy = nodes[0, ..., :2] + fraction[..., None] * (
            nodes[-1, ..., :2] - nodes[0, ..., :2]
        )
        if not np.allclose(xy, nodes[k, ..., :2], rtol=0, atol=1e-6):
            raise ValueError("Curved pillars cannot be represented in GRDECL")
    zcorn = np.empty((2 * nk, 2 * nj, 2 * ni))
    for dk in range(2):
        for dj in range(2):
            for di in range(2):
                zcorn[dk::2, dj::2, di::2] = nodes[
                    dk : nk + dk, dj : nj + dj, di : ni + di, 2
                ]
    with Path(path).open("x", encoding="utf-8") as f:
        f.write(
            f"-- RESQML import; positive depth, metres\nSPECGRID\n{ni} {nj} {nk} 1 F /\nMAPAXES\n0 1000 0 0 1000 0 /\nGRIDUNIT\n'METRES' /\n"
        )
        for key, values in [
            ("COORD", coord),
            ("ZCORN", zcorn),
            ("ACTNUM", active.astype(int)),
            *props.items(),
        ]:
            f.write("\n" + key + "\n")
            a = values.ravel()
            f.writelines(
                " ".join(format(v, ".17g") for v in a[i : i + 6]) + "\n"
                for i in range(0, a.size, 6)
            )
            f.write("/\n")


def read_horizon(path, unit="m", positive_down=True):
    path = Path(path)
    lines = path.read_text(encoding="utf-8-sig").splitlines()
    header = next(
        (i for i, l in enumerate(lines) if l.startswith("@") and "GRID" in l.upper()),
        None,
    )
    if header is not None:
        width = int(lines[header + 1].split(",")[0])
        null = float(lines[header + 1].split(",")[1])
        nr, nc, x0, x1, y0, y1 = map(float, lines[header + 2].split(","))
        nr, nc = int(nr), int(nc)
        if any(abs(float(v)) > 1e-10 for v in lines[header + 3].split(",")):
            raise ValueError("Rotated ZMAP headers are unsupported")
        end = next(i for i in range(header + 1, len(lines)) if lines[i].strip() == "@")
        values = [
            float(line[i : i + width])
            for line in lines[end + 1 :]
            if line.strip()
            for i in range(0, len(line), width)
            if line[i : i + width].strip()
        ]
        z = np.asarray(values).reshape(nc, nr).T[::-1].copy()
        z[np.isclose(z, null, rtol=1e-6, atol=0)] = np.nan
        x, y = np.meshgrid(np.linspace(x0, x1, nc), np.linspace(y0, y1, nr))
        shape = z.shape
    else:
        a = np.loadtxt(
            path, delimiter="," if path.suffix.lower() == ".csv" else None, ndmin=2
        )
        if a.shape[1] != 3 or not np.isfinite(a).all():
            raise ValueError(
                "XYZ/CSV horizons need three numeric columns: X Y depth, with no header"
            )
        x, y, z = a.T
        shape = None
        if len(np.unique(a[:, :2], axis=0)) != len(a):
            raise ValueError("Horizon has duplicate XY nodes; clean the input first")
        if len(a) < 3 or np.linalg.matrix_rank(a[:, :2] - a[0, :2]) < 2:
            raise ValueError("XYZ horizons need at least three non-collinear XY nodes")
    scale = unit_scale(unit)
    return {
        "x": x * scale,
        "y": y * scale,
        "z": z * scale * (1 if positive_down else -1),
        "shape": shape,
        "path": str(path),
        "unit": "m",
    }


def sample_horizon(horizon, xy):
    x, y, z = (horizon[k] for k in ("x", "y", "z"))
    if horizon["shape"]:
        result = RegularGridInterpolator(
            (y[:, 0], x[0, :]), z, bounds_error=False, fill_value=np.nan
        )(xy[..., ::-1])
    else:
        result = LinearNDInterpolator(np.column_stack((x, y)), z)(xy)
    missing = int((~np.isfinite(result)).sum())
    if missing:
        raise ValueError(
            f"{Path(horizon['path']).name}: missing depth at {missing} of {result.size} pillars; extend the horizon coverage"
        )
    return result


def fit_depth(nodes, top, base):
    if not np.allclose(nodes[..., :2], nodes[0, ..., :2], rtol=0, atol=1e-6):
        raise ValueError(
            "Depth fitting requires vertical pillars; inclined grids need a lateral deformation model"
        )
    if not np.isfinite(top).all() or not np.isfinite(base).all() or np.any(base <= top):
        raise ValueError("Base must be strictly deeper than top at every pillar")
    source_top, source_base = nodes[0, ..., 2], nodes[-1, ..., 2]
    thickness = source_base - source_top
    if np.any(thickness <= 1e-10):
        raise ValueError(
            "Source grid has collapsed total-thickness pillars; resolve these before fitting"
        )
    if np.any(np.diff(nodes[..., 2], axis=0) < -1e-8):
        raise ValueError("Source grid has inverted layers")
    fraction = (nodes[..., 2] - source_top) / thickness
    result = nodes.copy()
    result[..., 2] = top + fraction * (base - top)
    np.testing.assert_allclose(result[0, ..., 2], top, rtol=0, atol=1e-8)
    np.testing.assert_allclose(result[-1, ..., 2], base, rtol=0, atol=1e-8)
    return result


def prepare_batch(
    rows,
    top_path,
    base_path,
    output,
    *,
    horizon_unit="m",
    positive_down=True,
    progress=None,
):
    """Validate/write a complete batch in a fresh staging folder, then return manifest.

    Nothing is installed in the workflow source folder until the UI handoff.
    """
    output = Path(output).resolve()
    output.mkdir(parents=True, exist_ok=False)
    top_surface = read_horizon(top_path, horizon_unit, positive_down)
    base_surface = read_horizon(base_path, horizon_unit, positive_down)
    records = []
    total_steps = max(1, len(rows) * 5)
    for index, row in enumerate(rows):

        def report(step, message, model_index=index, model_name=Path(row["epc"]).name):
            if progress:
                progress(
                    (model_index * 5 + step) / total_steps,
                    f"Grid {model_index + 1}/{len(rows)} · {model_name}: {message}",
                )

        report(0, "reading HDF geometry and properties")
        nodes, props, active, metadata = read_resqml(row)
        report(1, "sampling top and base horizons")
        top = sample_horizon(top_surface, nodes[0, ..., :2])
        base = sample_horizon(base_surface, nodes[0, ..., :2])
        report(2, "stretching and squeezing layers")
        fitted = fit_depth(nodes, top, base)
        stem = re.sub("[^a-zA-Z0-9_-]", "_", Path(row["epc"]).stem) + "_" + row["uuid"]
        original = output / (stem + "_depositional.GRDECL")
        present = output / (stem + "_present_day.GRDECL")
        report(3, "writing GRDECL outputs in metres")
        write_grdecl(original, nodes, props, active)
        write_grdecl(present, fitted, props, active)
        report(4, "saving preview arrays")
        np.savez_compressed(
            output / (stem + ".npz"),
            original=nodes,
            fitted=fitted,
            active=active,
            **props,
        )
        records.append(
            {
                "title": row["title"],
                "source_epc": row["epc"],
                "source_uuid": row["uuid"],
                "shape": row["shape"],
                "original": str(original),
                "fitted": str(present),
                "arrays": str(output / (stem + ".npz")),
                "k_reversed": metadata["k_reversed"],
                "source_xy_unit": row["crs"]["ProjectedUom"],
                "source_depth_unit": row["crs"]["VerticalUom"],
                "geometry_unit": "m",
                "properties": list(props),
                "thickness_range_m": [
                    float((base - top).min()),
                    float((base - top).max()),
                ],
            }
        )
        report(5, "complete")
    manifest = {
        "models": records,
        "top": {"path": str(top_path), "sha256": digest(top_path)},
        "base": {"path": str(base_path), "sha256": digest(base_path)},
        "horizon_unit": horizon_unit,
        "positive_down": positive_down,
        "output_units": "m",
        "coordinate_assumption": "Source and horizons share a projected map CRS and depth datum; units converted, no reprojection",
        "method": "Vertical fractional-depth fit; facies and scalar properties unchanged",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    return manifest


def install_batch(manifest, source_dir):
    """Install only successful fitted outputs, with no overwrite and rollback."""
    source_dir = Path(source_dir)
    source_dir.mkdir(parents=True, exist_ok=True)
    files = [
        (Path(r["fitted"]), source_dir / Path(r["fitted"]).name)
        for r in manifest["models"]
    ]
    if len({b.name for _, b in files}) != len(files) or any(
        b.exists() for _, b in files
    ):
        raise ValueError(
            "A present-day output already exists in the source folder; choose a new project or remove the earlier output explicitly"
        )
    written = []
    try:
        for src, dst in files:
            with dst.open("xb") as target:
                written.append(dst)
                with src.open("rb") as original:
                    import shutil

                    shutil.copyfileobj(original, target)
    except Exception:
        for p in written:
            p.unlink()
        raise
    return [str(b) for _, b in files]
