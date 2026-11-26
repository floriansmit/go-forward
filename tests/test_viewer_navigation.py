"""Exercise real browser gestures (skipped if no browser is installed)."""

import os
import socket
import subprocess
import sys
import time
from pathlib import Path
from urllib.error import URLError
from urllib.request import urlopen

import numpy as np
import pytest


def test_shared_3d_navigation_and_camera_persistence(tmp_path):
    playwright = pytest.importorskip("playwright.sync_api")
    root = Path(__file__).resolve().parents[1]
    app = tmp_path / "navigation.py"
    app.write_text(
        f"""import sys
sys.path.insert(0, {str(root / "dashboard")!r})
import streamlit as st
import plotly.graph_objects as go
from grid_plot import grid_plot
version = st.slider("Geometry", 1, 5, 1)
fig = go.Figure(go.Scatter3d(x=[0,1,0,1],y=[0,0,1,1],z=[0,1,1,0],mode="markers"))
fig.update_layout(height=500,title=f"Geometry {{version}}",scene={{"aspectmode":"cube","camera":{{"eye":{{"x":1.3,"y":-1.6,"z":.8}},"up":{{"x":0,"y":0,"z":1}}}}}})
grid_plot(fig,key="camera_test",revision="same_dataset")
""",
        encoding="utf-8",
    )
    with playwright.sync_playwright() as p:
        try:
            browser = p.chromium.launch(
                channel="msedge" if os.name == "nt" else None, headless=True
            )
        except playwright.Error:
            pytest.skip(
                "Install a Playwright browser to run interactive navigation checks"
            )
        with socket.socket() as sock:
            sock.bind(("127.0.0.1", 0))
            port = sock.getsockname()[1]
        server = subprocess.Popen(
            [
                sys.executable,
                "-m",
                "streamlit",
                "run",
                str(app),
                "--server.headless=true",
                f"--server.port={port}",
                "--browser.gatherUsageStats=false",
            ],
            cwd=root,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        try:
            url = f"http://localhost:{port}"
            for _ in range(200):
                try:
                    with urlopen(url + "/_stcore/health", timeout=1) as response:
                        if response.status == 200:
                            break
                except (URLError, TimeoutError):
                    time.sleep(0.1)
            page = browser.new_page(viewport={"width": 1300, "height": 1000})
            errors = []
            page.on("pageerror", lambda error: errors.append(str(error)))
            page.goto(url)
            ready = "document.querySelector('.grid-plot')?._fullLayout?.scene?._scene?.glplot"
            page.wait_for_function(ready, timeout=60000)
            plot = page.locator(".grid-plot:visible").last

            def camera():
                return plot.evaluate("(el)=>el._fullLayout.scene._scene.getCamera()")

            def wait_camera(expression):
                page.wait_for_function(
                    '(test)=>{const c=document.querySelector(".grid-plot")._fullLayout.scene._scene.getCamera(); return new Function("c", "return "+test)(c)}',
                    arg=expression,
                    timeout=5000,
                )

            def drag(button):
                box = plot.locator("canvas:visible").last.bounding_box()
                x, y = box["x"] + box["width"] / 2, box["y"] + box["height"] / 2
                page.mouse.move(x, y)
                page.mouse.down(button=button)
                page.mouse.move(x + 60, y + 30, steps=20)
                page.mouse.up(button=button)

            before = camera()
            drag("left")
            wait_camera(f"Math.abs(c.eye.x-({before['eye']['x']})) > .001")
            assert before["eye"] != camera()["eye"]
            before = camera()
            drag("middle")
            wait_camera(f"Math.abs(c.center.x-({before['center']['x']})) > .001")
            after = camera()
            np.testing.assert_allclose(
                list(before["up"].values()), list(after["up"].values()), atol=1e-10
            )
            np.testing.assert_allclose(
                np.array(list(before["eye"].values()))
                - list(before["center"].values()),
                np.array(list(after["eye"].values())) - list(after["center"].values()),
                atol=1e-10,
            )
            page.get_by_role("button", name="Reset camera", exact=True).click()
            wait_camera("Math.abs(c.eye.x-1.3)<1e-9 && Math.abs(c.center.x)<1e-9")
            page.get_by_role("button", name="Top", exact=True).click()
            wait_camera("Math.abs(c.eye.x)<1e-9 && c.eye.z>2")
            page.get_by_role("button", name="Front", exact=True).click()
            wait_camera("Math.abs(c.eye.z)<1e-9 && c.eye.y< -2")
            assert page.get_by_text("Orthographic", exact=True).count() == 0
            box = plot.locator("canvas:visible").last.bounding_box()
            page.mouse.move(box["x"] + box["width"] / 2, box["y"] + box["height"] / 2)
            before = camera()
            page.mouse.wheel(0, -250)
            wait_camera(f"Math.abs(c.eye.y-({before['eye']['y']})) > .001")
            page.wait_for_function(
                """() => {
                const camera=document.querySelector('.grid-plot')._fullLayout.scene._scene.getCamera();
                const key=Object.keys(sessionStorage).find(k=>k.includes('camera_test'));
                const saved=key && JSON.parse(sessionStorage.getItem(key));
                return saved && Math.abs(saved.eye.y-camera.eye.y)<1e-9;
            }""",
                timeout=5000,
            )
            before = camera()
            page.get_by_role("slider").focus()
            page.keyboard.press("ArrowRight")
            page.wait_for_function(
                "document.querySelector('.grid-plot')?._fullLayout?.title?.text==='Geometry 2'",
                timeout=60000,
            )
            after = camera()
            for vector in ("eye", "up", "center"):
                np.testing.assert_allclose(
                    list(before[vector].values()),
                    list(after[vector].values()),
                    atol=1e-9,
                )
            assert after["projection"]["type"] == "perspective"
            assert not errors
        finally:
            browser.close()
            server.terminate()
            server.wait(timeout=10)
