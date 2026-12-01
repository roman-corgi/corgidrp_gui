"""corgicam detection and launch command (Qt-free)."""
import os
import subprocess
import sys

from corgidrp_gui.core import corgicam_link as cl


def test_find_corgicam_in_this_environment():
    info = cl.find_corgicam()
    assert info.installed and info.version and os.path.isdir(info.location)
    assert info.command and info.command[0]
    assert info.install_link.startswith("file://") if info.readme else info.install_link == cl.CORGICAM_REPO_URL
    out = subprocess.run(info.command + ["--version"], capture_output=True, text=True, timeout=120)
    assert out.returncode == 0 and out.stdout.startswith("corgicam ")


def test_launch_command_falls_back_to_the_interpreter(tmp_path):
    py = tmp_path / "bin" / "python"
    py.parent.mkdir()
    py.write_text("")
    cmd = cl.launch_command(str(py))
    assert cmd[0] == str(py) and cmd[1] == "-c" and "corgicam.app" in cmd[2]
    script = tmp_path / "bin" / "corgicam"
    script.write_text("#!/bin/sh\n")
    script.chmod(0o755)
    assert cl.launch_command(str(py)) == [str(script)]


def test_missing_corgicam_points_at_instructions(monkeypatch):
    import importlib.util
    monkeypatch.setattr(importlib.util, "find_spec", lambda name: None)
    monkeypatch.setattr(cl, "_sibling_checkout", lambda: "")
    info = cl.find_corgicam()
    assert not info.installed and info.command == [] and info.install_link == cl.CORGICAM_REPO_URL
    assert cl.viewer_args("neon", ["a.fits", "b"]) == ["--theme", "neon", "a.fits", "b"]
    assert cl.viewer_args(None) == []


def test_paths_or_folder_keeps_the_command_line_short():
    files = [f"/data/run/file_{i:04d}.fits" for i in range(10)]
    assert cl.paths_or_folder(files, "/data/run") == files
    assert cl.paths_or_folder(files, "/data/run", limit=100) == ["/data/run"]       # too long: the folder
    assert cl.paths_or_folder(files, "", limit=100) == files                         # no folder to fall back on
