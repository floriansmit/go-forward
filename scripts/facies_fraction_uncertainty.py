"""Thickness-weighted facies fractions and ensemble uncertainty on a shared XY grid."""

from __future__ import annotations

import argparse
import csv
import json
from pathlib import Path

import numpy as np
from depth_preprocessing import (
    catalogue,
    default_grid_indices,
    digest,
    fit_depth,
    horizon_depth_order,
    read_horizon,
    read_resqml,
    sample_horizon,
    simulation_number,
)

GROUPS = {
    "lower_shoreface": ("Lower shoreface", [3]),
    "middle_upper_shoreface": ("Middle/Upper shoreface", [4]),
    "fluvial": ("Fluvial", [8]),
    "fluvio_estuarine": ("Fluvio-estuarine (tidal fluvial)", [9]),
}


def thickness_fractions(nodes, facies, active, groups=GROUPS):
    """Mean of four vertical corner thicknesses, rather than a K-cell count.

    Denominator includes the whole geometric interval, including other facies.
    A column with inactive/nonfinite facies in positive-thickness cells is missing.
    Undefined code 0 remains in the denominator and is recorded separately.
    """
    dz = np.diff(nodes[..., 2], axis=0)
    if np.any(dz < -1e-8):
        raise ValueError("Inverted layers cannot be used for thickness fractions")
    thickness = (dz[:, :-1, :-1] + dz[:, 1:, :-1] + dz[:, :-1, 1:] + dz[:, 1:, 1:]) / 4
    if facies.shape != thickness.shape or active.shape != thickness.shape:
        raise ValueError("Facies and active arrays must match the grid dimensions")
    total = thickness.sum(axis=0)
    valid = (total > 0) & ~np.any(
        ((~active) | ~np.isfinite(facies)) & (thickness > 1e-8), axis=0
    )
    fractions = np.stack(
        [
            np.divide(
                np.where(np.isin(facies, codes), thickness, 0).sum(axis=0),
                total,
                out=np.full_like(total, np.nan),
                where=valid,
            )
            for _, codes in groups.values()
        ]
    )
    return fractions, total, thickness


def ensemble_statistics(fractions):
    """Equal weight for each simulation; quantiles are ordinary ascending percentiles."""
    p05, p50, p95 = np.nanpercentile(fractions, [5, 50, 95], axis=0)
    return {
        "mean": np.nanmean(fractions, axis=0),
        "p05": p05,
        "p50": p50,
        "p95": p95,
        "p95_minus_p05": p95 - p05,
        "std": np.nanstd(fractions, axis=0, ddof=0),
    }


def write_csv(path, records):
    with Path(path).open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(records[0]))
        writer.writeheader()
        writer.writerows(records)


def render_maps(output, xy, statistics, count, groups=GROUPS):
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.colors import Normalize
    from matplotlib.ticker import ScalarFormatter

    x, y = xy[..., 0] / 1000, xy[..., 1] / 1000

    def panel(axis, data, title):
        mesh = axis.pcolormesh(
            x,
            y,
            data * 100,
            cmap="viridis",
            norm=Normalize(0, 100),
            shading="flat",
            rasterized=True,
        )
        axis.set_aspect("equal")
        axis.set_title(title, fontsize=11)
        axis.set_xlabel("Easting (km)")
        axis.set_ylabel("Northing (km)")
        axis.xaxis.set_major_formatter(ScalarFormatter(useOffset=False))
        axis.yaxis.set_major_formatter(ScalarFormatter(useOffset=False))
        return mesh

    fig, axes = plt.subplots(2, 2, figsize=(11, 12), layout="constrained")
    for index, (_, (label, codes)) in enumerate(groups.items()):
        mesh = panel(axes.flat[index], statistics["mean"][index], label)
        if not np.any(statistics["mean"][index] > 0):
            axes.flat[index].text(
                0.5,
                0.5,
                f"No exported facies cells\nCodes: {codes}",
                transform=axes.flat[index].transAxes,
                ha="center",
                va="center",
                color="white",
                fontsize=12,
                fontweight="bold",
            )
    fig.colorbar(
        mesh, ax=axes, label="Mean fraction of total thickness (%)", shrink=0.8
    )
    fig.suptitle(
        f"Present-day facies thickness fractions | {count} simulations\nEqual-weight ensemble means; facies codes 3, 4, 8, 9",
        fontsize=14,
    )
    fig.savefig(output / "mean_thickness_fractions.png", dpi=190)
    fig.savefig(output / "mean_thickness_fractions.pdf")
    plt.close(fig)
    metrics = [
        ("p05", "P05"),
        ("p50", "P50 (median)"),
        ("p95", "P95"),
        ("p95_minus_p05", "P95 - P05"),
    ]
    fig, axes = plt.subplots(4, 4, figsize=(17, 20), layout="constrained")
    for index, (_, (label, codes)) in enumerate(groups.items()):
        for column, (key, title) in enumerate(metrics):
            mesh = panel(
                axes[index, column], statistics[key][index], f"{label}\n{title}"
            )
            if not np.any(statistics["mean"][index] > 0):
                axes[index, column].text(
                    0.5,
                    0.5,
                    f"No exported cells\nCodes: {codes}",
                    transform=axes[index, column].transAxes,
                    ha="center",
                    va="center",
                    color="white",
                    fontsize=9,
                    fontweight="bold",
                )
    fig.colorbar(
        mesh,
        ax=axes,
        label="Thickness fraction (%) / percentile spread (percentage points)",
        shrink=0.7,
    )
    fig.suptitle(
        f"Facies thickness-fraction uncertainty | {count} simulations\nP05/P50/P95 are ascending ensemble percentiles; P95-P05 is spread, not a confidence interval",
        fontsize=15,
    )
    fig.savefig(output / "uncertainty_maps.png", dpi=170)
    fig.savefig(output / "uncertainty_maps.pdf")
    plt.close(fig)


def generate(input_folder, output, horizons, expected_k=89, groups=GROUPS):
    output = Path(output).resolve()
    if output.exists():
        raise ValueError(f"Choose a new output folder: {output}")
    rows = []
    for epc in sorted(Path(input_folder).glob("*.epc")):
        rows.extend(catalogue(epc))
    if not rows:
        raise ValueError("No EPC grids found")
    selected = [rows[index] for index in default_grid_indices(rows)]
    excluded = [
        {
            "epc": row["epc"],
            "title": row["title"],
            "shape": row["shape"],
            "reason": f"Expected {expected_k} layers",
        }
        for row in selected
        if row["shape"][0] != expected_k
    ]
    selected = [row for row in selected if row["shape"][0] == expected_k]
    ids = [simulation_number(row) for row in selected]
    if not selected or None in ids or len(ids) != len(set(ids)):
        raise ValueError(
            "A unique simulation number and complete grid are required for every realization"
        )
    selected.sort(key=simulation_number)
    xy = None
    arrays, totals, records = [], [], []
    maximum_shift_difference = 0.0
    top = base = None
    for index, row in enumerate(selected):
        print(
            f"Simulation {simulation_number(row)} ({index + 1}/{len(selected)}): loading and calculating fractions",
            flush=True,
        )
        nodes, properties, active, _ = read_resqml(row)
        facies = properties["FACIES"]
        if xy is None:
            xy = nodes[0, ..., :2].copy()
            top_path, base_path, horizon_stats = horizon_depth_order(horizons, xy=xy)
            top, base = read_horizon(top_path), read_horizon(base_path)
        elif nodes[0, ..., :2].shape != xy.shape or not np.allclose(
            nodes[0, ..., :2], xy, rtol=0, atol=1e-5
        ):
            raise ValueError(
                "Ensemble grids differ in XY; resampling is required before comparing cells"
            )
        original, _, _ = thickness_fractions(nodes, facies, active, groups)
        fitted = fit_depth(nodes, sample_horizon(top, xy), sample_horizon(base, xy))
        fractions, total, cell_thickness = thickness_fractions(
            fitted, facies, active, groups
        )
        maximum_shift_difference = max(
            maximum_shift_difference, float(np.nanmax(abs(fractions - original)))
        )
        arrays.append(fractions)
        totals.append(total)
        counts = {
            str(int(code)): int(
                np.count_nonzero((facies == code) & (cell_thickness > 1e-8))
            )
            for code in np.unique(facies)
        }
        records.append(
            {
                "simulation": simulation_number(row),
                "epc": row["epc"],
                "uuid": row["uuid"],
                "title": row["title"],
                "shape": row["shape"],
                "facies_cell_counts": counts,
                "hdf_reference_fixes": row.get("hdf_reference_fixes", {}),
            }
        )
    fractions = np.stack(arrays)
    totals = np.stack(totals)
    statistics = ensemble_statistics(fractions)
    if (
        np.nanmin(fractions) < -1e-8
        or np.nanmax(fractions) > 1 + 1e-8
        or np.nanmax(np.nansum(fractions, axis=1)) > 1 + 1e-8
    ):
        raise ValueError("Thickness fraction closure failed")
    output.mkdir(parents=True)
    xcenter = (xy[:-1, :-1] + xy[1:, :-1] + xy[:-1, 1:] + xy[1:, 1:]) / 4
    count = np.sum(np.isfinite(fractions[:, 0]), axis=0)
    table = []
    for j, i in np.ndindex(count.shape):
        record = {
            "i": i + 1,
            "j": j + 1,
            "x_m": xcenter[j, i, 0],
            "y_m": xcenter[j, i, 1],
            "n_simulations": int(count[j, i]),
            "mean_total_thickness_m": float(np.mean(totals[:, j, i])),
        }
        for gindex, group in enumerate(groups):
            for metric, values in statistics.items():
                record[f"{group}_{metric}"] = float(values[gindex, j, i])
        table.append(record)
    write_csv(output / "thickness_fraction_statistics.csv", table)
    np.savez_compressed(
        output / "ensemble_fractions.npz",
        fractions=fractions,
        total_thickness_m=totals,
        xy_nodes_m=xy,
        simulation_ids=np.array([r["simulation"] for r in records]),
        groups=np.array(list(groups)),
        **statistics,
    )
    manifest = {
        "simulations": records,
        "excluded": excluded,
        "ensemble_size": len(records),
        "groups": groups,
        "expected_k": expected_k,
        "horizons": [
            {"path": str(p), "sha256": digest(p)} for p in [top_path, base_path]
        ],
        "horizon_depth_statistics": horizon_stats,
        "horizon_units": "m",
        "horizon_positive_down": True,
        "geometry": "present-day depth, fitted between supplied horizons",
        "denominator": "full geometric interval thickness, all facies included",
        "thickness_method": "mean vertical thickness at four cell corners",
        "ensemble_weighting": "equal weight per simulation",
        "percentiles": "ascending P05/P50/P95, numpy linear quantiles",
        "crs": "source projected XY in metres; authority code not inferred",
        "maximum_change_from_depositional_fraction_percentage_points": maximum_shift_difference
        * 100,
        "zero_thickness_or_inactive_columns": "masked per simulation; sample count supplied per cell",
        "facies_zero": "Undefined, retained in denominator",
        "facies_10": "Floodplain/lacustrine, retained in denominator",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    render_maps(output, xy, statistics, len(records), groups)
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--horizons", nargs=2, required=True, type=Path)
    parser.add_argument("--layers", type=int, default=89)
    args = parser.parse_args()
    generate(args.input, args.output, args.horizons, args.layers)


if __name__ == "__main__":
    main()
