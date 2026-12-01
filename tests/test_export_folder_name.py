from PyQt5 import QtWidgets as W
from test_multi_preview import app
from test_multi_preview import view
from fiberstudio.export_folder import choose_export_folder


def test_export_folder_defaults_edit_cancel_and_existing_names(app,tmp_path,monkeypatch):
    tx=lambda zh,en:en
    monkeypatch.setattr(W.QFileDialog,'getExistingDirectory',lambda *a:str(tmp_path))
    shown=[]
    monkeypatch.setattr(W.QInputDialog,'getText',lambda *a,**k:(shown.append(k['text']) or 'my results',True))
    assert choose_export_folder(None,tx,'FiberStudio_default')==tmp_path/'my results'
    assert shown==['FiberStudio_default'] and not (tmp_path/'my results').exists()
    (tmp_path/'existing').mkdir();(tmp_path/'existing'/'keep.txt').write_text('keep')
    responses=iter([('existing',True),('../outside',True),('new name',True)])
    monkeypatch.setattr(W.QInputDialog,'getText',lambda *a,**k:next(responses))
    warnings=[];monkeypatch.setattr(W.QMessageBox,'warning',lambda *a:warnings.append(a[-1]))
    assert choose_export_folder(None,tx,'default')==tmp_path/'new name'
    assert len(warnings)==2 and (tmp_path/'existing'/'keep.txt').read_text()=='keep'
    monkeypatch.setattr(W.QInputDialog,'getText',lambda *a,**k:('',False))
    assert choose_export_folder(None,tx,'default') is None


def test_alignment_export_uses_custom_folder_name(view,tmp_path,monkeypatch):
    from test_aligned_analysis import aligned_result
    window,pre,_,errors=view
    window.set_project_mode('trials');window.analysis_done(aligned_result(pre))
    window.export_csv.setChecked(True);window.export_images.setChecked(False);window.export_records.setChecked(False)
    monkeypatch.setattr(W.QFileDialog,'getExistingDirectory',lambda *a:str(tmp_path))
    monkeypatch.setattr(W.QInputDialog,'getText',lambda *a,**k:('my cohort',True))
    monkeypatch.setattr(W.QMessageBox,'information',lambda *a:None)
    window.export()
    assert (tmp_path/'my cohort').is_dir() and list((tmp_path/'my cohort').glob('*.csv'))
    assert not errors
