"""Collect notices from the Python environment and FFmpeg used for a Windows build."""

import importlib.metadata as metadata
import shutil
import subprocess
import sys
from pathlib import Path

RUNTIME_PACKAGES = (
    "numpy",
    "scipy",
    "soundfile",
    "cffi",
    "pycparser",
    "typing_extensions",
    "PySide6",
    "PySide6-Essentials",
    "PySide6-Addons",
    "shiboken6",
    "python-docx",
    "lxml",
)


def collect_notices(destination, ffmpeg):
    destination = Path(destination) / "Third-party licenses"
    destination.mkdir(parents=True, exist_ok=True)
    license_directory = Path(__file__).parent / "licenses"
    shutil.copytree(license_directory, destination / "License texts", dirs_exist_ok=True)

    for name in RUNTIME_PACKAGES:
        distribution = metadata.distribution(name)
        for entry in distribution.files or ():
            if ".." in entry.parts or not entry.name.upper().startswith(
                ("LICENSE", "COPYING", "NOTICE")
            ):
                continue
            source = Path(distribution.locate_file(entry))
            if source.is_file():
                target = destination / name / Path(*entry.parts)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(source, target)

    python_license = Path(sys.base_prefix) / "LICENSE.txt"
    if python_license.is_file():
        shutil.copyfile(python_license, destination / "Python-LICENSE.txt")

    details = []
    for option in ("-version", "-L"):
        result = subprocess.run(
            [str(ffmpeg), option],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
        )
        if result.returncode:
            raise RuntimeError(f"FFmpeg {option} failed with exit code {result.returncode}")
        details.append(result.stdout + result.stderr)
    (destination / "FFmpeg-build.txt").write_text(
        "FFmpeg build information and license\n"
        "Source and licensing information: https://ffmpeg.org/legal.html\n"
        "Windows CI build provider: https://www.gyan.dev/ffmpeg/builds/\n\n" + "\n".join(details),
        encoding="utf-8",
    )


if __name__ == "__main__":
    collect_notices(sys.argv[1], sys.argv[2])
