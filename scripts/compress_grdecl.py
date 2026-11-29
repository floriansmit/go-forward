"""Archive converted GRDECL files; uses only the Python standard library."""

from __future__ import annotations

import argparse
import os
import sys
import tarfile
import tempfile
import zipfile
from contextlib import ExitStack
from pathlib import Path


def compress(folder, archive_format="zip", *, output=None, progress=None):
    folder = Path(folder).expanduser().resolve()
    if archive_format not in {"zip", "tar.xz", "tar"}:
        raise ValueError("Format must be zip, tar.xz or tar")
    if not folder.is_dir():
        raise ValueError(f"GRDECL folder not found: {folder}")
    grids = sorted(
        p for p in folder.iterdir() if p.is_file() and p.suffix.lower() == ".grdecl"
    )
    if not grids:
        raise ValueError(f"No GRDECL files found in {folder}")
    files = grids + (
        [folder / "manifest.json"] if (folder / "manifest.json").is_file() else []
    )
    output = (
        Path(output).expanduser().resolve()
        if output
        else folder.with_name(folder.name + "." + archive_format)
    )
    if output.exists():
        raise ValueError(
            f"Archive already exists: {output}. Choose a new --output filename."
        )
    if output == folder or output in files:
        raise ValueError("Archive output must differ from all input files")
    output.parent.mkdir(parents=True, exist_ok=True)
    # A private temporary file prevents interrupted archives looking complete.
    handle, temporary = tempfile.mkstemp(prefix=".compress-", dir=output.parent)
    os.close(handle)
    temporary = Path(temporary)
    try:
        with ExitStack() as stack:
            if archive_format == "zip":
                archive = stack.enter_context(
                    zipfile.ZipFile(
                        temporary,
                        "w",
                        compression=zipfile.ZIP_DEFLATED,
                        compresslevel=9,
                        allowZip64=True,
                    )
                )
            elif archive_format == "tar.xz":
                archive = stack.enter_context(tarfile.open(temporary, "w:xz", preset=9))
            else:
                archive = stack.enter_context(tarfile.open(temporary, "w"))
            for index, path in enumerate(files):
                if progress:
                    progress(
                        index / len(files),
                        f"Compressing {index + 1}/{len(files)}: {path.name}",
                    )
                if archive_format == "zip":
                    archive.write(path, arcname=path.name)
                else:
                    archive.add(path, arcname=path.name, recursive=False)
        # Exclusive publication never replaces an existing archive.
        if os.name == "nt":
            # Windows rename is exclusive and works on shares without hard links.
            temporary.rename(output)
        else:
            os.link(temporary, output)
    finally:
        temporary.unlink(missing_ok=True)
    original_bytes = sum(path.stat().st_size for path in files)
    result = {
        "path": str(output),
        "original_bytes": original_bytes,
        "archive_bytes": output.stat().st_size,
        "grids": len(grids),
    }
    if progress:
        progress(
            1.0,
            f"Complete: {output} ({result['archive_bytes'] / 1e6:.2f} MB; original {original_bytes / 1e6:.2f} MB)",
        )
    return result


def main(argv=None):
    parser = argparse.ArgumentParser(
        description="Compress a folder of GRDECL files and its conversion manifest. Inputs are preserved."
    )
    parser.add_argument(
        "folder", type=Path, help="Converted GRDECL folder, e.g. job/output/grdecl"
    )
    parser.add_argument(
        "--format",
        choices=["zip", "tar.xz", "tar"],
        default="zip",
        help="ZIP, compressed TAR.XZ, or uncompressed TAR (default: zip)",
    )
    parser.add_argument(
        "--output",
        type=Path,
        help="New archive filename (default: alongside the input folder)",
    )
    args = parser.parse_args(argv)
    try:
        compress(
            args.folder,
            args.format,
            output=args.output,
            progress=lambda fraction, message: print(
                f"[{fraction:6.1%}] {message}", flush=True
            ),
        )
    except (ValueError, OSError) as exc:
        print(f"Compression failed: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
