"""Record native fluvial diagnostics for each regular Badlands depositional layer."""

from contextlib import contextmanager
from pathlib import Path
from tempfile import TemporaryFile

import h5py
import numpy as np

# Match the conversion in Badlands 2.3.1's native sediment-load output.
SECONDS_PER_YEAR = 3.154e7
FLOW_FIELDS = {
    "BDLQW": "Mean routed water discharge (m³/s)",
    "BDLQS": "Mean river sediment load (m³/s)",
    "BDLERO": "Mean gross fluvial erosion rate (m/yr)",
}


def normalize_inlets(model):
    """Badlands adds inlet water to rainfall before multiplying by node area."""
    native = model.force.getRivers
    transitions = np.unique(model.force.rivTime)
    min_step, max_step = model.input.minDT, model.input.maxDT

    def get_rivers(time):
        # Native Badlands samples river rates at the start of a transport step.
        # End that step before any inlet opens, closes or changes flood phase.
        i = transitions.searchsorted(time, side="right")
        remaining = transitions[i] - time if i < len(transitions) else max_step
        model.input.maxDT = min(max_step, remaining)
        model.input.minDT = min(min_step, remaining)
        native(time)
        q = model.force.rivQw
        supplied = q != 0
        area = model.FVmesh.control_volumes[supplied]
        if not np.isfinite(area).all() or np.any(area <= 0):
            raise ValueError("Place river inlets inside the active model area.")
        q[supplied] /= area

    model.force.getRivers = get_rivers


@contextmanager
def record_layer_flow(model):
    strata, flow = model.strata, model.flow
    if strata is None or not flow.spl:
        yield
        return
    steps = {"count": 0, "total_years": 0.0, "longest_years": 0.0}
    has_rivers = getattr(getattr(model, "input", None), "riverNb", 0) > 0
    if has_rivers:
        steps["inlet_water_m3"] = 0.0
        steps["inlet_solid_m3_by_class"] = [0.0] * max(1, model.force.rockNb)
    compute, write = flow.compute_sedflux, strata.write_hdf5_stratal
    current = None
    years = 0.0
    totals = np.zeros((len(strata.ids), len(FLOW_FIELDS)))
    last_tree = None
    with TemporaryFile() as backing, h5py.File(backing, "w") as history:

        def finish_layer():
            if years > 0:
                name = str(current)
                if name in history:
                    del history[name]
                history[name] = totals / years

        def collect(*args, **kwargs):
            nonlocal current, years, last_tree, indices, weights
            result = compute(*args, **kwargs)
            dt = float(result[0])
            if dt <= 0:
                return result
            steps["count"] += 1
            steps["total_years"] += dt
            steps["longest_years"] = max(steps["longest_years"], dt)
            if has_rivers:
                # Integrate the inlet forcing on accepted process steps, before
                # routing or mixing it with rainfall and eroded bed material.
                steps["inlet_water_m3"] += dt * float(model.force.rivQw @ model.FVmesh.control_volumes)
                load = dt * model.force.rivQs.sum(axis=0)
                for i, volume in enumerate(load):
                    steps["inlet_solid_m3_by_class"][i] += float(volume)
            if current != strata.step:
                finish_layer()
                current, years = strata.step, 0.0
                totals.fill(0.0)
            if strata.tree is not last_tree:
                last_tree = strata.tree
                distances, indices = last_tree.query(
                    strata.xyi[strata.ids], k=strata.searchpts
                )
                weights = np.divide(
                    1.0, distances**2, out=np.zeros_like(distances), where=distances > 0
                )
                exact = distances[:, 0] == 0
                weights[exact] = 0.0
                weights[exact, 0] = 1.0
                weights /= weights.sum(axis=1, keepdims=True)
            samples = (
                flow.discharge / SECONDS_PER_YEAR,
                flow.sedload,
                -np.sum(result[2], axis=1) / dt,
            )
            for i, sample in enumerate(samples):
                totals[:, i] += dt * np.einsum("ij,ij->i", sample[indices], weights)
            years += dt
            return result

        def snapshot(outstep):
            write(outstep)
            finish_layer()
            path = Path(strata.folder) / f"{strata.h5file}{outstep}.hdf5"
            with h5py.File(path, "r+") as h:
                group = h.create_group("fluvialHistory")
                shape = h["layThick"].shape
                datasets = [
                    group.create_dataset(
                        key, shape=shape, dtype="f8", compression="gzip", fillvalue=-1.0
                    )
                    for key in FLOW_FIELDS
                ]
                for name, layer in history.items():
                    column = int(name)
                    if column < shape[1]:
                        values = layer[:]
                        for i, ds in enumerate(datasets):
                            ds[:, column] = values[:, i]

        indices = weights = None
        flow.compute_sedflux, strata.write_hdf5_stratal = collect, snapshot
        try:
            yield steps
        finally:
            flow.compute_sedflux, strata.write_hdf5_stratal = compute, write
