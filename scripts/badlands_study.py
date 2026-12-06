"""Design, execute and score project-local Badlands sensitivity studies."""

from __future__ import annotations

from concurrent.futures import FIRST_COMPLETED, ThreadPoolExecutor, wait
import json
import shutil
import sys
import uuid
import xml.etree.ElementTree as ET
from datetime import UTC, datetime
from itertools import combinations
from pathlib import Path

import h5py
import numpy as np
import pandas as pd
from badlands_calibration import sample_xy, strat_axes
from badlands_fsm import export_grdecl, stratal_files
from badlands_runtime import ensure_managed_runtime
from run_badlands_fsm import read_status, run_model, write_status
from scipy.stats import qmc

# Labels, XML paths and the physical change applied to the baseline.
FACTORS = {
    "rain": (
        "Rainfall",
        "precipitation/rain/rval",
        "Scales rainfall in each climate interval.",
    ),
    "river": (
        "River water discharge",
        "rivers/river/rQw",
        "Changes water entering through river inlets.",
    ),
    "sediment": (
        "River sediment supply",
        "rivers/river/rQs",
        "Scales sediment delivery and, for distributed-supply runs, its budget and increments.",
    ),
    "land": (
        "Land diffusion",
        "creep/caerial",
        "Higher values spread sediment more quickly over land.",
    ),
    "marine": (
        "Marine diffusion",
        "creep/cmarine",
        "Higher values spread sediment more quickly underwater.",
    ),
    "wave": (
        "Wave height",
        "wave/climate/hs",
        "Changes significant wave height in all wave climates.",
    ),
    "displacement": (
        "Vertical displacement",
        "tectonic/disp/dfile",
        "Scales the signed vertical motion in every displacement stage.",
    ),
    "sea": (
        "Sea-level amplitude",
        "sea/curve",
        "Scales excursions from the initial sea level, preserving their timing.",
    ),
}
RESPONSES = {
    "thickness_m": "Mean preserved thickness (m)",
    "shallow_pct": "Deposits formed in 0–10 m water (%)",
    "fines_pct": "Silt, clay and mud in classified deposits (%)",
    "thickness_rmse_m": "Observed thickness RMSE (m)",
    "marker_rmse_m": "Marker height above base RMSE (m)",
}
SCREEN = "One factor at a time"
SAMPLE = "Latin hypercube"


def input_path(folder, value):
    path = (folder / value).resolve()
    if Path(value).is_absolute() or not path.is_relative_to(folder.resolve()):
        raise ValueError(f"Study inputs must be inside the baseline folder: {value}")
    return path


def available_factors(folder):
    root = ET.parse(folder / "model.xml")
    available = []
    for key, (_, tag, _) in FACTORS.items():
        values = [n.text for n in root.findall(tag)]
        if key == "displacement":
            tables = [np.loadtxt(input_path(folder, v), ndmin=2) for v in set(values)]
            usable = (
                tables
                and all(t.shape[1] == 1 for t in tables)
                and any(t.any() for t in tables)
            )
        elif key == "sea":
            usable = (
                values
                and np.ptp(np.loadtxt(input_path(folder, values[0]), ndmin=2)[:, 1]) > 0
            )
        else:
            usable = any(float(v) != 0 for v in values)
        if usable:
            available.append(key)
    return available


def design(ranges, method, size, seed):
    if not ranges or any(
        k not in FACTORS or not (0 <= lo < 1 < hi < np.inf)
        for k, (lo, hi) in ranges.items()
    ):
        raise ValueError("Choose at least one factor with a range spanning 100%.")
    ref = dict.fromkeys(ranges, 1.0)
    rows = [{"case": "reference", **ref}]
    if method == SCREEN:
        for key, bounds in ranges.items():
            for side, value in zip(("low", "high"), bounds, strict=True):
                rows.append({"case": f"{key}_{side}", **ref, key: value})
    elif method == SAMPLE and 2 <= size <= 256:
        bounds = np.asarray(list(ranges.values()))
        unit = qmc.LatinHypercube(len(ranges), seed=seed).random(size)
        for i, point in enumerate(qmc.scale(unit, bounds[:, 0], bounds[:, 1]), 1):
            rows.append(
                {"case": f"sample_{i:03}", **dict(zip(ranges, point, strict=True))}
            )
    else:
        raise ValueError("Choose a supported design and 2–256 random samples.")
    return rows


def copy_inputs(source, target, *, include_geology=True):
    xml = ET.parse(source / "model.xml")
    if (
        xml.findtext("outfolder", "output") != "output"
        or xml.find("restart") is not None
    ):
        raise ValueError(
            "Select a prepared run from time zero with a local 'output' folder."
        )
    paths = {source / n for n in ("model.xml", "settings.json", "run_model.py")}
    if (source / "export_settings.json").is_file():
        paths.add(source / "export_settings.json")
    # Include run-local hooks and custom data used by the Stenlille solver.
    for pattern in ("*.py", "*.csv", "*.npz"):
        paths.update(source.glob(pattern))
    for node in xml.iter():
        value = (node.text or "").strip()
        if value and (node.tag.endswith(("file", "map")) or node.tag == "curve"):
            paths.add(input_path(source, value))
    if include_geology and (source / "geology").is_dir():
        paths.update(p for p in (source / "geology").rglob("*") if p.is_file())
    target.mkdir()
    for path in paths:
        dst = target / path.relative_to(source)
        dst.parent.mkdir(exist_ok=True, parents=True)
        shutil.copyfile(path, dst)


def create_study(
    parent, source, ranges, method, size, seed, runtime, allow_setup, observations=None, *, workers=1
):
    if type(workers) is not int or not 1 <= workers <= 64:
        raise ValueError("Choose between 1 and 64 simultaneous cases.")
    rows = design(ranges, method, size, seed)
    if set(ranges) - set(available_factors(source)):
        raise ValueError("One or more selected factors are inactive in this baseline.")
    parent.mkdir(parents=True, exist_ok=True)
    label = datetime.now(UTC).strftime("%Y%m%d_%H%M%S") + "_" + uuid.uuid4().hex[:6]
    temp = parent / ("." + label)
    temp.mkdir()
    try:
        copy_inputs(source, temp / "baseline")
        if observations is not None:
            obs = clean_observations(observations)
            xml = ET.parse(source / "model.xml")
            dem = np.loadtxt(
                input_path(source, xml.findtext("grid/demfile")), usecols=(0, 1)
            )
            for idx, col in enumerate(("x_m", "y_m")):
                if not obs[col].between(dem[:, idx].min(), dem[:, idx].max()).all():
                    raise ValueError(
                        "Observation outside model domain. Use local model coordinates in metres."
                    )
            years = obs.elapsed_years.dropna()
            duration = float(xml.findtext("time/end")) - float(
                xml.findtext("time/start")
            )
            step = float(xml.findtext("strata/laytime"))
            if not years.between(0, duration).all() or not np.allclose(
                years, np.rint(years / step) * step, atol=1e-6, rtol=0
            ):
                raise ValueError(
                    "Marker times must be saved layer boundaries within the model duration."
                )
            obs.to_csv(temp / "observations.csv", index=False)
        plan = {
            "source": str(source.resolve()),
            "method": method,
            "workers": workers,
            "ranges": ranges,
            "seed": seed,
            "cases": rows,
            "runtime": runtime,
            "allow_setup": allow_setup,
        }
        (temp / "design.json").write_text(json.dumps(plan, indent=2), encoding="utf-8")
        temp.rename(parent / label)
    except Exception:
        shutil.rmtree(temp, ignore_errors=True)
        raise
    return parent / label


def prepare_case(study, case, run):
    shutil.copytree(study / "baseline", run)
    tree = ET.parse(run / "model.xml")
    for key, multiplier in case.items():
        if key == "case" or multiplier == 1:
            continue
        nodes = tree.findall(FACTORS[key][1])
        if key in {"sea", "displacement"}:
            for name in {n.text for n in nodes}:
                path = input_path(run, name)
                a = np.loadtxt(path, ndmin=2)
                if key == "sea":
                    a[:, 1] = a[0, 1] + multiplier * (a[:, 1] - a[0, 1])
                else:
                    a *= multiplier
                np.savetxt(path, a, fmt="%.16g")
        else:
            for node in nodes:
                node.text = str(float(node.text) * multiplier)
            if key == "sediment" and (run / "distributed.py").exists():
                path = run / "supply.npz"
                with np.load(path) as archive:
                    values = dict(archive)
                if multiplier == 0:
                    raise ValueError(
                        "Distributed sediment budgets require a positive multiplier."
                    )
                for field in ("budget", "inc"):
                    values[field] = values[field] * multiplier
                np.savez(path, **values)
    tree.write(run / "model.xml", encoding="utf-8", xml_declaration=True)
    budget_file = run / "river_supply_budget.csv"
    if budget_file.exists() and (
        case.get("river", 1) != 1 or case.get("sediment", 1) != 1
    ):
        budget = pd.read_csv(budget_file)
        budget["water_m3"] *= case.get("river", 1)
        budget[["mass_Mt", "solid_km3"]] *= case.get("sediment", 1)
        budget.to_csv(budget_file, index=False)
    (run / "study_factors.json").write_text(
        json.dumps(case, indent=2), encoding="utf-8"
    )


def clean_observations(data):
    cols = ["x_m", "y_m", "observed_m"]
    if not set(cols) <= set(data):
        raise ValueError("Observation CSV needs x_m, y_m and observed_m.")
    frame = data[cols].apply(pd.to_numeric, errors="raise").copy()
    frame["elapsed_years"] = (
        pd.to_numeric(data["elapsed_years"]) if "elapsed_years" in data else np.nan
    )
    if (
        frame.empty
        or not np.isfinite(frame[cols]).all().all()
        or (frame.observed_m < 0).any()
    ):
        raise ValueError(
            "Supply finite coordinates and nonnegative observed thicknesses or marker heights."
        )
    return frame


def score_case(run, observations):
    xml = ET.parse(run / "model.xml")
    start, end, dt, display = (
        float(xml.findtext(tag))
        for tag in ("time/start", "time/end", "strata/laytime", "time/display")
    )
    files = stratal_files(run)
    runtime = json.loads((run / "runtime.json").read_text())
    if (
        not files
        or runtime["end_time_years"] != end
        or int(files[-1].stem.split("time")[-1]) * display < end - start - 1e-6
    ):
        raise ValueError("Final stratigraphy is missing.")
    with h5py.File(files[-1]) as f:
        xs, ys, order = strat_axes(f)
        shape = (len(ys), len(xs), -1)
        thick = f["layThick"][:][order].reshape(shape)
        paleo = f["layElev"][:][order].reshape(shape)
        fraction = None
        if "classDeposits" in f:
            group = f["classDeposits"]
            names = json.loads(group.attrs["classes"])
            fine_ids = {
                i
                for i, c in enumerate(names)
                if any(s in c["name"].lower() for s in ("silt", "mud", "clay"))
            }
            if fine_ids:
                total_class = np.zeros_like(thick, dtype=float)
                fine_class = np.zeros_like(total_class)
                for i in range(len(names)):
                    amount = group[str(i)][:][order].reshape(shape)
                    if not np.isfinite(amount).all() or (amount < -1e-10).any():
                        raise ValueError("Invalid sediment class deposit.")
                    amount = np.maximum(0, amount)
                    total_class += amount
                    if i in fine_ids:
                        fine_class += amount
                fraction = np.divide(
                    fine_class,
                    total_class,
                    out=np.full_like(fine_class, np.nan),
                    where=total_class > 0,
                )
    if (
        not np.isfinite(thick).all()
        or (thick < -1e-6).any()
        or not np.isfinite(paleo).all()
    ):
        raise ValueError("Invalid stratal output.")
    thick = np.maximum(0, thick)
    total = thick.sum(axis=2)

    def cells(a):
        return (a[1:, 1:] + a[:-1, 1:] + a[1:, :-1] + a[:-1, :-1]) / 4

    thickness = cells(total)
    shallow = (cells(paleo) < 0) & (cells(paleo) >= -10)
    result = {
        "thickness_m": float(thickness.mean()),
        "shallow_pct": (
            float(100 * (cells(thick) * shallow).sum() / thickness.sum())
            if thickness.sum()
            else None
        ),
    }
    if fraction is not None:
        supported = cells(np.where(np.isfinite(fraction), thick, 0)).sum()
        if supported > 0:
            result["fines_pct"] = float(
                100 * cells(np.nan_to_num(fraction) * thick).sum() / supported
            )
    if observations is not None:
        for dated, df in observations.groupby(observations.elapsed_years.notna()):
            if dated:
                t = df.elapsed_years.to_numpy()
                layer = np.rint(t / dt).astype(int)
                if (
                    not np.allclose(t, layer * dt, atol=1e-6, rtol=0)
                    or (t < 0).any()
                    or (t > end - start).any()
                    or (layer > thick.shape[-1]).any()
                ):
                    raise ValueError(
                        "Marker times must coincide with saved layer boundaries within the run."
                    )
                heights = sample_xy(xs, ys, thick.cumsum(axis=2), df.x_m, df.y_m)
                pred = np.where(
                    layer == 0,
                    np.where(np.isfinite(heights[:, 0]), 0, np.nan),
                    heights[np.arange(len(df)), np.maximum(layer - 1, 0)],
                )
            else:
                pred = sample_xy(xs, ys, total, df.x_m, df.y_m)
            if not np.isfinite(pred).all():
                raise ValueError(
                    "Observation outside model domain. Use local model coordinates in metres."
                )
            result["marker_rmse_m" if dated else "thickness_rmse_m"] = float(
                np.sqrt(np.mean((pred - df.observed_m) ** 2))
            )
    np.savez_compressed(
        run / "thickness_map.npz",
        x=(xs[:-1] + xs[1:]) / 2,
        y=(ys[:-1] + ys[1:]) / 2,
        thickness=thickness,
    )
    return result


def _execute_case(study, case, run, runtime, observations):
    result = run.parent / "result.json"
    try:
        prepare_case(study, case, run)
        if (study / "cancel.request").exists():
            return False
        if run_model(
            run,
            runtime["backend"],
            runtime["python"],
            runtime.get("distribution", ""),
        ):
            raise RuntimeError(
                read_status(run).get("error")
                or "Solver stopped. See badlands.log in the case folder."
            )
        values = score_case(run, observations)
        options_path = run / "export_settings.json"
        if options_path.is_file():
            options = json.loads(options_path.read_text(encoding="utf-8"))
            if options.get("calculation_script", "").strip():
                options.pop("filename", None)
                exported = export_grdecl(
                    stratal_files(run)[-1],
                    run / "grdecl/case.grdecl",
                    **options,
                )
                values.update(
                    {
                        "calc_" + k: v
                        for k, v in exported[
                            "calculated_volume_weighted_means"
                        ].items()
                    }
                )
        tmp = result.with_suffix(".tmp")
        tmp.write_text(
            json.dumps(dict(**values, folder=run.name), allow_nan=False)
        )
        tmp.replace(result)
        return True
    except Exception as exc:
        run.mkdir(exist_ok=True)
        write_status(run, status="failed", error=str(exc))
        return False


def _schedule_cases(study, plan, runtime, observations):
    workers = plan.get("workers", 1)
    if type(workers) is not int or not 1 <= workers <= 64:
        raise ValueError("Invalid concurrent case count.")
    remaining = iter(case for case in plan["cases"] if not (study / case["case"] / "result.json").exists())
    pending = {}
    failed = 0
    cancel = study / "cancel.request"
    with ThreadPoolExecutor(max_workers=workers) as pool:
        while True:
            while len(pending) < workers and not cancel.exists():
                case = next(remaining, None)
                if case is None:
                    break
                folder = study / case["case"]
                folder.mkdir(exist_ok=True)
                run = folder / ("attempt_" + uuid.uuid4().hex[:8])
                job = pool.submit(_execute_case, study, case, run, runtime, observations)
                pending[job] = run
                write_status(study, current=str(run), stage=", ".join(p.parent.name for p in pending.values()))
            if not pending:
                return failed
            if cancel.exists():
                for run in pending.values():
                    if run.is_dir():
                        (run / "cancel.request").touch()
            done, _ = wait(pending, timeout=0.5, return_when=FIRST_COMPLETED)
            for job in done:
                del pending[job]
                failed += not job.result()


def execute(study):
    plan = json.loads((study / "design.json").read_text())
    observations = (
        pd.read_csv(study / "observations.csv")
        if (study / "observations.csv").exists()
        else None
    )
    lock = study / "worker.lock"
    with lock.open("x"):
        pass
    try:
        write_status(study, status="running", stage="Checking solver", error="")
        with (study / "solver.log").open("a") as log:
            runtime = plan["runtime"] or ensure_managed_runtime(
                allow_setup=plan["allow_setup"],
                stage=lambda message: write_status(study, stage=message),
                log=log,
                cancel_dir=study,
            )
        failed = _schedule_cases(study, plan, runtime, observations)
        status = (
            "cancelled"
            if (study / "cancel.request").exists()
            else ("failed" if failed else "completed")
        )
        write_status(
            study,
            status=status,
            current="",
            stage=f"{failed} failed cases" if failed else status.capitalize(),
        )
    except Exception as exc:  # noqa: BLE001 - persist background setup failures for the dashboard.
        write_status(
            study,
            status="cancelled" if (study / "cancel.request").exists() else "failed",
            error=str(exc),
            current="",
        )
    finally:
        lock.unlink(missing_ok=True)


def results(study, plan):
    rows = []
    for case in plan["cases"]:
        folder = study / case["case"]
        result = folder / "result.json"
        if result.exists():
            rows.append(
                {**case, **json.loads(result.read_text()), "status": "completed"}
            )
        else:
            attempts = sorted(folder.glob("attempt_*"), key=lambda p: p.stat().st_mtime)
            state = read_status(attempts[-1]) if attempts else {}
            rows.append(
                {
                    **case,
                    "status": state.get("status", "pending"),
                    "error": state.get("error", ""),
                }
            )
    return pd.DataFrame(rows)


def response_surface(sample, ranges, response, point):
    """Linear effects and pair interactions, checked by leave-one-case-out prediction."""
    bounds = np.array(list(ranges.values()))

    def terms(values):
        x = 2 * (values - bounds[:, 0]) / (bounds[:, 1] - bounds[:, 0]) - 1
        columns = [np.ones(len(x)), *x.T]
        columns.extend(x[:, i] * x[:, j] for i, j in combinations(range(x.shape[1]), 2))
        return np.column_stack(columns)

    a = terms(sample[list(ranges)].to_numpy())
    y = sample[response].to_numpy(dtype=float)
    if len(y) <= a.shape[1] + 1 or np.ptp(y) == 0:
        return None
    beta, _, rank, _ = np.linalg.lstsq(a, y, rcond=None)
    leverage = np.square(np.linalg.qr(a, mode="reduced")[0]).sum(axis=1)
    if rank != a.shape[1] or np.any(leverage >= 1 - 1e-9):
        return None
    errors = (y - a @ beta) / (1 - leverage)
    q2 = 1 - np.sum(errors**2) / np.sum((y - y.mean()) ** 2)
    prediction = (terms(np.array([[point[k] for k in ranges]])) @ beta).item()
    return prediction, q2, np.sqrt(np.mean(errors**2))


if __name__ == "__main__":
    execute(Path(sys.argv[1]).resolve())
