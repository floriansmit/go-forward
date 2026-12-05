import numpy as np
import pytest
from badlands_map_ops import edit_grid
from badlands_design import bundled_curves, load_reference, composite_curve


def test_offline_curve_library():
    sources = bundled_curves()
    assert len(sources) == 6
    for name, path in sources.items():
        data = load_reference(path)
        assert np.all(np.diff(data[:, 0]) > 0) and data[0, 0] == 0 and data[-1, 0] > 65
        curve, _ = composite_curve(1, 1e6, 0, data, [])
        np.testing.assert_allclose(
            curve[[0, -1], 1], np.interp([1, 0], data[:, 0], data[:, 1])
        )


def test_map_edits_use_project_coordinates_and_preserve_order():
    xs = np.arange(5) * 100 + 500000
    ys = np.arange(5) * 100 + 6200000
    base = np.zeros(25)

    def action(tool, value=0, radius=100, picks=()):
        return dict(
            tool=tool,
            value=value,
            radius=radius,
            points=[[xs[i], ys[j], v] for i, j, v in picks],
        )

    stroke = action("Brush offset", 10, 150, [(1, 1, 0), (3, 1, 0)])
    poly = action("Polygon fill", -5, picks=[(1, 2, 0), (3, 2, 0), (2, 4, 0)])
    grid = edit_grid(base, xs, ys, [stroke, poly]).reshape(5, 5)
    assert grid[1, 2] == 10 and grid[0, 2] == pytest.approx(10 / 3) and grid[3, 2] == -5
    smooth = edit_grid(base, xs, ys, [stroke, poly, action("Smooth")]).reshape(5, 5)
    assert smooth.max() < grid.max() and smooth.min() > grid.min()
    tie = action("Interpolate picks", picks=[(0, 0, 10), (4, 4, 20)])
    interp = edit_grid(base, xs, ys, [tie]).reshape(5, 5)
    np.testing.assert_allclose(
        [interp[0, 0], interp[2, 2], interp[-1, -1]], [10, 15, 20]
    )
    assert np.all(base == 0)
