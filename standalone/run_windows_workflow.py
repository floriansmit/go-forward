"""Interactive Windows launcher; scientific dependencies live in a local venv."""

from __future__ import annotations

import re
import subprocess
import sys
import venv
from datetime import datetime
from pathlib import Path
from uuid import uuid4


def run_command(command, cwd):
    subprocess.run([str(value) for value in command], cwd=cwd, check=True)


def choose(prompt, choices, default):
    while True:
        answer = input(prompt).strip() or default
        if answer in choices:
            return choices[answer]
        print("Please select " + " or ".join(choices) + ".")


def run_workflow(root):
    root = Path(root).resolve()
    scripts = (
        root
        if (root / "convert_resqml_to_grdecl.py").is_file()
        else root.parent / "scripts"
    )
    for path in [
        scripts / "convert_resqml_to_grdecl.py",
        scripts / "compress_grdecl.py",
        root / "requirements.txt",
    ]:
        if not path.is_file():
            raise ValueError(
                f"Required file missing: {path}. Extract the complete ZIP before running."
            )
    job = root / "job"
    horizons = job / "horizons"
    simulations = job / "simulations"
    if not horizons.is_dir() or not simulations.is_dir():
        raise ValueError(
            f"Put the two horizons in {horizons} and EPC/HDF files in {simulations}."
        )
    surfaces = [
        p
        for p in horizons.iterdir()
        if p.is_file()
        and p.suffix.lower() in {".dat", ".zmap", ".grd", ".xyz", ".csv", ".txt"}
    ]
    if len(surfaces) != 2:
        raise ValueError(
            f"Exactly two horizon files are required in {horizons}; found {len(surfaces)}."
        )
    if not any(
        p.is_file() and p.suffix.lower() == ".epc" for p in simulations.iterdir()
    ):
        raise ValueError(
            f"No EPC files found in {simulations}. Add EPC files with their HDF companions."
        )
    print("RESQML to present-day-depth GRDECL")
    print(f"Inputs: {job}")
    print("Top and base will be determined from horizon depths.")
    while True:
        name = input("Grid base name [model]: ").strip() or "model"
        if not re.search(r'[<>:"/\\|?*\x00-\x1f]', name) and not name.endswith("."):
            break
        print("Use a name without path separators or invalid filename characters.")
    unit = choose(
        "Horizon X/Y/Z units: 1 = metres, 2 = feet [1]: ", {"1": "m", "2": "ft"}, "1"
    )
    z_up = choose(
        "Horizon Z: 1 = depth positive downward, 2 = elevation positive upward [1]: ",
        {"1": False, "2": True},
        "1",
    )
    archive_format = choose(
        "Archive: 1 = ZIP, 2 = smaller TAR.XZ [1]: ", {"1": "zip", "2": "tar.xz"}, "1"
    )
    environment = root / ".venv"
    python = environment / "Scripts/python.exe"
    print(
        "\nStep 1/3: Setting up Python dependencies (internet needed on first use)...",
        flush=True,
    )
    if not environment.exists():
        venv.EnvBuilder(with_pip=True).create(environment)
    if not python.is_file():
        raise ValueError(
            f"The Python environment is incomplete: {environment}. Rename that folder and try again."
        )
    run_command(
        [
            python,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "-r",
            root / "requirements.txt",
        ],
        root,
    )
    # Every double-click run has its own output folder; existing results stay intact.
    run_folder = (
        job
        / "output"
        / ("run_" + datetime.now().strftime("%Y%m%d_%H%M%S") + "_" + uuid4().hex[:6])
    )
    output = run_folder / "grdecl"
    print("\nStep 2/3: Converting simulations...", flush=True)
    command = [
        python,
        scripts / "convert_resqml_to_grdecl.py",
        "--project",
        job,
        "--name",
        name,
        "--horizon-unit",
        unit,
        "--output",
        output,
    ]
    if z_up:
        command.append("--z-up")
    run_command(command, root)
    print("\nStep 3/3: Compressing output...", flush=True)
    run_command(
        [python, scripts / "compress_grdecl.py", output, "--format", archive_format],
        root,
    )
    archive = run_folder / ("grdecl." + archive_format)
    print(f"\nFinished. Upload this archive: {archive}", flush=True)
    print(f"Uncompressed grids: {output}", flush=True)
    return archive


def main():
    try:
        if sys.version_info < (3, 12):  # noqa: UP036 - standalone users may have older Python
            raise ValueError("Python 3.12 or newer is required.")
        run_workflow(Path(__file__).resolve().parent)
    except subprocess.CalledProcessError as exc:
        print(
            f"\nWorkflow stopped: a step failed with exit code {exc.returncode}. See its error above. Later steps were not run.",
            file=sys.stderr,
            flush=True,
        )
        return 1
    except (ValueError, OSError, EOFError) as exc:
        print(f"\nWorkflow stopped: {exc}", file=sys.stderr, flush=True)
        return 1
    except KeyboardInterrupt:
        print("\nWorkflow cancelled.", file=sys.stderr, flush=True)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
