"""Convert river mixtures and episodic supply to native Badlands inlet rates."""

import itertools
from collections import defaultdict
from math import ceil, isclose, isfinite

SECONDS_PER_YEAR = 31_557_600.0


PROFILE_NAMES = ("Point", "Triangular wedge", "Gaussian", "Uniform line")


def inlet_footprint(x, y, centre_x, centre_y, profile):
    """Integrate a finite line source over the receiving regular-grid node cells."""
    import numpy as np
    from scipy.special import erf

    if not (x[0] <= centre_x <= x[-1] and y[0] <= centre_y <= y[-1]):
        raise ValueError("Place the inlet centre inside the model domain.")
    if not profile or profile.get("shape") == "Point":
        return [(centre_x, centre_y, 1.0)]
    shape = profile["shape"]
    width = float(profile["width_m"])
    bearing = float(profile["bearing_deg"])
    if (
        shape not in PROFILE_NAMES
        or not isfinite(width)
        or width <= 0
        or not isfinite(bearing)
    ):
        raise ValueError(
            "Choose a profile, a positive full width and a finite line bearing."
        )
    half = width / 2
    angle = np.deg2rad(bearing)
    direction = np.array([np.sin(angle), np.cos(angle)])
    direction[np.abs(direction) < 1e-14] = 0
    cuts = [-half, half]
    for axis, centre, component in zip((x, y), (centre_x, centre_y), direction):
        reach = half * abs(component)
        if centre - reach < axis[0] - 1e-8 or centre + reach > axis[-1] + 1e-8:
            raise ValueError(
                "The inlet line extends outside the domain. Move its centre, rotate it or reduce its width."
            )
        if component:
            crossings = ((axis[:-1] + axis[1:]) / 2 - centre) / component
            cuts.extend(crossings[(crossings > -half) & (crossings < half)])
    edges = np.unique(cuts)
    # A diagonal through a grid corner can produce two round-off-equivalent crossings.
    keep = (edges[1:-1] < half - width * 1e-13) & (np.diff(edges)[:-1] > width * 1e-13)
    edges = np.r_[-half, edges[1:-1][keep], half]
    u = edges / half
    if shape == "Triangular wedge":
        cumulative = np.where(u <= 0, (1 + u) ** 2 / 2, 1 - (1 - u) ** 2 / 2)
    elif shape == "Gaussian":
        sigma = float(profile["sigma_pct"]) / 100 * width
        if not isfinite(sigma) or sigma <= 0:
            raise ValueError(
                "Gaussian spread must be a positive percentage of the full width."
            )
        cumulative = erf(edges / (np.sqrt(2) * sigma))
    else:
        cumulative = u
    weights = np.diff(cumulative)
    weights /= weights.sum()
    # Each interval lies inside one node's footprint. Midpoints also keep an
    # interior line inside the active area when it runs near a domain edge.
    offset = (edges[:-1] + edges[1:]) / 2
    return [
        (
            float(centre_x + t * direction[0]),
            float(centre_y + t * direction[1]),
            float(w),
        )
        for t, w in zip(offset, weights)
        if w > 0
    ]


def mixed_sources(entries, classes):
    """Split total mass by class. Allocate the river water only once."""
    names = [c["name"] for c in classes]
    if len(set(names)) != len(names):
        raise ValueError("Give each sediment class a unique name.")
    sources = []
    for entry in entries:
        water, load = float(entry["water_m3_s"]), float(entry["load_Mt_yr"])
        if not all(isfinite(v) and v >= 0 for v in (water, load)):
            raise ValueError(
                "Mean water discharge and sediment load must be finite and non-negative."
            )
        shares = [float(entry[f"{n} (%)"]) / 100 for n in names] if names else [1.0]
        if not all(isfinite(v) and v >= 0 for v in shares) or not isclose(
            sum(shares), 1.0, abs_tol=1e-8
        ):
            raise ValueError(
                "The sediment mass percentages for each river must add to 100%."
            )
        for i, share in enumerate(shares):
            if share:
                row = {
                    k: entry[k] for k in ("inlet", "start_yr", "end_yr", "x_m", "y_m")
                }
                row.update(
                    water_m3_yr=water * SECONDS_PER_YEAR * share,
                    load_Mt_yr=load * share,
                )
                if names:
                    row["class"] = names[i]
                sources.append(row)
    return sources


def transport_schedule(sources, regime=None):
    """Each complete or truncated cycle retains its specified water and mass."""
    if not regime:
        return sources
    period, duty, water, load = (
        float(regime[k])
        for k in ("period_yr", "event_fraction", "water_fraction", "load_fraction")
    )
    if not (
        isfinite(period)
        and period > 0
        and 0 < duty < 1
        and 0 <= water <= 1
        and 0 <= load <= 1
    ):
        raise ValueError("Check the flood-cycle duration and fractions.")
    rows = []
    for source in sources:
        class_load = regime.get("class_load_fractions", {}).get(
            source.get("class"), load
        )
        if not 0 <= class_load <= 1:
            raise ValueError(
                "The flood share of each sediment class must be between 0 and 100%."
            )
        start, end = float(source["start_yr"]), float(source["end_yr"])
        if not (isfinite(start) and isfinite(end) and start < end):
            raise ValueError("Each river needs a finite start and a later end.")
        for cycle in range(ceil((end - start) / period)):
            a = start + cycle * period
            b = min(end, start + (cycle + 1) * period)
            mid = a + (b - a) * duty
            if not a < mid < b:
                raise ValueError(
                    "The flood cycle is too short for the selected river ages."
                )
            for lo, hi, w, s, phase in (
                (a, mid, water, class_load, "Flood"),
                (mid, b, 1 - water, 1 - class_load, "Background"),
            ):
                scale = (b - a) / (hi - lo)
                rows.append(
                    dict(
                        source,
                        start_yr=lo,
                        end_yr=hi,
                        water_m3_yr=source["water_m3_yr"] * w * scale,
                        load_Mt_yr=source["load_Mt_yr"] * s * scale,
                        phase=phase,
                    )
                )
    return rows


def sediment_budget(schedule, classes, duration, markers):
    """Integrate prescribed input on the overlap with each dated interval."""
    density = {c["name"]: float(c["density_kg_m3"]) for c in classes}
    edges = {0.0: "Base", float(duration): "Top"}
    for year, label in markers:
        if 0 <= year <= duration:
            edges[year] = label
    bounds = sorted(edges)
    totals = defaultdict(lambda: [0.0, 0.0, 0.0])
    for row in schedule:
        name = row.get("class", "Bulk")
        if classes and name not in density:
            raise ValueError("Choose a defined sediment class for each river inlet.")
        rho = density[name] if classes else 2650.0
        if not isfinite(rho) or rho <= 0:
            raise ValueError("Sediment density must be positive.")
        for a, b in itertools.pairwise(bounds):
            years = min(b, row["end_yr"]) - max(a, row["start_yr"])
            if years <= 0:
                continue
            mass = years * row["load_Mt_yr"]
            t = totals[
                (a, b, row.get("inlet", "River"), name, row.get("phase", "Steady"))
            ]
            t[0] += mass
            t[1] += mass / rho  # Mt to solid km³
            t[2] += years * row["water_m3_yr"]
    return [
        {
            "interval": f"{edges[a]} → {edges[b]}",
            "start_yr": a,
            "end_yr": b,
            "inlet": inlet,
            "sediment": name,
            "phase": phase,
            "mass_Mt": m,
            "solid_km3": v,
            "water_m3": w,
        }
        for (a, b, inlet, name, phase), (m, v, w) in totals.items()
    ]
