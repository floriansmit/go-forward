"""Windows launcher prompts, failure handling and actual CMD bootstrap."""

import subprocess
import sys
from pathlib import Path

import pytest

from standalone import run_windows_workflow as workflow


def bundle(tmp_path):
    root = tmp_path / "bundle with spaces & symbols"
    root.mkdir()
    for name in (
        "convert_resqml_to_grdecl.py",
        "compress_grdecl.py",
        "requirements.txt",
    ):
        (root / name).write_text("", encoding="utf-8")
    (root / "job/horizons").mkdir(parents=True)
    (root / "job/simulations").mkdir()
    for name in ("top.xyz", "base.xyz"):
        (root / "job/horizons" / name).write_text("", encoding="utf-8")
    (root / "job/simulations/bulk.epc").write_text("", encoding="utf-8")
    return root


def fake_environment(monkeypatch):
    created = []

    class Builder:
        def __init__(self, **kwargs):
            assert kwargs == {"with_pip": True}

        def create(self, path):
            created.append(path)
            python = path / "Scripts/python.exe"
            python.parent.mkdir(parents=True)
            python.touch()

    monkeypatch.setattr(workflow.venv, "EnvBuilder", Builder)
    return created


def test_double_click_workflow_installs_converts_compresses_and_reuses_env(
    tmp_path, monkeypatch
):
    root = bundle(tmp_path)
    created = fake_environment(monkeypatch)
    answers = iter(["A&B model", "2", "2", "2", "", "", "", ""])
    monkeypatch.setattr("builtins.input", lambda prompt: next(answers))
    commands = []
    monkeypatch.setattr(
        workflow, "run_command", lambda command, cwd: commands.append(command)
    )
    archive = workflow.run_workflow(root)
    assert len(commands) == 3
    assert commands[0][1:4] == ["-m", "pip", "install"]
    conversion = commands[1]
    assert conversion[conversion.index("--name") + 1] == "A&B model"
    assert conversion[conversion.index("--horizon-unit") + 1] == "ft"
    assert "--z-up" in conversion
    assert commands[2][-1] == "tar.xz"
    assert archive.suffixes == [".tar", ".xz"]
    second = workflow.run_workflow(root)
    assert archive != second and second.name == "grdecl.zip"
    assert len(created) == 1
    assert commands[4][commands[4].index("--name") + 1] == "model"


@pytest.mark.parametrize("failure_step", [1, 2, 3])
def test_failed_step_stops_workflow(tmp_path, monkeypatch, failure_step):
    root = bundle(tmp_path)
    fake_environment(monkeypatch)
    monkeypatch.setattr("builtins.input", lambda prompt: "")
    monkeypatch.setattr(workflow, "__file__", str(root / "run_windows_workflow.py"))
    commands = []

    def run(command, cwd):
        commands.append(command)
        if len(commands) == failure_step:
            raise subprocess.CalledProcessError(7, command)

    monkeypatch.setattr(workflow, "run_command", run)
    assert workflow.main() == 1
    assert len(commands) == failure_step


@pytest.mark.skipif(sys.platform != "win32", reason="Windows BAT bootstrap")
def test_actual_batch_bootstrap_handles_spaces_and_keeps_error_status(tmp_path):
    root = tmp_path / "bundle with spaces & symbols"
    root.mkdir()
    sources = Path(__file__).resolve().parents[1] / "standalone"
    for name in ("Run_conversion.bat", "run_windows_workflow.py"):
        (root / name).write_bytes((sources / name).read_bytes())
    # The missing input scripts must be reported by Python, confirming that
    # CMD found Python and launched the helper from the correct folder.
    result = subprocess.run(
        ["cmd.exe", "/d", "/c", "Run_conversion.bat"],
        cwd=root,
        input="\n",
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    assert result.returncode == 1
    assert "Required file missing" in result.stderr
    assert "workflow did not finish" in result.stdout
