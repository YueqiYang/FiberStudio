import json
from PyQt5 import QtWidgets as W
from test_multi_preview import view,app,settle


def test_empty_dirty_settings_close_without_prompt(view,app,monkeypatch):
    window,_,_,_=view;child=window.new_project('files')
    child.step.setValue(.7);child.codes.setText('2')
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:pytest_fail())
    assert child.empty_project() and child.confirm_close_project()
    assert child.close();settle(app)
    assert not window.empty_project()


def pytest_fail():raise AssertionError('An empty project must not prompt to save')


def test_open_reuses_empty_window_even_if_empty_project_was_saved(view,app,tmp_path,monkeypatch):
    window,_,_,errors=view;path=tmp_path/'populated.json'
    path.write_text(json.dumps(window.session_snapshot()),encoding='utf-8')
    child=window.new_project();child.project_path=str(tmp_path/'empty.json')
    monkeypatch.setattr(child,'new_project',lambda *a,**k:pytest_fail())
    before=set(window.project_windows())
    try:
        child.load_project(str(path));settle(app)
        assert set(window.project_windows())==before
        assert child.project_path==str(path.resolve()) and child.pretreat_workspace.records
        assert not child.empty_project() and not errors
    finally:child._restarting=True;child.close();settle(app)
