"""Run the GRDECL-capable DFM Generator and persist its status/logs."""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import threading
import time
from datetime import UTC, datetime
from pathlib import Path

TERMINAL_STATES = {"completed", "failed"}
STATUS_WRITE_INTERVAL_SECONDS = 0.5


def utc_now() -> str:
    return datetime.now(UTC).isoformat()


def write_status(path: Path, **values: object) -> None:
    """Merge ``values`` into the JSON status file and replace it atomically.

    The dashboard polls this file while the runner rewrites it, so the new
    content is written to a sibling temporary file first and then moved over
    the original with ``os.replace`` to avoid readers seeing partial JSON.
    """
    current: dict[str, object] = {}
    if path.exists():
        try:
            loaded = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded = {}
        if isinstance(loaded, dict):
            current = loaded
    current.update(values)
    temporary = path.with_name(f"{path.name}.{os.getpid()}.tmp")
    temporary.write_text(json.dumps(current, indent=2) + "\n", encoding="utf-8")
    os.replace(temporary, path)


class StatusWriter:
    """Throttle progress updates while always writing terminal states."""

    def __init__(self, path: Path, interval: float = STATUS_WRITE_INTERVAL_SECONDS) -> None:
        self.path = path
        self.interval = interval
        self._last_write = float("-inf")

    def update(self, force: bool = False, **values: object) -> bool:
        now = time.monotonic()
        if not force and values.get("status") not in TERMINAL_STATES and now - self._last_write < self.interval:
            return False
        write_status(self.path, **values)
        self._last_write = now
        return True


def resolve_executable(executable: Path) -> Path:
    resolved = executable.expanduser().resolve()
    if not resolved.is_file():
        raise FileNotFoundError(f"DFM Generator executable not found: {resolved}")
    return resolved


def run_generator(
    executable: Path,
    config: Path,
    run_dir: Path,
    timeout: float | None = None,
    status_interval: float = STATUS_WRITE_INTERVAL_SECONDS,
) -> int:
    run_dir = run_dir.resolve()
    run_dir.mkdir(parents=True, exist_ok=True)
    status = StatusWriter(run_dir / "run_status.json", status_interval)
    log = run_dir / "dfn_generator.log"
    status.update(
        force=True,
        status="running",
        started_utc=utc_now(),
        executable=str(executable),
        config=str(config),
        stage="Starting DFN Generator",
    )
    process: subprocess.Popen[str] | None = None
    timed_out = threading.Event()
    timer: threading.Timer | None = None
    returncode = 1
    final: dict[str, object] = {}
    try:
        resolved = resolve_executable(executable)
        # Stream stdout line-by-line so the dashboard can show useful live progress
        # rather than appearing frozen for longer fracture-model runs.
        with log.open("w", encoding="utf-8", newline="\n") as handle:
            process = subprocess.Popen(
                [str(resolved), str(config)],
                cwd=run_dir,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                encoding="utf-8",
                errors="replace",
                bufsize=1,
            )
            if process.stdout is None:
                raise RuntimeError("DFM Generator stdout pipe was not created")
            if timeout is not None and timeout > 0:

                def expire() -> None:
                    timed_out.set()
                    if process is not None and process.poll() is None:
                        process.kill()

                timer = threading.Timer(timeout, expire)
                timer.daemon = True
                timer.start()
            for line in process.stdout:
                handle.write(line)
                handle.flush()
                message = line.strip()
                if message:
                    status.update(status="running", stage=message, last_log_utc=utc_now())
            returncode = process.wait()
        if timed_out.is_set():
            returncode = returncode if returncode != 0 else 1
            final = {"status": "failed", "stage": f"Timed out after {timeout:g} s", "error": "timeout"}
        elif returncode == 0:
            final = {"status": "completed", "stage": "Completed"}
        else:
            final = {"status": "failed", "stage": "Failed"}
    except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
        returncode = returncode if returncode not in (0, None) else 1
        final = {"status": "failed", "stage": "Failed", "error": f"{type(exc).__name__}: {exc}"}
    finally:
        # Any other exception (or Ctrl+C) still leaves a terminal status and no orphan.
        if timer is not None:
            timer.cancel()
        if process is not None and process.poll() is None:
            process.kill()
            process.wait()
        if not final:
            final = {"status": "failed", "stage": "Failed", "error": "interrupted"}
        status.update(
            force=True,
            **final,
            returncode=returncode,
            completed_utc=utc_now(),
            log=str(log),
        )
    return returncode


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Run DFMGenerator_GRDECL.exe and write dashboard-readable status.")
    parser.add_argument("--executable", type=Path, required=True)
    parser.add_argument("--config", type=Path, required=True)
    parser.add_argument("--run-dir", type=Path, required=True)
    parser.add_argument(
        "--timeout",
        type=float,
        default=None,
        help="Optional wall-clock limit in seconds; the generator is killed and the run marked failed when exceeded.",
    )
    args = parser.parse_args(argv)
    return run_generator(args.executable, args.config, args.run_dir, timeout=args.timeout)


if __name__ == "__main__":
    raise SystemExit(main())
