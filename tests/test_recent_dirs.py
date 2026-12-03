"""File and folder dialogs remember where they were, per kind of file, across windows."""
import pytest

pytest.importorskip("qtpy")


@pytest.fixture(scope="module")
def app(tmp_path_factory):
    from qtpy import QtCore
    QtCore.QSettings.setDefaultFormat(QtCore.QSettings.Format.IniFormat)
    QtCore.QSettings.setPath(QtCore.QSettings.Format.IniFormat, QtCore.QSettings.Scope.UserScope,
                             str(tmp_path_factory.mktemp("qsettings")))
    from corgidrp_gui.app import make_app
    return make_app([], restore=False)


@pytest.fixture
def clean(app):
    """Start each test with no remembered folders."""
    from corgidrp_gui import theming
    s = theming.theme_manager().settings()
    for k in s.allKeys():
        if k.startswith("recent_dirs/") or k.endswith("/last_dir"):
            s.remove(k)
    yield s


def test_remember_and_get(clean, tmp_path):
    from corgidrp_gui.backend import default_backend
    from corgidrp_gui.ui import recent_dirs
    home = default_backend().home()
    assert recent_dirs.get("recipes") == home
    assert recent_dirs.get("recipes", str(tmp_path)) == str(tmp_path)     # fallback when nothing remembered
    f = tmp_path / "a" / "r.json"
    f.parent.mkdir()
    f.write_text("{}")
    recent_dirs.remember("recipes", str(f))                               # a file remembers its folder
    assert recent_dirs.get("recipes", "/nowhere") == str(f.parent)
    assert recent_dirs.get("output") == home                              # kinds are separate
    recent_dirs.remember("output", str(tmp_path))                         # a folder remembers itself
    assert recent_dirs.get("output") == str(tmp_path)
    # a remembered folder that was deleted falls back
    gone = tmp_path / "gone"
    gone.mkdir()
    recent_dirs.remember("cpgs", str(gone))
    gone.rmdir()
    assert recent_dirs.get("cpgs", str(tmp_path)) == str(tmp_path)


def test_old_per_window_folder_is_used_once(clean, tmp_path):
    from corgidrp_gui.ui import recent_dirs
    clean.setValue("parser/last_dir", str(tmp_path))
    assert recent_dirs.get("data") == str(tmp_path)


def test_windows_share_the_fits_folder(clean, tmp_path, catalog):
    from corgidrp_gui.ui.builder_window import BuilderWindow
    from corgidrp_gui.ui.dataset_window import DatasetWindow
    from corgidrp_gui.ui.parser_window import ParserWindow
    p = ParserWindow()
    p._last_dir = str(tmp_path)               # e.g. after Add files… in the Parser
    b = BuilderWindow(catalog=catalog)
    d = DatasetWindow()
    assert b._last_dir == d._last_dir == str(tmp_path)
    # saved at once, not when a window closes
    from corgidrp_gui import theming
    assert theming.theme_manager().settings().value("recent_dirs/data") == str(tmp_path)
    for w in (p, b, d):
        w._dirty = False
        w.close()


def test_folder_picker_remembers_folder_and_options(clean, tmp_path, monkeypatch):
    from qtpy import QtWidgets
    from corgidrp_gui.ui import dialogs, recent_dirs
    (tmp_path / "one").mkdir()
    seen = []

    def fake_exec(self, choose=True):
        seen.append((self.directory().absolutePath(), self.recursive, self.pattern))
        if not seen[1:]:                      # first run: the user changes everything and accepts
            self.recursive_cb.setChecked(True)
            self.pattern_edit.setText("*_l1_.fits")
            self.selectFile(str(tmp_path / "one"))
            monkeypatch.setattr(dialogs.FolderPickerDialog, "folders", lambda _s: [str(tmp_path / "one")])
            return QtWidgets.QDialog.DialogCode.Accepted
        return QtWidgets.QDialog.DialogCode.Rejected

    monkeypatch.setattr(dialogs.FolderPickerDialog, "exec", fake_exec)
    folders, recursive, pattern = dialogs.pick_folders(None, "pick", str(tmp_path))
    assert folders == [str(tmp_path / "one")] and recursive and pattern == "*_l1_.fits"
    assert recent_dirs.get("data") == str(tmp_path / "one")
    # next time (no start given) it opens there, with the same switch and pattern
    dialogs.pick_folders(None, "pick")
    assert seen[1] == (str(tmp_path / "one"), True, "*_l1_.fits")
