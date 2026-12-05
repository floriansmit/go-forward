"""Compare regular Badlands stratigraphy and depth-domain observations."""

import numpy as np
from badlands_fsm import regular_grid


def strat_axes(h):
    if not all(name in h for name in ("coords", "layDepth", "layThick", "layElev")):
        raise ValueError("Select a regular Badlands stratigraphy snapshot.")
    return regular_grid(h["coords"][:])


def sample_xy(xs, ys, field, x, y):
    """Bilinear samples, returning NaN outside the model footprint."""
    x, y = np.broadcast_arrays(np.asarray(x, float), np.asarray(y, float))
    i = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
    j = np.clip(np.searchsorted(ys, y) - 1, 0, len(ys) - 2)
    u, v = (x - xs[i]) / (xs[i + 1] - xs[i]), (y - ys[j]) / (ys[j + 1] - ys[j])
    outside = (x < xs[0]) | (x > xs[-1]) | (y < ys[0]) | (y > ys[-1])
    if field.ndim == 3:
        u, v, outside = u[..., None], v[..., None], outside[..., None]
    value = (1 - v) * ((1 - u) * field[j, i] + u * field[j, i + 1]) + v * (
        (1 - u) * field[j + 1, i] + u * field[j + 1, i + 1]
    )
    return np.where(outside, np.nan, value)


def well_trace(h, axes, x, y, datum, depth, property_name, shallow, responses):
    xs, ys, order = axes
    if not xs[0] <= x <= xs[-1] or not ys[0] <= y <= ys[-1]:
        raise ValueError("The well is outside the model footprint.")
    # Only read the four adjacent columns, even for large snapshots.
    i = np.clip(np.searchsorted(xs, x) - 1, 0, len(xs) - 2)
    j = np.clip(np.searchsorted(ys, y) - 1, 0, len(ys) - 2)
    nodes = order.reshape(len(ys), len(xs))[j : j + 2, i : i + 2]

    def profile(name):
        data = np.stack([h[name][n, :] for n in nodes.flat]).reshape(2, 2, -1)
        return sample_xy(xs[i : i + 2], ys[j : j + 2], data, x, y)

    base = datum - profile("layDepth")
    thickness = profile("layThick")
    top = base - thickness
    if property_name == "Porosity":
        if "layPoro" not in h:
            raise ValueError("This snapshot has no layPoro.")
        values = profile("layPoro")
    else:
        paleo = profile("layElev")
        values = np.select(
            [paleo >= 0, paleo >= -shallow], responses[:2], default=responses[2]
        )
    prediction = np.full(np.shape(depth), np.nan)
    for t, b, val in zip(top, base, values):
        if b > t:
            prediction[(depth >= t) & (depth <= b)] = val
    return prediction
