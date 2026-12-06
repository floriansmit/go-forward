"""Forcing editors for the regular-grid Badlands workflow."""

from pathlib import Path
import math
import os
import xml.etree.ElementTree as ET

import numpy as np
from badlands_supply import sediment_budget, transport_schedule
import csv


def read_numbers(contents, columns):
    """Read comma- or whitespace-separated numbers, optionally with one header."""
    from io import StringIO

    lines = [
        line.strip()
        for line in contents.decode("utf-8-sig").splitlines()
        if line.strip() and not line.lstrip().startswith("#")
    ]
    if not lines:
        raise ValueError("The input file is empty.")
    delim = "," if "," in lines[0] else None
    try:
        float(lines[0].split(delim)[0])
    except ValueError:
        lines = lines[1:]
    data = np.loadtxt(StringIO("\n".join(lines)), delimiter=delim, ndmin=2)
    if data.shape[1] != columns or not data.size or not np.isfinite(data).all():
        raise ValueError(f"Expected {columns} finite numeric columns.")
    return data


BUNDLED_CURVES = {
    "Haq 1987": "Haq87_SealevelCurve.dat",
    "Haq 1987 · long-term": "Haq87_SealevelCurve_Longterm.dat",
    "Haq 2024 hybrid": "Haq2024_Hybrid_SealevelCurve.dat",
    "Haq 2024 hybrid · long-term": "Haq2024_Hybrid_SealevelCurve_Longterm.dat",
    "Miller 2005 / Sahagian": "Miller2005_Sahagian.csv",
    "Miller 2024": "Miller2024_SealevelCurve.dat",
}


def bundled_curves():
    directory = Path(__file__).resolve().parents[1] / "dashboard/data/sea_level"
    return {label: directory / file for label, file in BUNDLED_CURVES.items()}


def load_reference(path):
    if path.suffix == ".dat":
        data = np.loadtxt(path, comments=(">", "#"))
    elif path.name.startswith(("ltHaq", "stHaq")):
        data = np.loadtxt(path).reshape(-1, 2)
    else:
        data = read_numbers(path.read_bytes(), 2)
    # Replicate a single-valued interpolation at vertical digitised steps.
    _, idx = np.unique(data[::-1, 0], return_index=True)
    return data[::-1][idx]


def local_curves():
    root = Path(os.environ.get("ProgramFiles", "C:/Program Files")) / "Beicip"
    result = {}
    files = {
        "Haq long-term": "ltHaq.txt",
        "Haq short-term": "stHaq.txt",
        "Haq 2014 long-term": "ltHaq2014.txt",
        "Haq 2014 short-term": "stHaq2014.txt",
    }
    for plugins in sorted(root.glob("OpenFlowSuite_*/OpenFlow/plugins"), reverse=True):
        for label, name in files.items():
            for path in plugins.glob(
                "fr.ifp.dionisosflow.curve.commons.core*/resources/haq/" + name
            ):
                result.setdefault(label, path)
        for path in plugins.glob("fr.ifp.dionisosflow.eustasy.core*/data/Miller*.txt"):
            result.setdefault("Miller (0–100 Ma) / Sahagian (100–170 Ma)", path)
    return result


def composite_curve(start_ma, duration, offset, reference, cycles):
    end_ma = start_ma - duration / 1e6
    times = [0.0, duration]
    if reference is not None:
        age, elev = reference[np.argsort(reference[:, 0])].T
        if (
            len(age) < 2
            or not np.isfinite(reference).all()
            or np.any(np.diff(age) <= 0)
        ):
            raise ValueError("Curve ages must be finite and unique.")
        if end_ma < age[0] - 1e-10 or start_ma > age[-1] + 1e-10:
            raise ValueError(
                f"Curve covers {age[0]:g}–{age[-1]:g} Ma. Adjust the model ages."
            )
        times.extend((start_ma - age[(age < start_ma) & (age > end_ma)]) * 1e6)
    for row in cycles:
        period = row["period_yr"]
        if not np.isfinite(list(row.values())).all() or period <= 0:
            raise ValueError(
                "Each cycle needs finite parameters and a positive period."
            )
        count = math.ceil(duration / period * 32)
        if count > 100000:
            raise ValueError("Cycle period is too short for this model duration.")
        times.extend(np.linspace(0, duration, count + 1))
    t = np.unique(times)
    base = np.full(t.shape, float(offset))
    if reference is not None:
        base += np.interp(start_ma - t / 1e6, age, elev)
    level = base.copy()
    for row in cycles:
        level += row["amplitude_m"] * np.sin(
            2 * np.pi * t / row["period_yr"] + np.deg2rad(row["phase_deg"])
        )
    return np.column_stack((t, level)), base


def surface(x, y, sw, se, nw, ne):
    u = (x - x.min()) / np.ptp(x)
    v = (y - y.min()) / np.ptp(y)
    return (1 - v) * ((1 - u) * sw + u * se) + v * ((1 - u) * nw + u * ne)


DEFAULT_CLASSES = (
    dict(
        name="Sand",
        grain_mm=0.25,
        erodibility=1e-6,
        thickness_m=5.0,
        density_kg_m3=2650.0,
    ),
    dict(
        name="Mud",
        grain_mm=0.01,
        erodibility=5e-7,
        thickness_m=30.0,
        density_kg_m3=2600.0,
    ),
)


def fields(parent, pairs):
    for name, value in pairs.items():
        ET.SubElement(parent, name).text = str(value)


def add_classes(root, folder, dem, layer_interval, classes, active_m):
    names = [str(c["name"]).strip() for c in classes]
    if len(set(names)) != len(names) or any(not name for name in names):
        raise ValueError("Sediment classes need unique names.")
    if classes:
        if any(
            not isinstance(c["name"], str)
            or not np.isfinite(c.get("grain_mm", 1))
            or c.get("grain_mm", 1) <= 0
            for c in classes
        ):
            raise ValueError("Sediment classes need a name and a positive grain size.")
        rocks = ET.SubElement(root, "erocoeffs")
        fields(
            rocks,
            {
                "rocktype": len(classes),
                "actlay": active_m,
                "laytime": layer_interval,
                "erolayers": len(classes),
            },
        )
        for i, c in enumerate(classes):
            if (
                not np.isfinite(
                    [c["erodibility"], c["thickness_m"], c["density_kg_m3"]]
                ).all()
                or min(c["thickness_m"], c["density_kg_m3"]) <= 0
                or c["erodibility"] < 0
            ):
                raise ValueError(
                    "Each class needs positive thickness and density and non-negative erodibility."
                )
            fields(ET.SubElement(rocks, "rockero"), {"erorock": c["erodibility"]})
            file = f"substratum_{i}.csv"
            np.savetxt(
                folder / file,
                np.tile([c["thickness_m"], i], (len(dem), 1)),
                fmt=["%.12g", "%d"],
            )
            fields(ET.SubElement(rocks, "erolay"), {"laymap": file})
    return names


def add_forcing(root, folder, dem, duration, layer_interval, design):
    """Write the editable design as native Badlands 2.3.1 inputs."""

    curve = np.asarray(design["curve"], dtype=float)
    if (
        curve.ndim != 2
        or curve.shape[1] != 2
        or len(curve) < 2
        or not np.isfinite(curve).all()
        or np.any(np.diff(curve[:, 0]) <= 0)
        or curve[0, 0] != 0
        or curve[-1, 0] != duration
    ):
        raise ValueError(
            "Sea-level forcing must cover the run with increasing years and finite elevations."
        )
    np.savetxt(folder / "sea_level.csv", curve, fmt="%.16g")
    sea = root.find("sea")
    sea.find("position").text = "0"
    fields(sea, {"curve": "sea_level.csv"})
    if design["events"]:
        tectonic = ET.SubElement(root, "tectonic")
        events = sorted(design["events"], key=lambda e: e["start_yr"])
        fields(tectonic, {"events": len(events)})
        last = 0.0
        for n, event in enumerate(events, 1):
            t0, t1 = event["start_yr"], event["end_yr"]
            if not last <= t0 < t1 <= duration:
                raise ValueError(
                    "Subsidence intervals must fall inside the run and cannot overlap."
                )
            last = t1
            rates = np.asarray(event["rate"], dtype=float)
            if rates.shape != (len(dem),) or not np.isfinite(rates).all():
                raise ValueError("Each subsidence map needs one rate per DEM node.")
            file = f"displacement_{n}.csv"
            np.savetxt(folder / file, -rates * (t1 - t0), fmt="%.15g")
            fields(
                ET.SubElement(tectonic, "disp"),
                {"dstart": t0, "dend": t1, "dfile": file},
            )
    classes = design["classes"]
    names = add_classes(
        root, folder, dem, layer_interval, classes, design.get("active_m", 1.0)
    )
    flex = design.get("flexure")
    if flex:
        if not (
            0 < flex["sediment"] < flex["mantle"]
            and flex["te_km"] > 0
            and flex["interval"] > 0
        ):
            raise ValueError(
                "Flexure requires positive plate thickness, update interval and mantle density above sediment density."
            )
        edges = {"Fixed edges": "0Displacement0Slope", "Mirror across edges": "Mirror"}
        fields(
            ET.SubElement(root, "flexure"),
            {
                "ftime": flex["interval"],
                "elasticH": 1000 * flex["te_km"],
                "dsediment": flex["sediment"],
                "dmantle": flex["mantle"],
                "youngMod": 65e9,
                "poisson": 0.25,
                **{"boundary_" + edge: edges[flex["boundary"]] for edge in "WENS"},
            },
        )
    substrate = design.get("substrate")
    if substrate:
        values = np.asarray(substrate["values"], float)
        if values.shape != (len(dem),) or not np.isfinite(values).all():
            raise ValueError("Substrate map must cover every DEM node.")
        if classes:
            if substrate["kind"] != "class" or np.any(
                (values != np.rint(values)) | (values < 0) | (values >= len(classes))
            ):
                raise ValueError("Unknown substrate class in map.")
            np.savetxt(
                folder / "substratum_0.csv",
                np.column_stack((np.full(len(dem), classes[0]["thickness_m"]), values)),
                fmt=["%.12g", "%d"],
            )
        else:
            k = float(root.findtext("sp_law/erodibility")) * values
            if substrate["kind"] != "factor" or np.any(k <= 0):
                raise ValueError("Mapped stream-power erodibility must be positive.")
            np.savetxt(folder / "erodibility.csv", k, fmt="%.15g")
            coeff = ET.SubElement(root, "erocoeff")
            fields(coeff, {"erolayers": 1})
            fields(
                ET.SubElement(coeff, "erolay"),
                {"eromap": "erodibility.csv", "thcst": 1e6},
            )
    sources = transport_schedule(design["sources"], design.get("transport_regime"))
    if sources:
        rivers = ET.SubElement(root, "rivers")
        fields(rivers, {"riverNb": len(sources)})
        for s in sources:
            if classes and s.get("class") not in names:
                raise ValueError("Each sediment source must reference a defined class.")
            i = names.index(s["class"]) if classes else 0
            if not (
                0 <= s["start_yr"] < s["end_yr"] <= duration
                and dem[:, 0].min() <= s["x_m"] <= dem[:, 0].max()
                and dem[:, 1].min() <= s["y_m"] <= dem[:, 1].max()
                and np.isfinite([s["water_m3_yr"], s["load_Mt_yr"]]).all()
                and min(s["water_m3_yr"], s["load_Mt_yr"]) >= 0
            ):
                raise ValueError(
                    "Check sediment source locations, intervals and discharge."
                )
            fields(
                ET.SubElement(rivers, "river"),
                {
                    "rstart": s["start_yr"],
                    "rend": s["end_yr"],
                    "rposX": s["x_m"],
                    "rposY": s["y_m"],
                    "rQw": s["water_m3_yr"],
                    "rQs": s["load_Mt_yr"],
                    "rhoS": classes[i]["density_kg_m3"] if classes else 2650.0,
                    "rck": i,
                },
            )

        budget = sediment_budget(sources, classes, duration, design.get("sequence_bounds", []))
        with (folder / "river_supply_budget.csv").open("w", newline="", encoding="utf-8") as out:
            writer = csv.DictWriter(out, fieldnames=budget[0].keys())
            writer.writeheader()
            writer.writerows(budget)

    def ordered_periods(rows, label):
        last = 0.0
        for row in sorted(rows, key=lambda r: r["start_yr"]):
            if not (row["start_yr"] == last < row["end_yr"] <= duration):
                raise ValueError(
                    f"{label} intervals must span the run without gaps or overlaps."
                )
            last = row["end_yr"]
            yield row
        if last != duration:
            raise ValueError(f"{label} intervals must cover the entire run.")

    if design.get("rainfall"):
        rain = root.find("precipitation")
        rain.clear()
        fields(rain, {"climates": len(design["rainfall"])})
        for row in ordered_periods(design["rainfall"], "Rainfall"):
            if not np.isfinite(row["rain_m_yr"]) or row["rain_m_yr"] < 0:
                raise ValueError("Rainfall rates must be finite and non-negative.")
            fields(
                ET.SubElement(rain, "rain"),
                {
                    "rstart": row["start_yr"],
                    "rend": row["end_yr"],
                    "rval": row["rain_m_yr"],
                },
            )
    waves = design.get("waves")
    if waves:
        step = waves["interval"]
        if not 0 < step <= float(root.findtext("time/display")):
            raise ValueError(
                "Wave interval must be positive and at most the output interval."
            )
        if min(np.ptp(dem[:, 0]), np.ptp(dem[:, 1])) / waves["spacing"] < 2:
            raise ValueError("Wave grid needs at least three nodes on each axis.")
        periods = {}
        for climate in waves["events"]:
            interval = (climate["start_yr"], climate["end_yr"])
            periods.setdefault(interval, []).append(climate)
        # Badlands limits the wave interval to maxdt; write the effective cadence.
        step = min(step, float(root.findtext("time/maxdt")))
        root.find("time/maxdt").text = str(step)
        root.find("time/mindt").text = str(min(step, float(root.findtext("time/mindt"))))
        fields(
            ET.SubElement(root, "waveglobal"),
            {
                "wmodel": 0,
                "twave": step,
                "wres": waves["spacing"],
                "wbase": waves["base_m"],
                "d50": waves["d50_mm"] / 1000,
                "events": len(periods),
            },
        )
        intervals = [dict(start_yr=a, end_yr=b) for a, b in periods]
        for row in ordered_periods(intervals, "Wave"):
            t0, t1 = row["start_yr"], row["end_yr"]
            climates = periods[t0, t1]
            if (t1 - t0) % step:
                raise ValueError("Wave interval durations must be whole wave steps.")
            activity = [c.get("activity_pct", 100.0) for c in climates]
            if (
                not np.isfinite(activity).all()
                or min(activity) <= 0
                or sum(activity) > 100 + 1e-10
            ):
                raise ValueError(
                    "Wave climate activity must be positive and total at most 100% per interval."
                )
            event = ET.SubElement(root, "wave")
            fields(event, {"start": t0, "end": t1, "climNb": len(climates)})
            used = 0.0
            for c, pct in zip(climates, activity):
                if (
                    not np.isfinite(c["height_m"])
                    or c["height_m"] <= 0
                    or not 0 <= c["direction_deg"] <= 360
                ):
                    raise ValueError(
                        "Wave heights must be positive and directions between 0 and 360 degrees."
                    )
                fraction = min(pct / 100.0, 1.0 - used)
                fields(
                    ET.SubElement(event, "climate"),
                    {"perc": fraction, "hs": c["height_m"], "dir": c["direction_deg"]},
                )
                used += fraction
