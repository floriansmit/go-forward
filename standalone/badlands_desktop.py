"""Native Windows shell for the Badlands workflow and PyVista grid inspection."""
import os
import socket
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
os.environ["QT_API"] = "pyside6"
# Composite the embedded editor in software on Windows. Some graphics drivers
# otherwise present a black Qt WebEngine surface even after the form has loaded.
if sys.platform == "win32":
    os.environ.setdefault("QT_QUICK_BACKEND", "software")

from PySide6 import QtCore as C, QtWidgets as W
from PySide6.QtWebEngineWidgets import QWebEngineView
from badlands_viewer import GridViewer


class Studio(W.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Badlands Studio")
        self.resize(1340, 900)
        self.settings = C.QSettings("GO-Forward", "Badlands Studio")
        default = Path.home() / "GO-Forward" / "data" / "Badlands_siliciclastics"
        self.project = Path(self.settings.value("project", str(default)))
        self.session = tempfile.TemporaryDirectory(prefix="badlands-studio-")
        self.request = Path(self.session.name) / "viewer.txt"
        self.server = None
        self.tabs = W.QTabWidget()
        self.web = QWebEngineView()
        self.web.page().profile().downloadRequested.connect(self.download)
        self.viewer = GridViewer()
        self.tabs.addTab(self.web, "Model setup, runs and risk")
        self.tabs.addTab(self.viewer, "3D results")
        self.setCentralWidget(self.tabs)
        bar = self.addToolBar("Project")
        bar.setMovable(False)
        bar.addAction("Open project folder…", self.choose_project)
        bar.addAction("Open GRDECL…", self.choose_grid)
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.poll)
        self.start_project()
        self.timer.start(400)

    def download(self, item):
        destination, _ = W.QFileDialog.getSaveFileName(self, "Save export", item.downloadFileName())
        if destination:
            target = Path(destination)
            item.setDownloadDirectory(str(target.parent))
            item.setDownloadFileName(target.name)
            item.accept()

    def choose_project(self):
        path = W.QFileDialog.getExistingDirectory(self, "Open a Badlands project folder", str(self.project.parent))
        if path:
            self.project = Path(path)
            self.settings.setValue("project", path)
            self.start_project()

    def start_project(self):
        self.stop_server()
        self.project.mkdir(parents=True, exist_ok=True)
        self.request.unlink(missing_ok=True)
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        self.url = f"http://127.0.0.1:{port}"
        self.ready = False
        self.started = time.monotonic()
        self.web.setHtml("<h3>Opening Badlands workspace…</h3>")
        self.statusBar().showMessage(str(self.project))
        env = dict(os.environ, BADLANDS_STUDIO_PROJECT=str(self.project), BADLANDS_STUDIO_REQUEST=str(self.request))
        self.log = self.project / "badlands-studio.log"
        with self.log.open("a", encoding="utf-8") as log:
            self.server = subprocess.Popen(
                [str(Path(sys.executable).with_name("python.exe")), "-E", "-s", "-m", "streamlit", "run",
                 str(ROOT / "standalone/badlands_workspace.py"), "--server.headless=true",
                 "--server.address=127.0.0.1", f"--server.port={port}", "--server.fileWatcherType=none",
                 "--browser.gatherUsageStats=false", "--server.maxUploadSize=2050"],
                cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW,
            )
        self.tabs.setCurrentWidget(self.web)

    def poll(self):
        if not self.ready and self.server:
            if self.server.poll() is not None or time.monotonic() - self.started > 100:
                self.ready = True
                self.web.setHtml("<h3>Could not open the model workspace.</h3>")
                self.statusBar().showMessage(str(self.log))
                return
            try:
                with urllib.request.urlopen(self.url + "/_stcore/health", timeout=0.15) as result:
                    if result.status == 200:
                        self.ready = True
                        self.web.load(C.QUrl(self.url))
            except OSError:
                pass
        if self.request.exists():
            path = self.request.read_text(encoding="utf-8")
            self.request.unlink(missing_ok=True)
            self.show_grid(path)

    def choose_grid(self):
        path, _ = W.QFileDialog.getOpenFileName(self, "Open Badlands result", str(self.project), "GRDECL grids (*.grdecl);;All files (*)")
        if path:
            self.show_grid(path)

    def show_grid(self, path):
        try:
            self.viewer.open_grid(path, self.project)
            self.tabs.setCurrentWidget(self.viewer)
        except (ValueError, KeyError, OSError, RuntimeError) as error:
            W.QMessageBox.warning(self, "Could not open grid", str(error))

    def stop_server(self):
        if self.server and self.server.poll() is None:
            self.server.terminate()
            self.server.wait(timeout=10)

    def closeEvent(self, event):
        self.timer.stop()
        self.stop_server()
        self.viewer.plot.close()
        self.session.cleanup()
        super().closeEvent(event)


if __name__ == "__main__":
    app = W.QApplication(sys.argv)
    try:
        window = Studio()
        window.show()
        sys.exit(app.exec())
    except Exception as error:
        W.QMessageBox.critical(None, "Badlands Studio could not start", str(error))
        raise
