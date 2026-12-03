"""Where file and folder dialogs start: the last folder used for each kind of file.

Saved in the app's QSettings the moment a dialog is used (not when a window closes), and
shared between windows, so the Parser, Builder and Dataset Summary all open FITS files
where you last were in any of them.

Kinds:
    data     FITS inputs (Parser, Builder, Dataset Summary, Inputs dialog, CalDB science frame)
    recipes  recipe JSON files: open, save, queue, folders of recipe files
    output   pipeline output directories
    calibs   calibration files and CalDB scan folders
    cpgs     CPGS XML files
"""
from __future__ import annotations

import os

from .. import theming
from ..backend import default_backend

KINDS = ("data", "recipes", "output", "calibs", "cpgs")
_KEY = "recent_dirs/{}"
#: per-window keys used before this module; read once as a fallback for "data"
_LEGACY = {"data": ("parser/last_dir", "builder/last_dir", "dataset/last_dir")}
_FOLDER_RECURSIVE = "recent_dirs/folder_recursive"
_FOLDER_PATTERN = "recent_dirs/folder_pattern"


def _settings():
    return theming.theme_manager().settings()


def get(kind: str, fallback: str | None = None) -> str:
    """The folder to start a ``kind`` dialog in: the last one used if it still exists,
    else ``fallback`` (when it exists), else the home folder."""
    backend = default_backend()
    s = _settings()
    candidates = [s.value(_KEY.format(kind), "", type=str)]
    candidates += [s.value(k, "", type=str) for k in _LEGACY.get(kind, ())]
    candidates.append(fallback or "")
    for d in candidates:
        if d and backend.isdir(d):
            return d
    return backend.home()


def remember(kind: str, path: str | None) -> None:
    """Record the folder of ``path`` (a file or a folder) as the start for ``kind`` dialogs."""
    if not path:
        return
    d = path if default_backend().isdir(path) else os.path.dirname(path)
    if d:
        _settings().setValue(_KEY.format(kind), d)


def folder_options() -> tuple[bool, str]:
    """``(include subfolders, filename pattern)`` last used in the Add folder picker."""
    s = _settings()
    return s.value(_FOLDER_RECURSIVE, False, type=bool), s.value(_FOLDER_PATTERN, "*.fits", type=str) or "*.fits"


def remember_folder_options(recursive: bool, pattern: str) -> None:
    s = _settings()
    s.setValue(_FOLDER_RECURSIVE, bool(recursive))
    s.setValue(_FOLDER_PATTERN, pattern or "*.fits")
