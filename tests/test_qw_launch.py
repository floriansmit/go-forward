"""Quick-win regression tests for the DFN runner, desktop launcher and dashboard starter."""

from __future__ import annotations

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest
import run_dfn_generator as runner

ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, path: Path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


launcher = load_module("desktop_launcher_qw", ROOT / "packaging" / "desktop_launcher.py")
run_dashboard = load_module("run_dashboard_qw", ROOT / "run_dashboard.py")


def read_status(run_dir: Path) -> dict:
    return json.loads((run_dir / "run_status.json").read_text(encoding="utf-8"))


def test_missing_executable_writes_terminal_failed_status(tmp_path):
    run_dir = tmp_path / "run"
    code = runner.main(["--executable", str(tmp_path / "missing.exe"), "--config", "cfg.txt", "--run-dir", str(run_dir)])
    status = read_status(run_dir)
    assert code != 0
    assert status["status"] == "failed"
    assert "FileNotFoundError" in status["error"]
    assert "completed_utc" in status
    assert not list(run_dir.glob("*.tmp"))


def test_successful_run_streams_utf8_log_and_completes(tmp_path):
    # The python interpreter is a real executable file and treats the "config" as a script.
    script = tmp_path / "echo_config.py"
    script.write_text("print('fracture set 1 \\u00e6\\u00f8\\u00e5')\nprint('done')\n", encoding="utf-8")
    run_dir = tmp_path / "run"
    code = runner.run_generator(Path(sys.executable), script, run_dir)
    status = read_status(run_dir)
    assert code == 0
    assert status["status"] == "completed"
    assert status["returncode"] == 0
    assert Path(status["log"]).read_text(encoding="utf-8").splitlines()[-1] == "done"


def test_nonzero_exit_is_failed(tmp_path):
    script = tmp_path / "fail_config.py"
    script.write_text("import sys\nprint('boom')\nsys.exit(3)\n", encoding="utf-8")
    run_dir = tmp_path / "run"
    assert runner.run_generator(Path(sys.executable), script, run_dir) == 3
    status = read_status(run_dir)
    assert status["status"] == "failed"
    assert status["returncode"] == 3


def test_timeout_kills_process_and_marks_failed(tmp_path):
    script = tmp_path / "slow_config.py"
    script.write_text("import time\nprint('start', flush=True)\ntime.sleep(30)\n", encoding="utf-8")
    run_dir = tmp_path / "run"
    code = runner.run_generator(Path(sys.executable), script, run_dir, timeout=1.0)
    status = read_status(run_dir)
    assert code != 0
    assert status["status"] == "failed"
    assert status["error"] == "timeout"


def test_write_status_merges_and_replaces_atomically(tmp_path):
    path = tmp_path / "run_status.json"
    path.write_text("{not json", encoding="utf-8")
    runner.write_status(path, status="running", launcher_pid=12)
    runner.write_status(path, stage="x")
    assert read_status(tmp_path) == {"status": "running", "launcher_pid": 12, "stage": "x"}
    assert not list(tmp_path.glob("*.tmp"))


def test_status_writer_throttles_progress_but_not_terminal_states(tmp_path):
    writer = runner.StatusWriter(tmp_path / "run_status.json", interval=3600)
    assert writer.update(status="running", stage="a")
    assert not writer.update(status="running", stage="b")
    assert read_status(tmp_path)["stage"] == "a"
    assert writer.update(status="failed", stage="c")
    assert read_status(tmp_path)["stage"] == "c"


def test_taskkill_uses_absolute_system32_path(monkeypatch):
    monkeypatch.setenv("SystemRoot", r"C:\Windows")
    path = Path(launcher.taskkill_executable())
    assert path.is_absolute()
    assert path.parts[-2:] == ("System32", "taskkill.exe")


class FakeProcess:
    pid = 4242

    def __init__(self, stubborn: bool) -> None:
        self.stubborn = stubborn
        self.killed = False
        self.terminated = False
        self.waits = 0

    def poll(self):
        return 0 if self.killed else None

    def terminate(self):
        self.terminated = True

    def wait(self, timeout=None):
        self.waits += 1
        if self.stubborn and not self.killed:
            raise subprocess.TimeoutExpired("worker", timeout)
        return 0

    def kill(self):
        self.killed = True


def test_stop_process_tree_escalates_to_kill_on_timeout(monkeypatch):
    calls = []
    monkeypatch.setattr(launcher.subprocess, "run", lambda command, **kwargs: calls.append(command))
    process = FakeProcess(stubborn=True)
    launcher.stop_process_tree(process, timeout=0.01)
    assert calls and calls[0][0].lower().endswith("taskkill.exe") and Path(calls[0][0]).is_absolute()
    assert process.terminated and process.killed


def test_stop_process_tree_ignores_finished_process(monkeypatch):
    monkeypatch.setattr(launcher.subprocess, "run", lambda *a, **k: pytest.fail("taskkill must not run"))
    launcher.stop_process_tree(None)
    done = FakeProcess(stubborn=False)
    done.killed = True
    launcher.stop_process_tree(done)


def test_serve_enables_xsrf_and_cors(monkeypatch, tmp_path):
    captured = {}

    class FakeCli:
        @staticmethod
        def main():
            captured["argv"] = list(launcher.sys.argv)
            return 0

    import streamlit.web

    monkeypatch.setattr(streamlit.web, "cli", FakeCli, raising=False)
    monkeypatch.setitem(sys.modules, "streamlit.web.cli", FakeCli)
    monkeypatch.setattr(launcher.sys, "argv", [])
    assert launcher.serve(tmp_path, "8600") == 0
    argv = captured["argv"]
    assert "--server.address=127.0.0.1" in argv
    assert "--server.enableXsrfProtection=true" in argv
    assert "--server.enableCORS=true" in argv


def test_run_dashboard_binds_localhost_and_forwards_args():
    command = run_dashboard.build_command(["--server.port", "9000"])
    joined = " ".join(command)
    assert "--server.address 127.0.0.1" in joined
    assert "--browser.gatherUsageStats false" in joined
    assert "--server.enableXsrfProtection true" in joined
    assert "--server.enableCORS true" in joined
    assert command[-2:] == ["--server.port", "9000"]


def test_spec_disables_upx_and_drops_unused_scipy():
    spec = (ROOT / "packaging" / "go_forward.spec").read_text(encoding="utf-8")
    assert '"scipy"' not in spec
    assert spec.count("upx=False") == 3
