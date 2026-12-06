"""Convert river mixtures and episodic supply to native Badlands inlet rates."""

import itertools
from collections import defaultdict
from math import ceil, isclose, isfinite

SECONDS_PER_YEAR = 31_557_600.0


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
