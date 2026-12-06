"""True corner-point surface meshes, independent of dashboard sampling.

Corners retain their cell identity: inclined pillars and fault-side depths are
not averaged. Only coincident faces between two visible cells are culled.
"""

from dataclasses import dataclass
from pathlib import Path

import numpy as np
from grdecl_utils import tokenize_grdecl


@dataclass
class Grid:
    corners: np.ndarray  # K,J,I,corner,XYZ; depth positive downward
    active: np.ndarray
    unit: str

    @property
    def shape(self):
        return self.active.shape


def numeric(tokens, count):
    values = []
    for token in tokens:
        repeat, value = token.split("*", 1) if "*" in token else ("1", token)
        if not value:
            raise ValueError(
                "Defaulted numeric values are unsupported in the grid viewer"
            )
        n = int(repeat)
        if n < 0 or len(values) + n > count:
            raise ValueError(f"Expected {count} values")
        values.extend([float(value.replace("D", "E").replace("d", "e"))] * n)
    if len(values) != count:
        raise ValueError(f"Expected {count} values, found {len(values)}")
    return np.asarray(values)


def load_grid(path):
    data = tokenize_grdecl(
        Path(path),
        {"SPECGRID", "COORD", "ZCORN", "MAPAXES", "ACTNUM", "GRIDUNIT", "MAPUNITS"},
        allow_missing=True,
    )
    if not {"SPECGRID", "COORD", "ZCORN"}.issubset(data):
        raise ValueError("Grid viewer requires inline SPECGRID, COORD and ZCORN")
    ni, nj, nk = map(int, data["SPECGRID"][:3])
    if min(ni, nj, nk) <= 0:
        raise ValueError("Grid dimensions must be positive")
    coord = numeric(data["COORD"], (ni + 1) * (nj + 1) * 6).reshape(nj + 1, ni + 1, 6)
    z = numeric(data["ZCORN"], ni * nj * nk * 8).reshape(2 * nk, 2 * nj, 2 * ni)
    corners = np.empty((nk, nj, ni, 8, 3))
    for dk in range(2):
        for dj in range(2):
            for di in range(2):
                pillar = coord[dj : nj + dj, di : ni + di]
                depth = z[dk::2, dj::2, di::2]
                dz = pillar[..., 5] - pillar[..., 2]
                inclined = np.any(
                    abs(pillar[..., 3:5] - pillar[..., :2]) > 1e-10, axis=-1
                )
                if np.any((abs(dz) < 1e-12) & inclined):
                    raise ValueError("Inclined pillar has zero depth extent")
                fraction = np.divide(
                    depth - pillar[..., 2],
                    dz,
                    out=np.zeros_like(depth),
                    where=abs(dz) > 1e-12,
                )
                target = corners[..., 4 * dk + 2 * dj + di, :]
                target[..., :2] = pillar[..., :2] + fraction[..., None] * (
                    pillar[..., 3:5] - pillar[..., :2]
                )
                target[..., 2] = depth
    unit = data.get("GRIDUNIT", ["METRES"])[0].strip("'\"").upper()
    if unit not in ("METRES", "METERS", "FEET", "FT", "M"):
        raise ValueError(f"Unsupported grid unit: {unit}")
    if "MAPAXES" in data:
        axes = numeric(data["MAPAXES"], 6).reshape(3, 2)
        # Normalize the reference axes, whose length is not necessarily 1000.
        vx, vy = axes[2] - axes[1], axes[0] - axes[1]
        if min(np.linalg.norm(vx), np.linalg.norm(vy)) <= 0:
            raise ValueError("MAPAXES contains a zero-length axis")
        mapunit = data.get("MAPUNITS", [unit])[0].strip("'\"").upper()
        if mapunit not in ("METRES", "METERS", "FEET", "FT", "M"):
            raise ValueError(f"Unsupported map unit: {mapunit}")
        grid_scale = 0.3048 if unit in ("FEET", "FT") else 1.0
        map_scale = 0.3048 if mapunit in ("FEET", "FT") else 1.0
        xy = corners[..., :2].copy()
        corners[..., :2] = (
            axes[1] * map_scale / grid_scale
            + xy[..., 0, None] * vx / np.linalg.norm(vx)
            + xy[..., 1, None] * vy / np.linalg.norm(vy)
        )
    if not np.isfinite(corners).all():
        raise ValueError("Grid contains nonfinite corners")
    active = (
        numeric(data["ACTNUM"], ni * nj * nk)
        if "ACTNUM" in data
        else np.ones(ni * nj * nk)
    )
    if not np.isin(active, [0, 1]).all():
        raise ValueError("ACTNUM must contain only zero or one")
    return Grid(
        corners,
        active.reshape(nk, nj, ni).astype(bool),
        "ft" if unit in ("FEET", "FT") else "m",
    )


def load_property(path, keyword, shape):
    n = int(np.prod(shape))
    if keyword in ("CellIndex", "I", "J", "K"):
        k, j, i = np.indices(shape)
        return {
            "CellIndex": np.arange(n).reshape(shape),
            "I": i + 1,
            "J": j + 1,
            "K": k + 1,
        }[keyword]
    data = tokenize_grdecl(Path(path), {keyword}, allow_missing=True)
    return numeric(data[keyword], n).reshape(shape) if keyword in data else None


FACES = np.array(
    [[0, 1, 3, 2], [4, 5, 7, 6], [0, 1, 5, 4], [2, 3, 7, 6], [0, 2, 6, 4], [1, 3, 7, 5]]
)


def surface_mesh(grid, values, visible=None, top_only=False):
    """Return exposed quads and original cell IDs; never sample the grid."""
    keep = grid.active & np.isfinite(values)
    if visible is not None:
        keep &= visible
    quads, ids = [], []
    cellids = np.arange(keep.size).reshape(keep.shape)
    for side, (axis, direction) in enumerate(
        [(0, -1), (0, 1), (1, -1), (1, 1), (2, -1), (2, 1)]
    ):
        if top_only and side != 0:
            continue
        neighbour = np.roll(keep, -direction, axis=axis)
        edge = [slice(None)] * 3
        edge[axis] = 0 if direction == -1 else -1
        neighbour[tuple(edge)] = False
        own = grid.corners[..., FACES[side], :]
        other = np.roll(grid.corners[..., FACES[side ^ 1], :], -direction, axis=axis)
        shared = np.all(np.isclose(own, other, rtol=0, atol=1e-7), axis=(-2, -1))
        exposed = keep & ~(neighbour & shared)
        quads.append(own[exposed])
        ids.append(cellids[exposed])
    return np.concatenate(quads), np.concatenate(ids), int(keep.sum())


def mesh_figure(
    grid,
    values,
    *,
    visible=None,
    palette=None,
    labels=None,
    limits=None,
    colorscale="Viridis",
    logarithmic=False,
    exaggeration=20.0,
    top_only=False,
    revision="grid",
    title="Grid cells",
    section_axis=None,
):
    import plotly.graph_objects as go

    quads, ids, count = surface_mesh(grid, values, visible, top_only)
    fig = go.Figure()
    if not len(ids):
        return fig, count, 0
    vertices = quads.reshape(-1, 3).copy()
    vertices[:, 2] *= -1  # dashboard convention: elevation Z, depth=-Z
    face_values = values.ravel()[ids]
    k, j, i = np.unravel_index(ids, grid.shape)
    custom = np.repeat(
        np.column_stack((i + 1, j + 1, k + 1, ids, face_values)), 4, axis=0
    )
    base = np.arange(len(ids), dtype=np.int32) * 4
    kwargs = {
        "x": vertices[:, 0],
        "y": vertices[:, 1],
        "z": vertices[:, 2],
        "i": np.column_stack((base, base)).ravel(),
        "j": np.column_stack((base + 1, base + 2)).ravel(),
        "k": np.column_stack((base + 2, base + 3)).ravel(),
        "customdata": custom,
        "flatshading": True,
        "name": title,
        "showlegend": False,
        "hovertemplate": "I,J,K: %{customdata[0]:.0f}, %{customdata[1]:.0f}, %{customdata[2]:.0f}<br>CellIndex: %{customdata[3]:.0f}<br>Value: %{customdata[4]:.6g}<br>Z: %{z:.2f}<extra></extra>",
        "lighting": {
            "ambient": 0.75,
            "diffuse": 0.65,
            "specular": 0.05,
            "roughness": 0.9,
        },
    }
    if palette is not None:
        kwargs["facecolor"] = np.repeat(
            [palette[round(v)] for v in face_values], 2
        ).tolist()
    else:
        display = (
            np.log10(np.maximum(face_values, 1e-12)) if logarithmic else face_values
        )
        lo, hi = limits or (float(display.min()), float(display.max()))
        if lo == hi:
            lo, hi = lo - 0.5, hi + 0.5
        kwargs.update(
            intensity=np.repeat(display, 2),
            intensitymode="cell",
            colorscale=colorscale,
            cmin=lo,
            cmax=hi,
            colorbar={"title": title + (" (log10)" if logarithmic else "")},
        )
    fig.add_trace(go.Mesh3d(**kwargs))
    if palette is not None:
        for code in sorted(set(np.rint(face_values).astype(int))):
            fig.add_trace(
                go.Scatter3d(
                    x=[None],
                    y=[None],
                    z=[None],
                    mode="markers",
                    marker={"color": palette[code], "size": 8},
                    name=(labels or {}).get(code, str(code)),
                    hoverinfo="skip",
                    showlegend=True,
                )
            )
    span = np.ptp(grid.corners.reshape(-1, 3), axis=0)
    aspect = np.maximum(span, 1e-6) * [1, 1, exaggeration]
    aspect /= max(aspect)
    scene = {
        "aspectmode": "manual",
        "aspectratio": dict(zip(("x", "y", "z"), aspect)),
        "xaxis": {"title": f"X ({grid.unit})"},
        "yaxis": {"title": f"Y ({grid.unit})"},
        "zaxis": {"title": f"Z ({grid.unit}; depth = −Z)"},
        "camera": {"eye": {"x": 1.1, "y": -1.35, "z": 0.7}},
        "uirevision": revision,
    }
    if section_axis in ("I", "J"):
        # An I section spans J and K; look along its horizontal normal,
        # including when the grid is rotated in map coordinates.
        c = grid.corners.mean(axis=-2)
        if section_axis == "I":
            tangent = (c[:, -1] - c[:, 0]).mean(axis=(0, 1))
            if grid.shape[1] == 1:
                tangent = (grid.corners[..., 2, :] - grid.corners[..., 0, :]).mean(
                    axis=(0, 1, 2)
                )
        else:
            tangent = (c[:, :, -1] - c[:, :, 0]).mean(axis=(0, 1))
            if grid.shape[2] == 1:
                tangent = (grid.corners[..., 1, :] - grid.corners[..., 0, :]).mean(
                    axis=(0, 1, 2)
                )
        normal = np.array([tangent[1], -tangent[0], 0.0])
        normal /= max(np.linalg.norm(normal), 1e-12)
        scene["camera"] = {
            "projection": {"type": "perspective"},
            "eye": dict(zip(("x", "y", "z"), normal * 1.2)),
            "up": {"x": 0, "y": 0, "z": 1},
        }
        # Both map axes collapse onto the same line in a perpendicular section.
        # Keep the dominant horizontal coordinate to avoid overlapping labels.
        scene["xaxis"]["visible"] = bool(abs(tangent[0]) >= abs(tangent[1]))
        scene["yaxis"]["visible"] = not scene["xaxis"]["visible"]
    elif section_axis == "K":
        scene["camera"] = {
            "projection": {"type": "perspective"},
            "eye": {"x": 0, "y": 0, "z": 2.2},
            "up": {"x": 0, "y": 1, "z": 0},
        }
    if top_only:
        scene.update(
            camera={
                "projection": {"type": "orthographic"},
                "eye": {"x": 0, "y": 0, "z": 2.2},
                "up": {"x": 0, "y": 1, "z": 0},
            },
            zaxis={"visible": False},
        )
        scene["aspectratio"]["z"] = 0.001
    fig.update_layout(
        scene=scene,
        height=700,
        margin={"l": 0, "r": 0, "t": 20, "b": 100},
        dragmode="pan" if top_only else "orbit",
        uirevision=revision,
        legend={
            "orientation": "h",
            "y": -0.06,
            "x": 0,
            "itemclick": False,
            "itemdoubleclick": False,
        },
    )
    return fig, count, len(ids)
