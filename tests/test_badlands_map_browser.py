import json
import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.request import urlopen

import numpy as np
import pytest


def test_draw_and_prepare_model_in_browser(tmp_path):
    pw = pytest.importorskip("playwright.sync_api")
    root = Path(__file__).resolve().parents[1]
    project = tmp_path / "data" / "Draw_siliciclastics"
    project.mkdir(parents=True)
    (project / "project_config.json").write_text(
        json.dumps({"workflow_profile": "Siliciclastics"})
    )
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    with pw.sync_playwright() as driver:
        try:
            browser = driver.chromium.launch(
                channel="msedge" if os.name == "nt" else None, headless=True
            )
        except pw.Error:
            pytest.skip("A Playwright browser is required")
        process = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                "dashboard/streamlit_app.py",
                "--server.headless=true",
                f"--server.port={port}",
            ],
            cwd=root,
            env={
                **os.environ,
                "GO_FORWARD_DATA_ROOT": str(tmp_path / "data"),
                "GO_FORWARD_RUNTIME_HOME": str(tmp_path / "runtime"),
            },
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )
        try:
            url = f"http://127.0.0.1:{port}"
            for _ in range(150):
                try:
                    urlopen(url + "/_stcore/health", timeout=1).close()
                    break
                except OSError:
                    time.sleep(0.15)
            page = browser.new_page(viewport={"width": 1500, "height": 1200})
            page.goto(url)
            page.get_by_role("tab", name="FSM · pyBadlands", exact=True).click(
                timeout=60000
            )
            page.get_by_role("tab", name="Structural evolution", exact=True).click()

            def paint(checkbox, tool, value):
                page.get_by_text(checkbox, exact=True).click()
                ui = page.locator(".map-tools:visible").nth(
                    0 if tool == "Brush set" else 1
                )
                ui.locator("select").select_option(tool)
                ui.locator("[name=value]").fill(str(value))
                ui.locator("canvas").click(position={"x": 120, "y": 110})
                ui.get_by_role("button", name="Apply to map").click()
                page.get_by_text("1 applied operations", exact=False).last.wait_for()

            paint("Edit initial surface on map", "Brush set", 1234)
            page.get_by_role("button", name="Undo", exact=True).click()
            page.get_by_role("button", name="Redo", exact=True).click()
            page.get_by_text("1 applied operations", exact=False).wait_for()
            paint("Edit interval subsidence rate on map", "Interpolate picks", 2000)
            page.get_by_text(
                "1 applied operations · values in m/Myr", exact=True
            ).wait_for()
            page.get_by_role("button", name="Prepare run").click(timeout=5000)
            page.get_by_text("Run status", exact=True).wait_for(timeout=30000)
            run = next((project / "FSM pyBadlands" / "runs").glob("badlands_fsm_*"))
            assert np.loadtxt(run / "dem.csv")[:, 2].max() == pytest.approx(1234)
            np.testing.assert_allclose(np.loadtxt(run / "displacement_1.csv"), -10000.0)
        finally:
            process.terminate()
            process.wait(10)
            browser.close()
