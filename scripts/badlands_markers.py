"""Age framework and horizon ties for fresh, fixed-interval Badlands strata."""

import numpy as np
import pandas as pd
from badlands_calibration import sample_xy


def marker_ages(rows, oldest, youngest):
    result = {}
    for row in rows:
        name, age = row["marker"], row["age_Ma"]
        if not isinstance(name, str) or not name.strip() or name.strip() in result:
            raise ValueError("Each marker needs a unique name.")
        if not np.isfinite(age) or not youngest <= age <= oldest:
            raise ValueError("Marker ages must lie inside the model period.")
        result[name.strip()] = float(age)
    return result


def correlate(h, axes, ages, picks, oldest, step, datum, snap=False):
    """Sample preserved boundaries from oldest-first, regularly timed strata."""
    xs, ys, order = axes
    count = h["layDepth"].shape[1] - 1
    if count < 1 or step <= 0 or not np.isfinite([step, oldest, datum]).all():
        raise ValueError("Check snapshot layers, start age, layer interval and datum.")
    frame = pd.DataFrame(picks).copy()
    required = ["well", "marker", "x_m", "y_m", "depth_m"]
    if not set(required) <= set(frame.columns):
        raise ValueError("Picks require well, marker, x_m, y_m and depth_m.")
    frame = frame[required].reset_index(drop=True)
    for col in required[2:]:
        frame[col] = pd.to_numeric(frame[col], errors="coerce")
    for col in ["age_Ma", "boundary_Ma", "model_depth_m", "residual_m"]:
        frame[col] = np.nan
    frame["status"] = "Unknown marker"
    for name, group in frame.groupby("marker"):
        if name not in ages:
            continue
        age = ages[name]
        index = (oldest - age) * 1e6 / step
        boundary = int(np.floor(index + 0.5))
        ids = group.index
        frame.loc[ids, "age_Ma"] = age
        if index < -1e-7 or index > count + 1e-7:
            frame.loc[ids, "status"] = "Outside snapshot age range"
            continue
        if not snap and abs(index - boundary) > 1e-7:
            frame.loc[ids, "status"] = "Between recorded boundaries"
            continue
        frame.loc[ids, "boundary_Ma"] = oldest - boundary * step / 1e6
        layer = max(boundary - 1, 0)
        thick = h["layThick"][:, layer][order].reshape(len(ys), len(xs))
        elevation = h["layDepth"][:, layer][order].reshape(thick.shape)
        if boundary:
            elevation += thick
        x, y = group.x_m.to_numpy(), group.y_m.to_numpy()
        valid = np.isfinite(group[required[2:]]).all(axis=1).to_numpy()
        inside = valid & (x >= xs[0]) & (x <= xs[-1]) & (y >= ys[0]) & (y <= ys[-1])
        safe_x = np.where(valid, x, xs[0])
        safe_y = np.where(valid, y, ys[0])
        # Do not bridge eroded or pinched-out corners at a marker pick.
        preserved = (
            sample_xy(xs, ys, (thick > 1e-6).astype(float), safe_x, safe_y) >= 1 - 1e-12
        )
        model = datum - sample_xy(xs, ys, elevation, safe_x, safe_y)
        match = inside & preserved & np.isfinite(model)
        frame.loc[ids, "status"] = np.select(
            [~valid, ~inside, ~preserved, match],
            [
                "Missing coordinate or depth",
                "Outside grid",
                "No preserved layer",
                "Matched",
            ],
            default="Invalid model depth",
        )
        frame.loc[ids[match], "model_depth_m"] = model[match]
        frame.loc[ids[match], "residual_m"] = (
            model[match] - group.depth_m.to_numpy()[match]
        )
    return frame
