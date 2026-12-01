import json
from PyQt5 import QtWidgets as W
from test_multi_preview import view,app


def test_save_overwrite_save_as_and_dirty_detection(view,tmp_path,monkeypatch):
    window,_,_,errors=view;paths=iter([str(tmp_path/'first.json'),str(tmp_path/'second.json')]);calls=[]
    def choose(*args,**kwargs):calls.append(args);return next(paths),'Project (*.json)'
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',choose)
    assert window.save_project();assert window.project_fingerprint()==window._saved_fingerprint
    window.step.setValue(.7);assert window.project_fingerprint()!=window._saved_fingerprint
    assert window.save_project() and len(calls)==1
    assert json.loads((tmp_path/'first.json').read_text(encoding='utf-8'))['settings']['step']==.7
    window.step.setValue(.8);assert window.save_project_as() and len(calls)==2
    assert window.project_path.endswith('second.json') and json.loads((tmp_path/'first.json').read_text(encoding='utf-8'))['settings']['step']==.7
    assert not errors


def test_close_choices_and_cancelled_save_keep_window(view,tmp_path,monkeypatch):
    window,_,_,_=view
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:W.QMessageBox.Cancel)
    assert not window.confirm_close_project() and not window.close() and window.isVisible()
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:W.QMessageBox.Save)
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:('',''))
    assert not window.confirm_close_project()
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:W.QMessageBox.Discard)
    assert window.confirm_close_project()
    window._saved_fingerprint=window.project_fingerprint(window.session_snapshot())
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:(_ for _ in ()).throw(AssertionError('Clean project must not prompt')))
    assert window.confirm_close_project()
