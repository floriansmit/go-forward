"""Prepare and inspect regular Badlands stratigraphy for the FDM source workflow."""

import json
import re
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import plotly.graph_objects as go
from depth_preprocessing import fit_depth, sample_horizon, write_grdecl
from grdecl_mesh import load_grid, numeric
from grdecl_utils import tokenize_grdecl


def read_result(path):
    manifest = json.loads(
        path.with_suffix(".badlands.json").read_text(encoding="utf-8")
    )
    grid = load_grid(path)
    keys = [k for k in manifest["properties"] if k != "ACTNUM"]
    raw = tokenize_grdecl(path, set(keys))
    props = {k: numeric(raw[k], grid.active.size).reshape(grid.shape) for k in keys}
    nk, nj, ni = grid.shape
    nodes = np.empty((nk + 1, nj + 1, ni + 1, 3))
    for dk, dj, di in np.ndindex(2, 2, 2):
        nodes[dk : dk + nk, dj : dj + nj, di : di + ni] = grid.corners[
            ..., 4 * dk + 2 * dj + di, :
        ]
    return nodes, grid.active, props, manifest


def seismic_fit(nodes, active, top_surface, base_surface):
    xy = nodes[0, ..., :2]
    top, base = (sample_horizon(h, xy) for h in (top_surface, base_surface))
    if np.any(base <= top):
        raise ValueError("The base must be deeper than the top across the model.")
    original = nodes[-1, ..., 2] - nodes[0, ..., 2]
    if np.any(original < -1e-8):
        raise ValueError("The model contains inverted pillars.")
    supported = original > 1e-10
    usable = (
        supported[:-1, :-1]
        & supported[:-1, 1:]
        & supported[1:, :-1]
        & supported[1:, 1:]
    )
    retained = active & usable
    if not retained.any():
        raise ValueError("No active cells have stratigraphy at all four pillars.")
    fitted = nodes.copy()
    fitted[:, supported] = fit_depth(
        nodes[:, supported], top[supported], base[supported]
    )
    # Keep empty pillars pinched at the top. Cells touching them are inactive.
    fitted[:, ~supported, 2] = top[~supported]
    dz = np.diff(fitted[..., 2], axis=0)
    thickness = (dz[:, :-1, :-1] + dz[:, 1:, :-1] + dz[:, :-1, 1:] + dz[:, 1:, 1:]) / 4
    ratio = (base - top)[supported] / original[supported]
    return (
        fitted,
        retained,
        thickness,
        dict(
            median_factor=float(np.median(ratio)),
            minimum_factor=float(ratio.min()),
            maximum_factor=float(ratio.max()),
            excluded_cells=int(active.sum() - retained.sum()),
        ),
    )


def classify(values, active, rows):
    """First row covers the low tail. Subsequent lower bounds are inclusive."""
    if not rows:
        raise ValueError("Add at least one facies.")
    bounds, codes, definitions = [], [], {}
    for i, row in enumerate(rows):
        code, name, color = (
            row["Code"],
            str(row["Name"] or "").strip(),
            str(row["Colour"]),
        )
        if code is None or not np.isfinite(code) or int(code) != code or code < 1:
            raise ValueError("Use a positive integer code for each facies.")
        if (
            int(code) in codes
            or not name
            or name in [d["name"] for d in definitions.values()]
        ):
            raise ValueError("Give each facies a distinct name and code.")
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", color):
            raise ValueError("Choose a six-digit hex colour for each facies.")
        if i:
            bound = row["From"]
            if (
                bound is None
                or not np.isfinite(bound)
                or (bounds and bound <= bounds[-1])
            ):
                raise ValueError(
                    "Enter increasing lower bounds from the second row onward."
                )
            bounds.append(float(bound))
        codes.append(int(code))
        definitions[str(int(code))] = dict(name=name, color=color)
    facies = np.asarray(codes)[np.searchsorted(bounds, values, side="right")]
    return np.where(active, facies, 0), definitions


def save_result(target, nodes, active, props, manifest):
    side = target.with_suffix(".badlands.json")
    metadata = dict(
        manifest,
        grdecl=target.name,
        properties=["ACTNUM", *props],
        active_cells=int(active.sum()),
    )
    created = []
    with TemporaryDirectory(dir=target.parent) as folder:
        temp = Path(folder) / target.name
        write_grdecl(temp, nodes, props, active)
        try:
            for dest, data in [
                (
                    side,
                    (json.dumps(metadata, indent=2, allow_nan=False) + "\n").encode(),
                ),
                (target, temp.read_bytes()),
            ]:
                with dest.open("xb") as out:
                    created.append(dest)
                    out.write(data)
        except BaseException:
            for dest in created:
                dest.unlink(missing_ok=True)
            raise


def section_figure(grid, values, direction, index, definitions):
    # Display the centre plane between opposite cell faces.
    if direction == "East–west":
        c, v, active = grid.corners[:, index], values[:, index], grid.active[:, index]
        points = (c[..., [0, 1, 5, 4], :] + c[..., [2, 3, 7, 6], :]) / 2
        axis = 0
    else:
        c, v, active = (
            grid.corners[:, :, index],
            values[:, :, index],
            grid.active[:, :, index],
        )
        points = (c[..., [0, 2, 6, 4], :] + c[..., [1, 3, 7, 5], :]) / 2
        axis = 1
    fig = go.Figure()
    for code in np.unique(v[active]):
        polygons = points[(v == code) & active]
        coords = np.pad(
            polygons[:, [0, 1, 2, 3, 0]],
            ((0, 0), (0, 1), (0, 0)),
            constant_values=np.nan,
        )
        d = definitions[str(int(code))]
        fig.add_scatter(
            x=coords[..., axis].ravel(),
            y=coords[..., 2].ravel(),
            mode="lines",
            fill="toself",
            fillcolor=d["color"],
            line=dict(color=d["color"], width=0.6),
            name=d["name"],
            hovertemplate=d["name"] + "<br>Depth %{y:.1f} m<extra></extra>",
        )
    fig.update_xaxes(title_text=("Easting" if axis == 0 else "Northing") + " (m)")
    fig.update_yaxes(title_text="Depth (m)", autorange="reversed")
    return fig
