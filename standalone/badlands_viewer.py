"""Qt/PyVista inspection of Badlands corner-point cells in their original positions."""

from html import escape
import json
from pathlib import Path

import numpy as np
import pyvista as pv
from pyvistaqt import QtInteractor
from PySide6 import QtWidgets as W
from grdecl_mesh import load_grid, load_property


class GridViewer(W.QWidget):
    def __init__(self):
        super().__init__()
        self.grid = None
        self.mesh = None
        layout = W.QVBoxLayout(self)
        controls = W.QHBoxLayout()
        layout.addLayout(controls)
        self.property = W.QComboBox()
        self.mode = W.QComboBox()
        self.mode.addItems(["3D grid", "I section", "J section", "Fence"])
        self.i = W.QSpinBox()
        self.j = W.QSpinBox()
        self.scale = W.QSpinBox()
        self.scale.setRange(1, 1000)
        self.scale.setValue(10)
        for label, widget in [
            ("Property", self.property),
            ("View", self.mode),
            ("I", self.i),
            ("J", self.j),
            ("Vertical scale ×", self.scale),
        ]:
            controls.addWidget(W.QLabel(label))
            controls.addWidget(widget)
        self.status = W.QLabel("Open a Badlands GRDECL to inspect its cells.")
        layout.addWidget(self.status)
        self.plot = QtInteractor(self)
        layout.addWidget(self.plot, 1)
        self.legend_labels = W.QLabel()
        self.legend_labels.setWordWrap(True)
        layout.addWidget(self.legend_labels)
        self.plot.set_background("#eff3f5")
        self.mode.currentTextChanged.connect(self.render)
        self.property.currentTextChanged.connect(self.render)
        for spin in (self.i, self.j, self.scale):
            spin.valueChanged.connect(self.render)

    def open_grid(self, filename, project):
        path = Path(filename)
        grid = load_grid(path)
        if not grid.active.any():
            raise ValueError("This grid contains no active cells.")
        manifest = path.with_suffix(".badlands.json")
        meta = (
            json.loads(manifest.read_text(encoding="utf-8"))
            if manifest.exists()
            else {}
        )
        keys = meta.get("properties", [])
        if not keys and load_property(path, "Facies", grid.shape) is not None:
            keys = ["Facies"]
        config = project / "original_grdecl" / "facies_config.json"
        self.legend = (
            json.loads(config.read_text(encoding="utf-8")) if config.is_file() else {}
        )
        for k, entry in meta.get("facies_definitions", {}).items():
            self.legend.setdefault("facies_names", {})[str(k)] = entry["name"]
            self.legend.setdefault("facies_colors", {})[str(k)] = entry["color"]
        self.grid = None
        self.property.clear()
        self.property.addItems([k for k in keys if k != "ACTNUM"] + ["K"])
        self.path = path
        nk, nj, ni = grid.shape
        for widget, maximum in [(self.i, ni), (self.j, nj)]:
            widget.setRange(1, maximum)
            widget.setValue((maximum + 1) // 2)
        self.grid = grid
        self.geometry_mask = None
        self.cache = {}
        self.render()

    def render(self, *_):
        if self.grid is None:
            return
        try:
            self.draw()
        except (ValueError, KeyError, OSError, RuntimeError) as error:
            self.status.setText(str(error))

    def draw(self):
        grid, key, mode = (
            self.grid,
            self.property.currentText(),
            self.mode.currentText(),
        )
        if key not in self.cache:
            self.cache[key] = load_property(self.path, key, grid.shape)
        values = self.cache[key]
        if values is None:
            raise ValueError(f"{key} is missing from this grid.")
        keep = grid.active & np.isfinite(values) & (values > -1e29)
        # Native Badlands flow and composition histories use -1 for missing.
        if (
            key.upper().startswith(("BDLQ", "BDLP", "BDLEXPOS", "BDLSHAL", "BDLDEPSH"))
            and key.upper() != "BDLPALEO"
        ):
            keep &= values >= 0
        ii = np.arange(grid.shape[2])[None, None, :] == self.i.value() - 1
        jj = np.arange(grid.shape[1])[None, :, None] == self.j.value() - 1
        if mode != "3D grid":
            keep &= {"I section": ii, "J section": jj, "Fence": ii | jj}[mode]
        self.i.setEnabled(mode in ("I section", "Fence"))
        self.j.setEnabled(mode in ("J section", "Fence"))
        self.plot.clear()
        self.legend_labels.clear()
        self.legend_labels.setVisible(False)
        count = int(keep.sum())
        self.status.setText(
            f"{self.path.name}   ·   {count:,} active cells shown   ·   coordinates in {grid.unit}"
        )
        if not count:
            self.plot.render()
            return
        if self.geometry_mask is None or not np.array_equal(self.geometry_mask, keep):
            self.mesh = self.make_mesh(keep)
            self.geometry_mask = keep
        mesh = self.mesh
        mesh.cell_data[key] = values[keep]
        options = {"cmap": "viridis"}
        if key.lower() == "facies":
            unique, classes = np.unique(values[keep], return_inverse=True)
            names = self.legend.get("facies_names", {})
            colors = self.legend.get("facies_colors", {})
            from matplotlib import colormaps
            from matplotlib.colors import to_hex

            palette = colormaps["tab20"].colors
            mesh.cell_data[key] = classes
            palette_colors = [
                colors.get(str(int(v)), to_hex(palette[n % len(palette)]))
                for n, v in enumerate(unique)
            ]
            options = dict(
                cmap=palette_colors,
                clim=(-0.5, len(unique) - 0.5),
                show_scalar_bar=False,
            )
            labels = [
                f'<span style="color:{escape(str(col))}">■</span>&nbsp;{int(v)}&nbsp;{escape(names.get(str(int(v)), "")).replace(" ", "&nbsp;")}'
                for v, col in zip(unique, palette_colors)
            ]
            self.legend_labels.setText("　 ".join(labels))
            self.legend_labels.setVisible(True)
        self.plot.add_mesh(mesh, scalars=key, show_edges=count < 5000, **options)
        self.plot.set_scale(zscale=self.scale.value())
        if mode == "I section":
            self.plot.view_yz()
        elif mode == "J section":
            self.plot.view_xz()
        else:
            self.plot.view_isometric()
        self.plot.reset_camera()

    def make_mesh(self, keep):
        count = int(keep.sum())
        corners = self.grid.corners[keep][:, [4, 5, 7, 6, 0, 1, 3, 2], :]
        corners[:, :, 2] *= -1
        cells = np.empty((count, 9), dtype=np.int64)
        cells[:, 0] = 8
        cells[:, 1:] = np.arange(count * 8).reshape(count, 8)
        return pv.UnstructuredGrid(
            cells,
            np.full(count, pv.CellType.HEXAHEDRON, np.uint8),
            corners.reshape(-1, 3),
        )

    def well_mesh(self):
        if self.geometry_mask is not None and np.array_equal(
            self.geometry_mask, self.grid.active
        ):
            return self.mesh, self.geometry_mask
        return self.make_mesh(self.grid.active), self.grid.active
