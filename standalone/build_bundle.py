"""Build a shareable standalone converter ZIP from the maintained source files."""

import argparse
import zipfile
from pathlib import Path


def main():
    root = Path(__file__).resolve().parents[1]
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--output", type=Path, default=root / "outputs" / "resqml-depth-converter.zip"
    )
    args = parser.parse_args()
    files = {
        name: root / "scripts" / name
        for name in (
            "convert_resqml_to_grdecl.py",
            "compress_grdecl.py",
            "depth_preprocessing.py",
        )
    }
    files.update(
        {
            "README.md": root / "standalone/README.md",
            "requirements.txt": root / "standalone/requirements.txt",
            "LICENSE": root / "LICENSE",
            "Run_conversion.bat": root / "standalone/Run_conversion.bat",
            "run_windows_workflow.py": root / "standalone/run_windows_workflow.py",
        }
    )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(
        args.output, "x", compression=zipfile.ZIP_DEFLATED, compresslevel=9
    ) as archive:
        for name, source in files.items():
            if name.endswith(".bat"):
                archive.writestr(
                    "resqml-depth-converter/" + name,
                    source.read_text(encoding="utf-8")
                    .replace("\r\n", "\n")
                    .replace("\n", "\r\n"),
                )
            else:
                archive.write(source, "resqml-depth-converter/" + name)
        for directory in ("job/horizons/", "job/simulations/"):
            archive.writestr("resqml-depth-converter/" + directory, "")
    print(args.output.resolve())


if __name__ == "__main__":
    main()
