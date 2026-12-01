import copy
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app


def test_imported_and_restored_file_tooltips_show_full_path(view,tmp_path):
    _,pre,_,errors=view
    path=tmp_path/'other'/'Fluorescence.csv';path.parent.mkdir()
    pre.record()['frame'].to_csv(path,index=False)
    pre.import_paths([path],interactive=False)
    assert pre.files.item(pre.files.count()-1).toolTip()==str(path.resolve())
    state=pre.snapshot();pre.restore(state)
    assert pre.files.item(pre.files.count()-1).toolTip()==str(path.resolve())
    assert not errors


def test_same_named_files_keep_independent_metadata_and_export_txt(view,tmp_path,monkeypatch):
    _,pre,_,errors=view;rp=pre.research
    original=copy.deepcopy(pre.records[0]);pre.records[0]['config'].path=str(tmp_path/'mouse1'/'Fluorescence.csv')
    original['config'].path=str(tmp_path/'mouse2'/'Fluorescence.csv');pre.records.append(original)
    item=W.QListWidgetItem('Fluorescence.csv');item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item)
    rp.refresh()
    for row,values in enumerate([('M01','day1','A'),('M02','day2','B')]):
        for col,value in enumerate(values,1):rp.meta.item(row,col).setText(value)
    rp.refresh();rp.refresh()
    assert [(m['animal'],m['session'],m['condition']) for m in rp.metadata()]==[('M01','day1','A'),('M02','day2','B')]
    assert len({m['file'] for m in rp.metadata()})==2
    state=rp.snapshot();rp.restore(state)
    assert [m['animal'] for m in rp.metadata()]==['M01','M02']
    monkeypatch.setattr(pre,'apply_channel',lambda:True)
    monkeypatch.setattr(pre.curves,'commit_current',lambda:None)
    monkeypatch.setattr(pre,'choose_export_files',lambda:[1])
    monkeypatch.setattr(W.QFileDialog,'getExistingDirectory',lambda *a:str(tmp_path))
    monkeypatch.setattr(W.QInputDialog,'getText',lambda *a,**k:(k['text'],True))
    monkeypatch.setattr(W.QMessageBox,'information',lambda *a:None)
    pre.save_images.setChecked(False);pre.save_records.setChecked(False)
    pre.export()
    files=list(tmp_path.glob('FiberStudio_pretreat_*/file_information.txt'));assert len(files)==1
    text=files[0].read_text(encoding='utf-8-sig')
    assert 'M02' in text and 'day2' in text and original['config'].path in text
    assert 'M01' not in text and 'day1' not in text
    assert not errors
