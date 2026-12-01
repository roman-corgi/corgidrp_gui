"""Where corgicam (the FITS viewer for corgidrp products) is, and how to start it (Qt-free).

corgicam is a separate package; corgidrp_gui never imports it (it would pull Qt into this module and tie the
two releases together). :func:`find_corgicam` looks for it in the GUI's own Python environment without
importing it, reports its version and location, and gives the command that starts it; when it is missing the
result points at the install instructions (a local checkout's README when one sits beside this repository,
else :data:`CORGICAM_REPO_URL`).
"""
from __future__ import annotations

import importlib.util
import os
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

#: where corgicam lives once it is published; the install dialog links here when no local checkout is found
CORGICAM_REPO_URL = "https://github.com/roman-corgi/corgicam"

INSTALL_STEPS = (
    "conda activate corgidrp          # the environment corgidrp GUI runs in",
    "pip install -e /path/to/corgicam # the corgicam checkout (astropy, numpy, PySide6, qtpy, jinja2)",
    "corgicam --help                  # then restart corgidrp GUI: the tile becomes live",
)


@dataclass
class CorgicamInfo:
    installed: bool
    version: str = ""
    location: str = ""                      # the package directory, when installed
    command: list[str] = field(default_factory=list)   # starts the viewer; append files, folders and options
    readme: str = ""                        # a README.md with the install instructions, when one is on disk
    user_guide: str = ""                    # corgicam's docs/user_guide.md, when on disk

    @property
    def install_link(self) -> str:
        """A URL for the install instructions: the local README when found, else the repository."""
        return Path(self.readme).as_uri() if self.readme else CORGICAM_REPO_URL


def _version_of(pkg_dir: str) -> str:
    try:
        from importlib.metadata import version
        return version("corgicam")
    except Exception:  # noqa: BLE001 - no dist-info (a plain checkout on sys.path): read __init__
        pass
    try:
        text = (Path(pkg_dir) / "__init__.py").read_text(encoding="utf-8")
        m = re.search(r"^__version__\s*=\s*['\"]([^'\"]+)['\"]", text, re.M)
        return m.group(1) if m else ""
    except OSError:
        return ""


def _docs_beside(pkg_dir: str) -> tuple[str, str]:
    """(README.md, docs/user_guide.md) of the checkout that holds the package directory, where they exist."""
    root = Path(pkg_dir).parent
    readme = root / "README.md"
    guide = root / "docs" / "user_guide.md"
    return (str(readme) if readme.is_file() else "", str(guide) if guide.is_file() else "")


def _sibling_checkout() -> str:
    """A ``corgicam`` folder beside this repository's own checkout (the layout Max uses), or ''."""
    here = Path(__file__).resolve()
    for root in (here.parents[2], *here.parents[2:4]):
        cand = root.parent / "corgicam" if root.name == "corgidrp_gui" else root / "corgicam"
        if (cand / "corgicam" / "__init__.py").is_file():
            return str(cand / "corgicam")
    return ""


def launch_command(python: str | None = None) -> list[str]:
    """The command that starts corgicam from ``python``'s environment: its ``corgicam`` entry script when one
    sits beside the interpreter, else the interpreter running ``corgicam.app.main``."""
    python = python or sys.executable
    script = Path(python).parent / ("corgicam.exe" if os.name == "nt" else "corgicam")
    if script.is_file() and os.access(script, os.X_OK):
        return [str(script)]
    return [python, "-c", "import sys; from corgicam.app import main; sys.exit(main())"]


def find_corgicam(python: str | None = None) -> CorgicamInfo:
    """Look for corgicam in this interpreter's environment without importing it.

    ``python`` is the interpreter that will run it (the backend's); the search itself uses this process's
    ``sys.path``, which is the same environment for the local backend.
    """
    try:
        spec = importlib.util.find_spec("corgicam")
    except (ImportError, ValueError):
        spec = None
    if spec is None or not spec.origin:
        readme, guide = _docs_beside(_sibling_checkout()) if _sibling_checkout() else ("", "")
        return CorgicamInfo(False, readme=readme, user_guide=guide)
    pkg_dir = os.path.dirname(spec.origin)
    readme, guide = _docs_beside(pkg_dir)
    return CorgicamInfo(True, _version_of(pkg_dir), pkg_dir, launch_command(python), readme, guide)


#: most bytes of file paths handed to corgicam on its command line (macOS allows about 1 MB in all)
MAX_ARG_BYTES = 200_000


def paths_or_folder(paths, folder: str = "", limit: int = MAX_ARG_BYTES) -> list[str]:
    """What to put on corgicam's command line for ``paths``: the files themselves, or ``folder`` (which
    corgicam expands to its FITS files) when the list would be too long for a command line."""
    paths = [str(p) for p in paths]
    if folder and sum(len(p) + 1 for p in paths) > limit:
        return [folder]
    return paths


def viewer_args(theme: str | None = None, paths=()) -> list[str]:
    """Arguments after the launch command: corgicam shares the GUI's theme keys, so the current one carries over."""
    args: list[str] = []
    if theme:
        args += ["--theme", theme]
    args += [str(p) for p in paths]
    return args
