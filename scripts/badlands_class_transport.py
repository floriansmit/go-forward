"""Extensions for the managed Badlands 2.3.1 multi-rock simulation."""

import json
from pathlib import Path

import h5py
import numpy as np


def scale_transport(native, land, marine, sea_level):
    """Split native flux by donor environment and scale both ends of each transfer."""

    def transport(elevation, active_layer, *args):
        if np.array_equal(land, marine):
            _, erosion, deposition = native(elevation, active_layer, *args)
            erosion, deposition = erosion * land, deposition * land
        else:
            submerged = (np.asarray(elevation).reshape(-1) < sea_level())[:, None]
            _, land_ero, land_dep = native(
                elevation, np.where(submerged, 0, active_layer), *args
            )
            _, sea_ero, sea_dep = native(
                elevation, np.where(submerged, active_layer, 0), *args
            )
            erosion = land_ero * land + sea_ero * marine
            deposition = land_dep * land + sea_dep * marine
        return (erosion + deposition).sum(axis=1), erosion, deposition

    return transport


def configure_classes(model, classes):
    wedge = model.straTIN
    strata = model.strata
    if wedge is None or strata is None:
        return
    if not classes:
        classes = [{"name": f"Rock {i + 1}"} for i in range(wedge.rockNb)]
    if len(classes) != wedge.rockNb:
        raise ValueError("Sediment definitions must match the tracked rock types.")
    mobility = np.array(
        [
            [c.get("diffusion_" + region, 1.0) for c in classes]
            for region in ("land", "marine")
        ]
    )
    if not np.isfinite(mobility).all() or np.any((mobility < 0) | (mobility > 1)):
        raise ValueError("Class mobility must be between zero and one.")
    if np.any(mobility != 1):
        model.flow.compute_sediment_hillslope = scale_transport(
            model.flow.compute_sediment_hillslope,
            *mobility,
            lambda: model.force.sealevel,
        )
    if strata.step != 0:
        print(
            "Existing restart layers lack synchronized class history. Writing standard regular stratigraphy."
        )
        return
    first_deposit = wedge.step
    native_write = strata.write_hdf5_stratal

    def write_snapshot(outstep):
        native_write(outstep)
        path = Path(strata.folder) / f"{strata.h5file}{outstep}.hdf5"
        # Use the same TIN search and inverse-square interpolation as buildStrata.
        distances, indices = strata.tree.query(
            strata.xyi[strata.ids], k=strata.searchpts
        )
        exact = distances[:, 0] == 0
        with np.errstate(divide="ignore"):
            weights = np.divide(
                1.0, distances**2, out=np.zeros_like(distances), where=distances > 0
            )
        weights[exact] = 0
        weights[exact, 0] = 1
        weights /= weights.sum(axis=1, keepdims=True)
        with h5py.File(path, "r+") as h:
            group = h.create_group("classDeposits")
            group.attrs["classes"] = json.dumps(classes)
            group.attrs["layer_years"] = model.input.laytime
            shape = h["layThick"].shape
            # The regular writer includes an unused trailing column.
            for rock in range(wedge.rockNb):
                ds = group.create_dataset(
                    str(rock), shape=shape, dtype="f8", compression="gzip"
                )
                for layer in range(strata.step + 1):
                    native_layer = first_deposit + layer
                    if native_layer > wedge.step:
                        continue
                    values = wedge.depoThick[:, native_layer, rock]
                    ds[:, layer] = np.einsum("ij,ij->i", values[indices], weights)

    strata.write_hdf5_stratal = write_snapshot
