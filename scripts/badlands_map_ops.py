"""Apply ordered structural map edits to a regular grid in projected metres."""

import numpy as np
from PIL import Image, ImageDraw
from scipy.ndimage import distance_transform_edt, gaussian_filter
from scipy.spatial import cKDTree


def edit_grid(base, xs, ys, edits):
    grid = np.asarray(base, dtype=float).reshape(len(ys), len(xs)).copy()
    dx, dy = xs[1] - xs[0], ys[1] - ys[0]
    for edit in edits:
        tool = edit["tool"]
        amount = float(edit["value"])
        radius = float(edit["radius"])
        if not np.isfinite([amount, radius]).all() or radius <= 0:
            raise ValueError("Enter a finite value and a positive radius.")
        points = np.asarray(edit["points"], dtype=float)
        if points.size:
            if (
                points.ndim != 2
                or points.shape[1] != 3
                or not np.isfinite(points).all()
            ):
                raise ValueError("Map picks require finite XY coordinates and values.")
            if np.any(
                (points[:, 0] < xs[0])
                | (points[:, 0] > xs[-1])
                | (points[:, 1] < ys[0])
                | (points[:, 1] > ys[-1])
            ):
                raise ValueError("Drawing extends outside the map.")
        if tool == "Interpolate picks":
            if not len(points):
                raise ValueError("Place one or more control points.")
            # At coincident picks the latest observation wins.
            _, idx = np.unique(points[::-1, :2], axis=0, return_index=True)
            points = points[::-1][idx]
            tree = cKDTree(points[:, :2])
            for start in range(0, len(ys), 32):
                x, y = np.meshgrid(xs, ys[start : start + 32])
                dist, near = tree.query(
                    np.column_stack((x.ravel(), y.ravel())),
                    k=list(range(1, min(8, len(points)) + 1)),
                )
                weights = (
                    np.maximum(dist[:, :1], 1e-12) / np.maximum(dist, 1e-12)
                ) ** 2
                values = np.sum(weights * points[near, 2], axis=1) / weights.sum(axis=1)
                grid[start : start + len(y)] = values.reshape(x.shape)
            continue
        if tool in ("Brush offset", "Brush set", "Polygon fill"):
            polygon = tool == "Polygon fill"
            if len(points) < (3 if polygon else 1):
                raise ValueError(
                    "Draw a polygon with three vertices or a brush stroke."
                )
            image = Image.new("L", (len(xs), len(ys)))
            painter = ImageDraw.Draw(image)
            pixels = [
                (round((x - xs[0]) / dx), round((y - ys[0]) / dy)) for x, y, _ in points
            ]
            if polygon:
                painter.polygon(pixels, fill=1)
                grid[np.asarray(image, dtype=bool)] = amount
            else:
                painter.point(pixels[0], fill=1)
                painter.line(pixels, fill=1)
                distance = distance_transform_edt(
                    np.asarray(image) == 0, sampling=(dy, dx)
                )
                strength = np.maximum(0, 1 - distance / radius)
                grid += strength * (amount - grid if tool == "Brush set" else amount)
        elif tool == "Smooth":
            grid = gaussian_filter(
                grid, sigma=(radius / dy, radius / dx), mode="nearest"
            )
        elif tool == "Offset":
            grid += amount
        elif tool == "Scale":
            grid *= amount
        elif tool == "Lower bound":
            np.maximum(grid, amount, out=grid)
        elif tool == "Upper bound":
            np.minimum(grid, amount, out=grid)
        else:
            raise ValueError("Unknown map operation.")
        if not np.isfinite(grid).all():
            raise ValueError("Map operation produced non-finite values.")
    return grid.ravel()
