"""Native Qt model inputs and ensemble design. The solver reads the same prepared folders as the CLI."""

from pathlib import Path
import json
import os
import re
import tempfile
from uuid import uuid4

import numpy as np
from PySide6 import QtCore as C, QtWidgets as W
from badlands_design import bundled_curves, read_numbers
from badlands_geology import Geology, on_grid
from badlands_fsm import DEFAULTS, prepare_run
from badlands_study import FACTORS, SAMPLE, SCREEN, available_factors, create_study
from badlands_design import DEFAULT_CLASSES


def number(value, lower, upper, decimals=2):
    if decimals:
        widget = W.QDoubleSpinBox()
        widget.setDecimals(decimals)
    else:
        widget = W.QSpinBox()
    widget.setRange(lower, upper)
    widget.setValue(value)
    widget.setKeyboardTracking(False)
    return widget


def row(form, name, widget, hint):
    label = W.QLabel(name + "  ⓘ")
    label.setToolTip(hint)
    widget.setToolTip(hint)
    form.addRow(label, widget)


class ModelEditor(W.QWidget):
    def __init__(self):
        super().__init__()
        layout = W.QVBoxLayout(self)
        self.name = W.QLineEdit("Badlands model")
        self.tabs = W.QTabWidget()
        layout.addWidget(self.name)
        layout.addWidget(self.tabs)
        self.fields = {}
        domain = self.page("Domain")
        structural_inputs = W.QFormLayout()
        for key, title, low, high, decimals, hint in [
            (
                "nx",
                "East–west nodes",
                3,
                10000,
                0,
                "More nodes extend the model or resolve smaller features.",
            ),
            (
                "ny",
                "North–south nodes",
                3,
                10000,
                0,
                "Total nodes are limited to one million.",
            ),
            (
                "spacing_m",
                "Spacing (m)",
                1,
                100000,
                1,
                "The Gassum ensemble used 1,000 m cells.",
            ),
            (
                "upstream_elevation_m",
                "Upstream elevation (m)",
                -12000,
                12000,
                1,
                "Elevation at the upstream end of the synthetic slope.",
            ),
            (
                "basin_elevation_m",
                "Basin elevation (m)",
                -12000,
                12000,
                1,
                "Negative elevations start below the sea-level datum.",
            ),
            (
                "roughness_m",
                "Initial roughness (m)",
                0,
                500,
                2,
                "Standard deviation of the initial terrain perturbation.",
            ),
        ]:
            form = domain if key in ("nx", "ny", "spacing_m") else structural_inputs
            self.field(form, key, title, low, high, decimals, hint)
        for axis in ("x", "y"):
            self.field(
                domain,
                "origin_" + axis,
                axis.upper() + " origin (m)",
                -1e8,
                1e8,
                2,
                "Coordinate of the first grid node. Imported terrain defines its own coordinates and spacing.",
            )
        self.dem = W.QLineEdit()
        self.dem.setPlaceholderText("Use synthetic slope")
        browse = W.QPushButton("Import XYZ terrain…")
        browse.clicked.connect(self.pick_dem)
        self.terrain_picker = browse
        structural_inputs.addRow(browse, self.dem)
        time = self.page("Simulation")
        for key, title, hint in [
            (
                "duration_years",
                "Duration (years)",
                "A five-million-year study uses 5,000,000.",
            ),
            (
                "layer_interval_years",
                "Layer interval (years)",
                "For example, 50,000 produces 100 potential layers in 5 Myr.",
            ),
            (
                "output_interval_years",
                "Snapshot interval (years)",
                "A multiple of the layer interval. Duration must divide evenly into snapshots.",
            ),
            (
                "process_max_step_years",
                "Maximum process step (years)",
                "Upper bound on adaptive transport steps inside each depositional layer.",
            ),
        ]:
            self.field(time, key, title, 0.01, 1e9, 2, hint)
        self.estimate = W.QLabel()
        time.addRow(self.estimate)
        for key in ("duration_years", "layer_interval_years", "output_interval_years"):
            self.fields[key].valueChanged.connect(self.update_estimate)
        self.update_estimate()
        forcing = self.page("Forcing and transport")
        for key, title, low, high, decimals, hint in [
            (
                "sea_level_m",
                "Sea-level offset (m)",
                -12000,
                12000,
                2,
                "Vertical offset applied to the model sea-level curve.",
            ),
            (
                "rainfall_m_year",
                "Rainfall (m/yr)",
                0,
                20,
                3,
                "Water delivered over the domain each year.",
            ),
            (
                "subsidence_m_year",
                "Subsidence (m/yr)",
                0,
                1,
                6,
                "0.0005 corresponds to 500 m per million years.",
            ),
            (
                "erodibility",
                "Stream-power erodibility",
                0,
                10,
                9,
                "Higher values permit more fluvial incision at the same slope and discharge.",
            ),
            (
                "aerial_diffusion",
                "Land diffusion",
                0,
                10000,
                5,
                "Controls diffusive sediment transport on land.",
            ),
            (
                "marine_diffusion",
                "Marine diffusion",
                0,
                10000,
                5,
                "Controls diffusive sediment transport below sea level.",
            ),
        ]:
            form = structural_inputs if key == "subsidence_m_year" else forcing
            self.field(form, key, title, low, high, decimals, hint)
        self.curve = W.QComboBox()
        self.curve.addItems(["Constant", *bundled_curves()])
        self.age = number(205.9, 0, 4600, 8)
        sediment = self.page("Sediment and supply")
        self.classes = W.QTableWidget(0, 5)
        self.classes.setHorizontalHeaderLabels(
            [
                "Class",
                "Grain size (mm)",
                "Density (kg/m³)",
                "Erodibility",
                "Substrate (m)",
            ]
        )
        self.classes.horizontalHeader().setSectionResizeMode(
            W.QHeaderView.ResizeMode.Stretch
        )
        for group in DEFAULT_CLASSES:
            self.add_class(group)
        sediment.addRow(self.classes)
        new_class = W.QPushButton("Add sediment class")
        new_class.clicked.connect(
            lambda: self.add_class(dict(DEFAULT_CLASSES[0], name="New class"))
        )
        remove = W.QPushButton("Remove selected class")
        remove.clicked.connect(
            lambda: (
                self.classes.removeRow(self.classes.currentRow())
                if self.classes.currentRow() >= 0
                else None
            )
        )
        sediment.addRow(new_class, remove)
        self.inlets = W.QLineEdit()
        self.inlets.setPlaceholderText("Optional river-source schedule CSV")
        pick = W.QPushButton("Import river sources…")
        pick.clicked.connect(self.pick_sources)
        self.supply_import = W.QFormLayout()
        self.supply_import.addRow(pick, self.inlets)
        self.inlets.setToolTip(
            "Columns: class, x_m, y_m, start_yr, end_yr, water_m3_yr and load_Mt_yr."
        )
        self.submap = W.QLineEdit()
        self.submap.setPlaceholderText(
            "Optional XYZ subsidence rates (m/yr), one per DEM node"
        )
        pick_map = W.QPushButton("Import subsidence map…")
        pick_map.clicked.connect(self.pick_submap)
        self.submap_picker = pick_map
        structural_inputs.addRow(pick_map, self.submap)
        self.script = W.QPlainTextEdit()
        self.script.setPlaceholderText(
            "One exported property per line, e.g.\nNETSED = BDLTHICK * BDLP1 / 100"
        )
        self.tabs.addTab(self.script, "Property calculator")
        self.geology = Geology(self, domain, structural_inputs)
        self.prepare = W.QPushButton("Prepare new model")
        layout.addWidget(self.prepare)

    def page(self, name):
        page = W.QWidget()
        self.tabs.addTab(page, name)
        return W.QFormLayout(page)

    def field(self, form, key, title, low, high, decimals, hint):
        widget = number(DEFAULTS[key], low, high, decimals)
        self.fields[key] = widget
        row(form, title, widget, hint)

    def update_estimate(self):
        duration = self.fields["duration_years"].value()
        self.estimate.setText(
            f"{duration / self.fields['layer_interval_years'].value():g} layers · "
            f"{duration / self.fields['output_interval_years'].value():g} snapshots"
        )

    def add_class(self, group):
        i = self.classes.rowCount()
        self.classes.insertRow(i)
        for j, key in enumerate(
            ("name", "grain_mm", "density_kg_m3", "erodibility", "thickness_m")
        ):
            self.classes.setItem(i, j, W.QTableWidgetItem(str(group[key])))

    def pick_sources(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self, "River-source schedule", "", "CSV (*.csv)"
        )
        if path:
            self.inlets.setText(path)

    def pick_submap(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self, "Subsidence rates at DEM nodes", "", "XYZ terrain (*.csv *.xyz *.txt)"
        )
        if path:
            self.submap.setText(path)

    def pick_dem(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self,
            "Regular terrain grid in metres",
            "",
            "Terrain (*.csv *.xyz *.txt);;All files (*)",
        )
        if path:
            self.dem.setText(path)
            self.geology.refresh()

    def save(self, parent):
        name = self.name.text().strip()
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 _-]{0,70}", name):
            raise ValueError(
                "Use a model name containing letters, digits, spaces, underscores or hyphens."
            )
        settings = {key: widget.value() for key, widget in self.fields.items()}
        dem = (
            read_numbers(Path(self.dem.text()).read_bytes(), 3)
            if self.dem.text().strip()
            else None
        )
        classes = []
        keys = ("name", "grain_mm", "density_kg_m3", "erodibility", "thickness_m")
        for i in range(self.classes.rowCount()):
            vals = [self.classes.item(i, j).text() for j in range(len(keys))]
            classes.append(
                dict(zip(keys, [vals[0], *map(float, vals[1:])], strict=True))
            )
        duration = settings["duration_years"]
        sources = []
        if self.inlets.text().strip():
            import pandas as pd

            sources = pd.read_csv(self.inlets.text()).to_dict("records")
            required = {
                "class",
                "x_m",
                "y_m",
                "start_yr",
                "end_yr",
                "water_m3_yr",
                "load_Mt_yr",
            }
            if not sources or not required.issubset(sources[0]):
                raise ValueError(
                    "River-source CSV needs " + ", ".join(sorted(required))
                )
        nodes = len(dem) if dem is not None else settings["nx"] * settings["ny"]
        rate = np.full(nodes, settings["subsidence_m_year"])
        if self.submap.text().strip():
            mapped = read_numbers(Path(self.submap.text()).read_bytes(), 3)
            if dem is None:
                x, y = np.meshgrid(
                    settings["origin_x"]
                    + np.arange(settings["nx"]) * settings["spacing_m"],
                    settings["origin_y"]
                    + np.arange(settings["ny"]) * settings["spacing_m"],
                )
                xy = np.column_stack([x.ravel(), y.ravel()])
            else:
                xy = dem[np.lexsort((dem[:, 0], dem[:, 1])), :2]
            mapped = mapped[np.lexsort((mapped[:, 0], mapped[:, 1]))]
            if mapped[:, :2].shape != xy.shape or not np.allclose(
                mapped[:, :2], xy, rtol=0, atol=1e-6
            ):
                raise ValueError(
                    "The subsidence map must match the terrain grid coordinates."
                )
            rate = mapped[:, 2]
        events = [dict(start_yr=0, end_yr=duration, rate=rate)] if np.any(rate) else []
        geology = self.geology.compile(classes)
        if self.geology.bath.text().strip():
            x, y = self.geology.axes()
            xx, yy = np.meshgrid(x, y)
            depth = on_grid(self.geology.bath.text(), x, y)
            dem = np.column_stack(
                (xx.ravel(), yy.ravel(), geology["curve"][0, 1] - depth)
            )
        if geology["events"] and self.submap.text().strip():
            raise ValueError(
                "Choose either dated cumulative maps or a single subsidence-rate grid."
            )
        if geology["sources"] and sources:
            raise ValueError(
                "Choose either the sediment supply table or a river schedule CSV."
            )
        design = dict(
            curve=geology["curve"],
            sequence_bounds=geology["sequence_bounds"],
            classes=classes,
            events=geology["events"] or events,
            sources=geology["sources"] or sources,
            metadata=dict(
                dem_source="uploaded" if dem is not None else "generated",
                classes=classes,
                sources=geology["sources"] or sources,
                markers=geology["markers"],
                picks=geology["picks"],
                start_age_ma=self.age.value(),
                sea_curve=self.curve.currentText(),
            ),
        )
        parent.mkdir(parents=True, exist_ok=True)
        target = parent / (name + "_" + uuid4().hex[:8])
        with tempfile.TemporaryDirectory(dir=parent) as temp:
            folder = Path(temp) / "model"
            prepare_run(folder, settings, dem, design=design)
            self.geology.archive(folder)
            export = {
                "filename": "badlands.grdecl",
                "facies_codes": [8, 4, 1],
                "calculation_script": self.script.toPlainText(),
            }
            (folder / "export_settings.json").write_text(json.dumps(export, indent=2))
            folder.rename(target)
        return target


class StudyEditor(W.QWidget):
    def __init__(self):
        super().__init__()
        form = W.QFormLayout(self)
        self.source = None
        self.baseline = W.QLabel("Select a prepared model in the project tree.")
        self.baseline.setWordWrap(True)
        form.addRow("Baseline", self.baseline)
        self.method = W.QComboBox()
        self.method.addItems([SAMPLE, SCREEN])
        self.total = number(13, 3, 257, 0)
        self.workers = number(
            min(2, os.cpu_count() or 1), 1, min(64, os.cpu_count() or 1), 0
        )
        self.seed = number(42, 0, 2**31 - 1, 0)
        form.addRow("Study design", self.method)
        row(
            form,
            "Total models",
            self.total,
            "Includes one reference. For 60 runs, enter 60.",
        )
        row(
            form,
            "Concurrent cases",
            self.workers,
            "Each case starts a separate solver process and needs memory for a full model.",
        )
        form.addRow("Sampling seed", self.seed)
        self.factors = W.QTableWidget(0, 3)
        self.factors.setHorizontalHeaderLabels(
            ["Uncertain input", "Low (%)", "High (%)"]
        )
        self.factors.horizontalHeader().setSectionResizeMode(
            0, W.QHeaderView.ResizeMode.Stretch
        )
        form.addRow(self.factors)
        self.observations = W.QLineEdit()
        self.observations.setPlaceholderText("Optional calibration CSV")
        pick = W.QPushButton("Observations…")
        pick.clicked.connect(self.pick_observations)
        form.addRow(pick, self.observations)
        self.summary = W.QLabel()
        form.addRow(self.summary)
        self.launch = W.QPushButton("Run ensemble")
        form.addRow(self.launch)
        self.method.currentIndexChanged.connect(self.update_count)
        self.factors.itemChanged.connect(self.update_count)
        self.total.valueChanged.connect(self.update_count)
        self.update_count()

    def pick_observations(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self, "Thickness or marker observations", "", "CSV (*.csv)"
        )
        if path:
            self.observations.setText(path)

    def select(self, folder):
        self.source = folder
        self.baseline.setText(str(folder) if folder else "Select a prepared model.")
        self.factors.setRowCount(0)
        if folder:
            factors = available_factors(folder)
            saved = (
                json.loads((folder / "settings.json").read_text())
                .get("model_builder", {})
                .get("uncertainty_ranges_pct", {})
            )
            for n, key in enumerate(factors):
                self.factors.insertRow(n)
                item = W.QTableWidgetItem(FACTORS[key][0])
                item.setFlags(
                    C.Qt.ItemFlag.ItemIsEnabled | C.Qt.ItemFlag.ItemIsUserCheckable
                )
                item.setToolTip(FACTORS[key][2])
                item.setData(C.Qt.ItemDataRole.UserRole, key)
                item.setCheckState(
                    C.Qt.CheckState.Checked
                    if (key in saved if saved else n == 0)
                    else C.Qt.CheckState.Unchecked
                )
                self.factors.setItem(n, 0, item)
                lo, hi = saved.get(key, (75, 125))
                self.factors.setCellWidget(n, 1, number(lo, 1, 99, 0))
                self.factors.setCellWidget(n, 2, number(hi, 101, 300, 0))
        self.update_count()

    def checked(self):
        return [
            i
            for i in range(self.factors.rowCount())
            if self.factors.item(i, 0)
            and self.factors.item(i, 0).checkState() == C.Qt.CheckState.Checked
        ]

    def update_count(self, *_):
        sample = self.method.currentText() == SAMPLE
        self.total.setEnabled(sample)
        n = self.total.value() if sample else 1 + 2 * len(self.checked())
        self.summary.setText(f"{n} simulations including one reference")
        self.launch.setEnabled(bool(self.source and self.checked()))

    def save(self, parent, runtime, allow_setup):
        import pandas as pd

        bounds = {
            self.factors.item(i, 0).data(C.Qt.ItemDataRole.UserRole): tuple(
                self.factors.cellWidget(i, c).value() / 100 for c in (1, 2)
            )
            for i in self.checked()
        }
        obs = (
            pd.read_csv(self.observations.text())
            if self.observations.text().strip()
            else None
        )
        return create_study(
            parent,
            self.source,
            bounds,
            self.method.currentText(),
            self.total.value() - 1,
            self.seed.value(),
            runtime,
            allow_setup,
            obs,
            workers=self.workers.value(),
        )
