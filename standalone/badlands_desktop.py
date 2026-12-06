"""Native Badlands workbench. Qt owns the event loop; solvers run in child processes."""

import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["QT_API"] = "pyside6"
from PySide6 import QtCore as C, QtWidgets as W
import numpy as np
from badlands_navigation import (
    SETUP,
    EDITOR_PAGES,
    POST,
    ROLE,
    PreparedInputs,
    editable,
    node,
    populate_directory,
    workflow_list,
)
from badlands_native_setup import ModelEditor, StudyEditor, number
from badlands_study import (
    FACTORS,
    RESPONSES,
    SAMPLE,
    available_factors,
    copy_inputs,
    prepare_case,
    results,
)
from badlands_runtime import DISTRIBUTION, LINUX_HOME
from run_badlands_fsm import read_status
from badlands_viewer import GridViewer


class Studio(W.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Badlands Studio")
        self.resize(1330, 850)
        self.settings = C.QSettings("GO-Forward", "Badlands Studio")
        self.project = Path(
            self.settings.value(
                "project", str(Path.home() / "GO-Forward/data/Badlands_siliciclastics")
            )
        )
        self.extra = []
        self.jobs = {}
        self.focus = None
        self.last_state = None
        self.samples = None
        self.tabs = W.QStackedWidget()
        self.editor = ModelEditor()
        self.editor.tabs.tabBar().hide()
        self.geologic_run = None
        self.prepared = PreparedInputs()
        self.prepared.save.clicked.connect(lambda: self.attempt(self.prepared.commit))
        self.study = StudyEditor()
        self.monitor = W.QWidget()
        self.viewer = GridViewer()
        self.results_page = W.QWidget()
        self.calibration = W.QWidget()
        self.preview = W.QPlainTextEdit()
        self.preview.setReadOnly(True)
        for page in (
            self.editor,
            self.prepared,
            self.study,
            self.monitor,
            self.viewer,
            self.results_page,
            self.calibration,
            self.preview,
        ):
            self.tabs.addWidget(page)
        self.splitter = W.QSplitter(C.Qt.Orientation.Horizontal)
        self.setCentralWidget(self.splitter)
        left = W.QWidget()
        ll = W.QVBoxLayout(left)
        ll.setContentsMargins(6, 8, 6, 6)
        ll.addWidget(W.QLabel("Project explorer"))
        self.tree = W.QTreeWidget()
        self.tree.setHeaderHidden(True)
        self.tree.setFrameShape(W.QFrame.Shape.NoFrame)
        ll.addWidget(self.tree)
        self.tree.setContextMenuPolicy(C.Qt.ContextMenuPolicy.CustomContextMenu)
        self.tree.customContextMenuRequested.connect(self.tree_menu)
        self.tree.itemExpanded.connect(
            lambda item: self.attempt(lambda: populate_directory(item))
        )
        self.tree.itemDoubleClicked.connect(
            lambda item, col: self.attempt(lambda: self.open_tree_item(item))
        )
        self.tree.currentItemChanged.connect(lambda *_: self.attempt(self.select))
        buttons = W.QHBoxLayout()
        ll.addLayout(buttons)
        self.run_actions = []
        for title, fn in [
            ("New", self.new_model),
            ("Copy", self.copy_run),
            ("Edit", self.edit_run),
            ("Run", self.start_selected),
        ]:
            button = W.QToolButton()
            button.setText(title)
            button.setSizePolicy(
                W.QSizePolicy.Policy.Expanding, W.QSizePolicy.Policy.Fixed
            )
            button.clicked.connect(lambda checked=False, fn=fn: self.attempt(fn))
            buttons.addWidget(button)
            self.run_actions.append(button)
        self.navigator = W.QTabWidget()
        self.setup_list = workflow_list(SETUP)
        self.post_list = workflow_list(POST)
        for name, widget in [
            ("Model setup", self.setup_list),
            ("Post-processing", self.post_list),
        ]:
            self.navigator.addTab(widget, name)
            widget.setCurrentRow(0)
            widget.currentRowChanged.connect(lambda *_: self.attempt(self.navigate))
        self.navigator.currentChanged.connect(lambda *_: self.attempt(self.navigate))
        right = W.QWidget()
        rl = W.QVBoxLayout(right)
        rl.setContentsMargins(12, 8, 8, 6)
        self.heading = W.QLabel()
        self.heading.setStyleSheet("font-size: 19px; font-weight: 600;")
        rl.addWidget(self.heading)
        rl.addWidget(self.tabs)
        for pane in (left, self.navigator, right):
            self.splitter.addWidget(pane)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(2, 1)
        self.splitter.setSizes([255, 240, 835])
        bar = self.addToolBar("Project")
        bar.setMovable(False)
        for label, fn in [
            ("Open project…", self.choose_project),
            ("Open prepared model…", self.open_model),
            ("Refresh project", self.refresh),
            ("Solver settings…", self.solver_settings),
        ]:
            bar.addAction(label, lambda checked=False, fn=fn: self.attempt(fn))
        self.build_post()
        self.editor.prepare.clicked.connect(lambda: self.attempt(self.prepare))
        self.study.launch.clicked.connect(lambda: self.attempt(self.launch_study))
        self.build_monitor()
        self.refresh()
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(1000)

    def attempt(self, action):
        try:
            return action()
        except (ValueError, TypeError, KeyError, OSError, RuntimeError) as error:
            W.QMessageBox.warning(self, "Badlands Studio", str(error))

    def build_monitor(self):
        layout = W.QVBoxLayout(self.monitor)
        self.title = W.QLabel("Select a model or study in the project explorer.")
        self.title.setWordWrap(True)
        layout.addWidget(self.title)
        buttons = W.QHBoxLayout()
        layout.addLayout(buttons)
        for label, fn in [
            ("Run model", self.run_selected),
            ("Create scenario…", self.scenario),
            ("Resume study", self.resume),
            ("Stop", self.stop),
            ("Open exported grid", self.open_export),
        ]:
            b = W.QPushButton(label)
            b.clicked.connect(lambda checked=False, fn=fn: self.attempt(fn))
            buttons.addWidget(b)
        self.status = W.QLabel()
        self.status.setWordWrap(True)
        layout.addWidget(self.status)
        self.progress = W.QProgressBar()
        layout.addWidget(self.progress)
        self.table = W.QTableWidget()
        self.table.setEditTriggers(W.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(
            W.QAbstractItemView.SelectionBehavior.SelectRows
        )
        layout.addWidget(self.table)
        self.riskbox = W.QGroupBox("Probability from completed Latin-hypercube samples")
        form = W.QFormLayout(self.riskbox)
        self.response_picker = W.QComboBox()
        self.threshold = number(50, -1e10, 1e10, 3)
        self.risk = W.QLabel()
        form.addRow("Response", self.response_picker)
        form.addRow("Threshold", self.threshold)
        form.addRow(self.risk)
        self.threshold.valueChanged.connect(self.update_risk)
        self.response_picker.currentIndexChanged.connect(self.update_risk)
        layout.addWidget(self.riskbox)
        self.riskbox.hide()

    def update_risk(self, *_):
        if (
            self.samples is None
            or self.response_picker.currentData() not in self.samples
        ):
            self.risk.clear()
            return
        vals = self.samples[self.response_picker.currentData()].dropna()
        if len(vals):
            q = np.percentile(vals, [10, 50, 90])
            threshold = self.threshold.value()
            self.risk.setText(
                f"{(vals >= threshold).sum()} of {len(vals)} at or above threshold ({100 * (vals >= threshold).mean():.1f}%)"
                f"    ·    P10 {q[0]:.3g}    P50 {q[1]:.3g}    P90 {q[2]:.3g}"
            )
        else:
            self.risk.setText("Waiting for valid responses.")

    @property
    def workspace(self):
        return self.project / "FSM pyBadlands"

    def build_post(self):
        layout = W.QVBoxLayout(self.results_page)
        self.result_files = W.QListWidget()
        layout.addWidget(self.result_files)
        self.result_files.itemDoubleClicked.connect(
            lambda *_: self.attempt(self.show_result)
        )
        actions = W.QHBoxLayout()
        layout.addLayout(actions)
        for label, fn in [
            ("View selected grid", self.show_result),
            ("Browse for grid…", self.choose_grid),
        ]:
            button = W.QPushButton(label)
            actions.addWidget(button)
            button.clicked.connect(lambda checked=False, fn=fn: self.attempt(fn))
        cal = W.QVBoxLayout(self.calibration)
        self.cal_grid = W.QLabel()
        self.cal_grid.setWordWrap(True)
        cal.addWidget(self.cal_grid)
        actions = W.QHBoxLayout()
        cal.addLayout(actions)
        for label, fn in [
            ("Choose model grid…", self.calibration_grid),
            ("Open well LAS…", self.well_tie),
        ]:
            btn = W.QPushButton(label)
            btn.clicked.connect(lambda checked=False, fn=fn: self.attempt(fn))
            actions.addWidget(btn)
        self.tie = None
        cal.addStretch()

    def route(self, tab, row):
        for w in (self.navigator, self.setup_list, self.post_list):
            w.blockSignals(True)
        self.navigator.setCurrentIndex(tab)
        (self.post_list if tab else self.setup_list).setCurrentRow(row)
        for w in (self.navigator, self.setup_list, self.post_list):
            w.blockSignals(False)
        self.navigate()

    def navigate(self):
        post = self.navigator.currentIndex() == 1
        item = (self.post_list if post else self.setup_list).currentItem()
        if not item:
            return
        title = item.text()
        self.heading.setText(title)
        if title in EDITOR_PAGES:
            idx = EDITOR_PAGES[title]
            if self.focus and (self.focus / "model.xml").is_file():
                if idx in (0, 5, 6, 7, 8):
                    if (
                        self.geologic_run is None
                        or self.geologic_run.source != self.focus
                    ):
                        from badlands_run_geology import RunGeology

                        panel = RunGeology(self.focus)
                        panel.prepare.clicked.connect(
                            lambda: self.attempt(self.prepare_variant)
                        )
                        if self.geologic_run is not None:
                            self.tabs.removeWidget(self.geologic_run)
                            self.geologic_run.deleteLater()
                        self.geologic_run = panel
                        self.tabs.addWidget(panel)
                    self.geologic_run.tabs.setCurrentIndex(idx)
                    self.tabs.setCurrentWidget(self.geologic_run)
                    return
                self.prepared.load(
                    self.focus,
                    idx,
                    editable(self.focus) and self.focus not in self.jobs,
                )
                page = self.prepared
            else:
                self.editor.tabs.setCurrentIndex(idx)
                page = self.editor
        elif title == "Uncertainty and risk":
            page = self.study
        elif title == "Run model":
            page = self.monitor
        elif title == "Open results":
            self.list_results()
            page = self.results_page
        elif title == "Calibration":
            path = getattr(self.viewer, "path", None)
            self.cal_grid.setText(
                "Model grid: " + str(path)
                if path
                else "Choose the facies grid to compare with a well."
            )
            page = self.calibration
        else:
            page = self.viewer
        self.tabs.setCurrentWidget(page)

    def list_results(self):
        self.result_files.clear()
        if self.focus and (self.focus / "design.json").exists():
            grids = self.focus.glob("*/attempt_*/grdecl/*.grdecl")
        elif self.focus:
            grids = self.focus.glob("grdecl/*.grdecl")
        else:
            grids = (self.project / "original_grdecl").glob("*.grdecl")
        for path in sorted(grids):
            label = str(path.relative_to(self.focus)) if self.focus else path.name
            item = W.QListWidgetItem(label)
            item.setData(ROLE, str(path))
            self.result_files.addItem(item)
        if self.result_files.count():
            self.result_files.setCurrentRow(0)

    def show_result(self):
        item = self.result_files.currentItem()
        if item:
            self.show_grid(item.data(ROLE))
        else:
            self.choose_grid(self.focus)

    def refresh(self, selected=None):
        target = selected or self.focus
        self.tree.blockSignals(True)
        self.tree.clear()
        hit = None
        root = node(self.tree, self.project.name, "project")
        node(root, "Data", "data", self.project, True)
        shared = self.workspace
        group = node(root, "Runs", "group")
        ensembles = node(root, "Ensembles", "group")
        for category, sub, file, kind in [
            (group, "runs", "model.xml", "run"),
            (ensembles, "studies", "design.json", "study"),
        ]:
            paths = [p.parent for p in (shared / sub).glob("*/" + file)]
            paths.extend(p for p in self.extra if (p / file).is_file())
            for path in sorted(set(paths), key=lambda p: p.name.casefold()):
                item = node(category, path.name, kind, path)
                if kind == "run":
                    node(item, "Inputs", "inputs", path, True)
                    for name, subdir in [
                        ("Exported grids", "grdecl"),
                        ("Calibration", "calibration"),
                        ("Solver output", "output"),
                    ]:
                        if (path / subdir).is_dir():
                            node(item, name, "dir", path / subdir, True)
                if target == path:
                    hit = item
            category.setExpanded(True)
        # Shared input collections alongside runs in older projects.
        data = root.child(0)
        populate_directory(data)
        for folder in sorted(shared.glob("*")):
            if folder.is_dir() and folder.name not in {
                "runs",
                "studies",
                "__pycache__",
            }:
                node(data, folder.name, "dir", folder, True)
        data.setExpanded(True)
        root.setExpanded(True)
        self.tree.setCurrentItem(hit)
        self.tree.blockSignals(False)
        self.select()
        self.statusBar().showMessage(str(self.project))

    def select(self):
        item = self.tree.currentItem()
        context = item
        while context and context.data(0, ROLE)[0] not in ("run", "study"):
            context = context.parent()
        self.focus = Path(context.data(0, ROLE)[1]) if context else None
        is_run = bool(self.focus and (self.focus / "model.xml").is_file())
        for n, b in enumerate(self.run_actions):
            b.setEnabled(n == 0 or is_run)
        self.study.select(self.focus if is_run else None)
        self.last_state = None
        self.show_status()
        if context and context.data(0, ROLE)[0] == "study":
            self.route(0, SETUP.index("Run model"))
        else:
            self.navigate()

    def new_model(self):
        self.tree.setCurrentItem(None)
        self.route(0, 0)

    def copy_run(self, name=None):
        if not self.focus or not (self.focus / "model.xml").is_file():
            raise ValueError("Select a run to copy.")
        import re

        if name is None:
            name, ok = W.QInputDialog.getText(
                self, "Copy run", "New run name", text=self.focus.name + "_copy"
            )
            if not ok:
                return
        if not re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9 _-]{0,90}", name):
            raise ValueError("Use letters, numbers, spaces, underscores or hyphens.")
        parent = self.workspace / "runs"
        parent.mkdir(parents=True, exist_ok=True)
        target = parent / name
        if target.exists():
            raise ValueError("A run with that name already exists.")
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            stage = Path(tmp) / "inputs"
            copy_inputs(self.focus, stage)
            if not (stage / "export_settings.json").exists():
                (stage / "export_settings.json").write_text(
                    json.dumps(
                        {"filename": "badlands.grdecl", "facies_codes": [8, 4, 1]}
                    )
                )
            stage.rename(target)
        self.refresh(target)
        self.route(0, 0)
        return target

    def edit_run(self):
        if not self.focus:
            return
        if not editable(self.focus) or self.focus in self.jobs:
            if not self.copy_run():
                return
        self.route(0, SETUP.index("Simulation parameters"))

    def start_selected(self):
        self.route(0, SETUP.index("Run model"))
        self.run_selected()

    def tree_menu(self, point):
        item = self.tree.itemAt(point)
        if not item:
            return
        self.tree.setCurrentItem(item)
        kind, _ = item.data(0, ROLE)
        menu = W.QMenu(self)
        for label, fn in (
            [
                ("Copy run…", self.copy_run),
                ("Edit run", self.edit_run),
                ("Run model", self.start_selected),
            ]
            if kind == "run"
            else [
                ("Open", lambda: self.open_tree_item(item)),
                ("New model", self.new_model),
            ]
        ):
            menu.addAction(label, lambda checked=False, fn=fn: self.attempt(fn))
        menu.exec(self.tree.viewport().mapToGlobal(point))

    def open_tree_item(self, item):
        kind, value = item.data(0, ROLE)
        if kind == "run":
            self.route(0, 0)
        if kind != "file":
            return
        path = Path(value)
        if path.suffix.lower() == ".grdecl":
            self.show_grid(path)
        elif path.suffix.lower() == ".las":
            self.route(1, 1)
            self.well_tie(path)
        else:
            self.heading.setText(path.name)
            with path.open("rb") as f:
                head = f.read(16384)
            try:
                content = head.decode("utf-8-sig")
                if "\x00" in content:
                    raise ValueError()
            except (UnicodeDecodeError, ValueError):
                content = f"{path.name}\n{path.stat().st_size:,} bytes"
            self.preview.setPlainText(content)
            self.tabs.setCurrentWidget(self.preview)

    def choose_project(self):
        path = W.QFileDialog.getExistingDirectory(
            self, "Open project folder", str(self.project.parent)
        )
        if path:
            self.project = Path(path)
            self.settings.setValue("project", path)
            self.extra = []
            self.focus = None
            self.refresh()
            self.route(0, 0)

    def open_model(self):
        path = W.QFileDialog.getExistingDirectory(
            self, "Open folder containing model.xml or design.json", str(self.project)
        )
        if path:
            folder = Path(path)
            if not any((folder / f).is_file() for f in ("model.xml", "design.json")):
                raise ValueError("Select a prepared Badlands model or study folder.")
            self.extra.append(folder)
            self.refresh(folder)

    def prepare_variant(self):
        self.refresh(self.geologic_run.save(self.workspace / "runs"))
        self.route(0, SETUP.index("Run model"))

    def prepare(self):
        self.refresh(self.editor.save(self.workspace / "runs"))
        self.route(0, SETUP.index("Run model"))

    def solver_settings(self):
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Solver settings")
        form = W.QFormLayout(dialog)
        mode = W.QComboBox()
        mode.addItems(
            ["Managed installation", "Existing WSL solver", "External Python"]
        )
        mode.setCurrentText(self.settings.value("solver_mode", "Managed installation"))
        distro = W.QLineEdit(self.settings.value("distro", DISTRIBUTION))
        wsl = W.QLineEdit(
            self.settings.value("wsl_python", LINUX_HOME + "/env/bin/python")
        )
        native = W.QLineEdit(self.settings.value("external_python", "python"))
        setup = W.QCheckBox("Allow managed solver installation or repair downloads")
        setup.setChecked(self.settings.value("allow_setup", False, type=bool))
        for label, widget in [
            ("Execution", mode),
            ("WSL distribution", distro),
            ("WSL Python", wsl),
            ("External Python", native),
            ("", setup),
        ]:
            form.addRow(label, widget)
        buttons = W.QDialogButtonBox(
            W.QDialogButtonBox.StandardButton.Ok
            | W.QDialogButtonBox.StandardButton.Cancel
        )
        form.addRow(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if dialog.exec():
            for key, val in [
                ("solver_mode", mode.currentText()),
                ("distro", distro.text()),
                ("wsl_python", wsl.text()),
                ("external_python", native.text()),
                ("allow_setup", setup.isChecked()),
            ]:
                self.settings.setValue(key, val)

    def runtime(self):
        mode = self.settings.value("solver_mode", "Managed installation")
        if mode == "Existing WSL solver":
            return dict(
                backend="wsl",
                distribution=self.settings.value("distro", DISTRIBUTION),
                python=self.settings.value(
                    "wsl_python", LINUX_HOME + "/env/bin/python"
                ),
            )
        if mode == "External Python":
            return dict(
                backend="python",
                distribution="",
                python=self.settings.value("external_python", "python"),
            )
        return None

    def start_worker(self, folder, script, args):
        if folder in self.jobs and self.jobs[folder].poll() is None:
            raise ValueError("This job is already running.")
        python = (
            Path(sys.executable).with_name("python.exe")
            if os.name == "nt"
            else Path(sys.executable)
        )
        with (folder / "studio-worker.log").open("a") as log:
            self.jobs[folder] = subprocess.Popen(
                [str(python), str(ROOT / "scripts" / script), *args],
                cwd=ROOT,
                stdout=log,
                stderr=subprocess.STDOUT,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        self.last_state = None
        self.show_status()

    def scenario(self):
        source = self.focus
        if not source or not (source / "model.xml").is_file():
            raise ValueError("Select the model to vary.")
        dialog = W.QDialog(self)
        dialog.setWindowTitle("Create scenario from " + source.name)
        form = W.QFormLayout(dialog)
        controls = {}
        for key in available_factors(source):
            widget = number(100, 1, 1000, 1)
            widget.setSuffix(" %")
            widget.setToolTip(FACTORS[key][2])
            controls[key] = widget
            form.addRow(FACTORS[key][0], widget)
        buttons = W.QDialogButtonBox(
            W.QDialogButtonBox.StandardButton.Save
            | W.QDialogButtonBox.StandardButton.Cancel
        )
        form.addRow(buttons)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        if not dialog.exec():
            return
        parent = self.workspace / "runs"
        parent.mkdir(parents=True, exist_ok=True)
        target = parent / ("scenario_" + uuid4().hex[:8])
        with tempfile.TemporaryDirectory(dir=parent) as tmp:
            staging = Path(tmp)
            copy_inputs(source, staging / "baseline")
            case = {key: widget.value() / 100 for key, widget in controls.items()}
            prepare_case(staging, dict(case=target.name, **case), staging / "scenario")
            (staging / "scenario").rename(target)
        self.refresh(target)

    def run_selected(self):
        folder = self.focus
        self.prepared.remember()
        for path, idx in self.prepared.drafts:
            if path == folder:
                title = next(name for name, page in EDITOR_PAGES.items() if page == idx)
                if title in POST:
                    self.route(1, POST.index(title))
                else:
                    self.route(0, SETUP.index(title))
                raise ValueError("Save your changes to this run before launching it.")
        if not folder or not (folder / "model.xml").is_file():
            raise ValueError("Select a prepared model.")
        if (
            any((folder / name).exists() for name in ("runner.lock", "pipeline.lock"))
            or folder in self.jobs
        ):
            raise ValueError("This job is already running.")
        # Completed and imported cases can be rerun in a fresh attempt.
        if (
            any(folder.glob("output*"))
            or not (folder / "export_settings.json").is_file()
        ):
            parent = self.workspace / "runs"
            parent.mkdir(parents=True, exist_ok=True)
            target = parent / (folder.name + "_" + uuid4().hex[:8])
            with tempfile.TemporaryDirectory(dir=parent) as tmp:
                stage = Path(tmp) / "inputs"
                copy_inputs(folder, stage)
                if not (stage / "export_settings.json").exists():
                    (stage / "export_settings.json").write_text(
                        json.dumps(
                            {"filename": "badlands.grdecl", "facies_codes": [8, 4, 1]}
                        )
                    )
                stage.rename(target)
            folder = target
            self.refresh(folder)
        args = ["--run-dir", str(folder)]
        runtime = self.runtime()
        if runtime:
            for k, v in runtime.items():
                args.extend(["--" + k, v])
        elif self.settings.value("allow_setup", False, type=bool):
            args.append("--allow-setup")
        self.start_worker(folder, "run_badlands_pipeline.py", args)

    def launch_study(self):
        folder = self.study.save(
            self.workspace / "studies",
            self.runtime(),
            self.settings.value("allow_setup", False, type=bool),
        )
        self.refresh(folder)
        self.start_worker(folder, "badlands_study.py", [str(folder)])

    def resume(self):
        if not self.focus or not (self.focus / "design.json").is_file():
            raise ValueError("Select an ensemble.")
        if (self.focus / "worker.lock").exists() or self.focus in self.jobs:
            raise ValueError("This ensemble is already running.")
        (self.focus / "cancel.request").unlink(missing_ok=True)
        self.start_worker(self.focus, "badlands_study.py", [str(self.focus)])

    def stop(self):
        if self.focus and (
            self.focus in self.jobs
            or any(
                (self.focus / f).exists()
                for f in ("pipeline.lock", "worker.lock", "runner.lock")
            )
        ):
            (self.focus / "cancel.request").touch()

    def tick(self):
        for folder, job in list(self.jobs.items()):
            if job.poll() is not None:
                del self.jobs[folder]
        self.show_status()

    def show_status(self):
        p = self.focus
        state = read_status(p) if p else {}
        ensemble = p and (p / "design.json").is_file()
        # Case results publish by atomic rename; update the table on completion.
        count = len(list(p.glob("*/result.json"))) if ensemble else 0
        stamp = (p, json.dumps(state, sort_keys=True), count, p in self.jobs)
        if stamp == self.last_state:
            return
        self.last_state = stamp
        self.title.setText(
            str(p) if p else "Select a model or study in the project explorer."
        )
        self.status.setText(
            " · ".join(
                filter(
                    None,
                    [
                        state.get(
                            "status", "Starting" if p in self.jobs else "Prepared"
                        )
                        if p
                        else "",
                        state.get("stage"),
                        state.get("error"),
                    ],
                )
            )
        )
        self.riskbox.hide()
        self.samples = None
        self.table.clear()
        self.table.setRowCount(0)
        self.table.setColumnCount(0)
        self.progress.setVisible(bool(ensemble))
        if not p:
            return
        if ensemble:
            plan = json.loads((p / "design.json").read_text())
            frame = results(p, plan)
            self.progress.setRange(0, len(frame))
            self.progress.setValue(count)
            cols = [
                k
                for k in [
                    "case",
                    "status",
                    *RESPONSES,
                    *[k for k in frame if k.startswith("calc_")],
                    "error",
                ]
                if k in frame
            ]
            self.fill_table(
                [RESPONSES.get(k, k) for k in cols], frame[cols].fillna("").values
            )
            if plan["method"] == SAMPLE and count == len(frame):
                self.samples = frame.loc[
                    (frame.case != "reference") & (frame.status == "completed")
                ]
                self.response_picker.clear()
                for k in cols:
                    if k in RESPONSES or k.startswith("calc_"):
                        self.response_picker.addItem(RESPONSES.get(k, k), k)
                self.riskbox.show()
                self.update_risk()
        else:
            import xml.etree.ElementTree as ET

            tree = ET.parse(p / "model.xml")
            self.fill_table(
                ["Model input", "Value"],
                [
                    (tag, node.text)
                    for tag in (
                        "grid/demfile",
                        "time/start",
                        "time/end",
                        "time/maxdt",
                        "strata/laytime",
                        "time/display",
                        "sea/curve",
                        "precipitation/rain/rval",
                        "sp_law/erodibility",
                        "creep/cmarine",
                    )
                    if (node := tree.find(tag)) is not None
                ],
            )

    def fill_table(self, columns, rows):
        self.table.setColumnCount(len(columns))
        self.table.setHorizontalHeaderLabels(columns)
        self.table.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, val in enumerate(row):
                self.table.setItem(
                    i,
                    j,
                    W.QTableWidgetItem(
                        f"{val:.5g}" if isinstance(val, float) else str(val)
                    ),
                )
        self.table.resizeColumnsToContents()

    def open_export(self):
        if not self.focus:
            raise ValueError("Select a run first.")
        folder = self.focus
        if (folder / "design.json").is_file() and self.table.currentRow() >= 0:
            case = folder / self.table.item(self.table.currentRow(), 0).text()
            if (case / "result.json").exists():
                folder = case / json.loads((case / "result.json").read_text())["folder"]
        self.choose_grid(folder)

    def choose_grid(self, folder=None):
        path, _ = W.QFileDialog.getOpenFileName(
            self,
            "Open corner-point grid",
            str(folder or self.project),
            "GRDECL (*.grdecl);;All files (*)",
        )
        if path:
            self.show_grid(path)

    def load_grid(self, path):
        self.viewer.open_grid(path, self.project)
        if self.tie is not None:
            self.calibration.layout().removeWidget(self.tie)
            self.tie.deleteLater()
            self.tie = None

    def show_grid(self, path):
        self.load_grid(path)
        self.route(1, 2)

    def calibration_grid(self):
        path, _ = W.QFileDialog.getOpenFileName(
            self,
            "Select calibration grid",
            str(self.focus or self.project),
            "GRDECL (*.grdecl)",
        )
        if path:
            self.load_grid(path)
            self.route(1, 1)

    def well_tie(self, path=None):
        if self.viewer.grid is None:
            self.calibration_grid()
            if self.viewer.grid is None:
                return
        if not path:
            path, _ = W.QFileDialog.getOpenFileName(
                self, "Open vertical well log", str(self.project), "LAS (*.las)"
            )
        if path:
            from badlands_well_tie import WellTie

            widget = WellTie(self.calibration, self.viewer, str(path))
            widget.setWindowFlags(C.Qt.WindowType.Widget)
            if self.tie:
                self.calibration.layout().removeWidget(self.tie)
                self.tie.deleteLater()
            self.tie = widget
            self.calibration.layout().insertWidget(2, widget, 1)
            self.route(1, 1)
            widget.show()

    def closeEvent(self, event):
        self.prepared.remember()
        if (
            self.prepared.drafts
            and W.QMessageBox.question(
                self,
                "Close Studio",
                "Discard unsaved run edits and close?",
                W.QMessageBox.StandardButton.Discard
                | W.QMessageBox.StandardButton.Cancel,
                W.QMessageBox.StandardButton.Cancel,
            )
            != W.QMessageBox.StandardButton.Discard
        ):
            event.ignore()
            return
        self.timer.stop()
        self.viewer.plot.close()
        super().closeEvent(event)


if __name__ == "__main__":
    app = W.QApplication(sys.argv)
    app.setStyle("Fusion")
    window = Studio()
    window.show()
    sys.exit(app.exec())
