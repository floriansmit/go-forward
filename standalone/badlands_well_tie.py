"""Native LAS comparison against facies cells in the loaded depth grid."""

import numpy as np
from PySide6 import QtWidgets as W
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
import lasio
from badlands_las_facies import (
    LEGEND,
    REGIONAL,
    detailed_curve,
    regional_curve,
    model_codes,
    regional_model_codes,
)
from grdecl_mesh import load_property
from badlands_native_setup import number


class WellTie(W.QDialog):
    def __init__(self, parent, viewer, filename):
        super().__init__(parent)
        self.setWindowTitle("Well facies comparison")
        self.resize(820, 680)
        self.viewer = viewer
        self.log = lasio.read(filename)
        if len(self.log.curves) < 2:
            raise ValueError("Select a LAS file with a depth index and a facies curve.")
        grid = viewer.grid
        bounds = grid.corners.reshape(-1, 3)
        xy = (bounds.min(axis=0) + bounds.max(axis=0)) / 2
        layout = W.QVBoxLayout(self)
        form = W.QFormLayout()
        layout.addLayout(form)
        self.x = number(float(xy[0]), -1e9, 1e9, 2)
        self.y = number(float(xy[1]), -1e9, 1e9, 2)
        self.offset = number(0, -1e5, 1e5, 2)
        self.offset.setToolTip(
            "Subtract this elevation from vertical log depth to obtain depth in the grid datum. Deviated measured depths require conversion to TVD first."
        )
        self.units = W.QComboBox()
        self.units.addItems(["m", "ft"])
        if self.log.curves[0].unit.upper() in ("FT", "FEET"):
            self.units.setCurrentText("ft")
        self.template = W.QComboBox()
        self.template.addItems(["Stenlille detailed", "Regional", "Model codes"])
        self.curve = W.QComboBox()
        for curve in list(self.log.curves)[1:]:
            self.curve.addItem(curve.mnemonic, curve.descr)
            if detailed_curve(curve.mnemonic, curve.descr) or regional_curve(
                curve.mnemonic, curve.descr
            ):
                self.curve.setCurrentText(curve.mnemonic)
                self.template.setCurrentIndex(
                    int(regional_curve(curve.mnemonic, curve.descr))
                )
        for title, widget in [
            (f"Well easting ({grid.unit})", self.x),
            (f"Well northing ({grid.unit})", self.y),
            ("Vertical log depth units", self.units),
            ("Log zero elevation (m)", self.offset),
            ("Observed curve", self.curve),
            ("Facies dictionary", self.template),
        ]:
            form.addRow(title, widget)
        self.info = W.QLabel()
        layout.addWidget(self.info)
        button = W.QPushButton("Compare vertical well")
        layout.addWidget(button)
        self.figure = Figure(layout="constrained")
        self.canvas = FigureCanvasQTAgg(self.figure)
        layout.addWidget(self.canvas, 1)
        button.clicked.connect(self.compare)

    def compare(self):
        v = self.viewer
        # The locator uses original cell coordinates, independent of display exaggeration.
        mesh, keep = v.well_mesh()
        prop = next(
            (
                v.property.itemText(i)
                for i in range(v.property.count())
                if v.property.itemText(i).lower() == "facies"
            ),
            None,
        )
        if prop is None:
            self.info.setText("The selected GRDECL has no Facies property.")
            return
        facies = load_property(v.path, prop, v.grid.shape)[keep]
        obs = np.asarray(self.log[self.curve.currentText()], float)
        depth = (
            np.asarray(self.log.index, float)
            * (0.3048 if self.units.currentText() == "ft" else 1)
            - self.offset.value()
        )
        gridz = depth / (0.3048 if v.grid.unit == "ft" else 1)
        valid = np.isfinite(gridz)
        ids = np.full(len(depth), -1)
        if valid.any():
            ids[valid] = mesh.find_containing_cell(
                np.column_stack(
                    (
                        np.full(valid.sum(), self.x.value()),
                        np.full(valid.sum(), self.y.value()),
                        -gridz[valid],
                    )
                )
            )
        pred = np.full(len(depth), np.nan)
        inside = ids >= 0
        pred[inside] = facies[ids[inside]]
        names = v.legend.get("facies_names", {})
        template = self.template.currentIndex()
        if template < 2:
            legend = REGIONAL if template else LEGEND
            mapping = (
                regional_model_codes(names)
                if template
                else {m: l for l, m in model_codes(names).items()}
            )
            pred = np.array([mapping.get(val, np.nan) for val in pred])
            obs = np.where(np.isin(obs, list(set(legend) - {9})), obs, np.nan)
        else:
            legend = {
                int(k): (name, v.legend.get("facies_colors", {}).get(k, "#527ba8"))
                for k, name in names.items()
            }
        paired = np.isfinite(pred) & np.isfinite(obs) & valid
        self.info.setText(
            f"{paired.sum()} matched depths · {(pred[paired] == obs[paired]).mean():.1%} facies agreement"
            if paired.any()
            else "No overlapping depths with comparable facies codes."
        )
        self.figure.clear()
        ax = self.figure.subplots()
        for i, series in enumerate((obs, pred)):
            valid = np.isfinite(depth) & np.isfinite(series)
            color = [legend.get(code, ("", "#888888"))[1] for code in series[valid]]
            ax.scatter(np.full(valid.sum(), i), depth[valid], c=color, marker="s", s=20)
        ax.set_xticks([0, 1], ["LAS facies", "Model facies"])
        ax.set_xlim(-0.5, 1.5)
        ax.set_ylabel("Vertical depth in grid datum (m)")
        ax.invert_yaxis()
        self.canvas.draw_idle()
