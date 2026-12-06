"""Aggregate synchronized class deposits into per-cell volume percentages."""

import json

import h5py
import numpy as np


def corner_sum(a):
    return a[:-1, :-1] + a[1:, :-1] + a[:-1, 1:] + a[1:, 1:]


def export_composition(source, props, thick, layers, order, shape):
    with h5py.File(source, "r") as h:
        if "classDeposits" not in h:
            return {}
        group = h["classDeposits"]
        classes = json.loads(group.attrs["classes"])
        names = {f"BDLP{i + 1}": c["name"] for i, c in enumerate(classes)}
        if not names or set(group) != set(map(str, range(len(names)))):
            raise ValueError("Incomplete tracked sediment classes.")
        ds = [group[str(i)] for i in range(len(names))]
        if any(d.shape != thick.shape for d in ds):
            raise ValueError("Class deposits must align with the regular stratigraphy.")
        props.update({key: [] for key in [*names, "BDLCOV", "BDLRATE"]})
        years = float(group.attrs["layer_years"])
        if not np.isfinite(years) or years <= 0:
            raise ValueError("Invalid depositional layer interval.")
        for layer in layers:
            amounts = np.stack([d[:, layer][order].reshape(shape) for d in ds])
            if not np.isfinite(amounts).all() or np.any(amounts < -1e-10):
                raise ValueError("Invalid tracked class deposit.")
            amounts = np.maximum(amounts, 0)
            total = amounts.sum(axis=0)
            height = thick[order, layer].reshape(shape)
            fractions = np.divide(
                amounts, total, out=np.zeros_like(amounts), where=total > 0
            )
            interval = corner_sum(height)
            supported = corner_sum(np.where(total > 0, height, 0))
            coverage = np.divide(
                supported, interval, out=np.zeros_like(interval), where=interval > 0
            )
            props["BDLCOV"].extend((coverage * 100).ravel())
            props["BDLRATE"].extend((interval * 250_000 / years).ravel())
            for key, fraction in zip(names, fractions, strict=True):
                percent = np.divide(
                    100 * corner_sum(height * fraction),
                    interval,
                    out=np.full_like(interval, -1),
                    where=(interval > 0) & (coverage >= 1 - 1e-10),
                )
                props[key].extend(percent.ravel())
        return names


def export_flow(source, props, thick, layers, order, shape):
    from badlands_layer_flow import FLOW_FIELDS, HISTORY_FIELDS

    with h5py.File(source, "r") as h:
        if "fluvialHistory" not in h:
            return {}
        group = h["fluvialHistory"]
        fields = {**FLOW_FIELDS, **{k: v for k,v in HISTORY_FIELDS.items() if k in group}}
        for key in fields:
            if key not in group or group[key].shape != thick.shape:
                raise ValueError("Incomplete fluvial layer history.")
            props[key] = []
            for layer in layers:
                values = group[key][:, layer][order].reshape(shape)
                # Average the spatial flow field over the cell footprint. Discharge
                # is a routed flux, so summing adjacent node fluxes double counts it.
                valid = np.isfinite(values) & (values >= 0)
                cell = np.where(
                    corner_sum(valid.astype(float)) == 4, corner_sum(values) / 4, -1.0
                )
                props[key].extend(cell.ravel())
        return fields
