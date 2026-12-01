from PyQt5 import QtWidgets as W,QtCore
import pytest
from fiberstudio.file_menu import install_file_menu,perform_file_action
from test_multi_preview import app,view

def test_context_targets_right_clicked_duplicate_filename(app,tmp_path,monkeypatch):
    widget=W.QListWidget();widget.addItems(['Fluorescence.csv','Fluorescence.csv']);widget.resize(400,200);widget.show();app.processEvents()
    paths=[str(tmp_path/'animal1'/'Fluorescence.csv'),str(tmp_path/'animal2'/'Fluorescence.csv')];removed=[];errors=[];busy=[False]
    install_file_menu(widget,lambda i:paths[i],removed.append,lambda:'zh',errors.append,lambda:busy[0])
    def choose(menu,*_):
        assert len(menu.actions())==5
        return menu.actions()[-1]
    monkeypatch.setattr(W.QMenu,'exec_',choose)
    widget.customContextMenuRequested.emit(widget.visualItemRect(widget.item(1)).center())
    assert W.QApplication.clipboard().text()==paths[1] and not removed
    monkeypatch.setattr(W.QMenu,'exec_',lambda menu,*_:menu.actions()[0])
    widget.customContextMenuRequested.emit(widget.visualItemRect(widget.item(1)).center());assert removed==[1]
    busy[0]=True
    widget.customContextMenuRequested.emit(widget.visualItemRect(widget.item(1)).center());assert removed==[1]
    assert not errors;widget.close()

def test_open_missing_file_and_remove_never_delete_disk(app,tmp_path):
    path=tmp_path/'source.csv';path.write_text('sample');removed=[]
    perform_file_action('remove',path,W.QWidget(),lambda:removed.append(True));assert path.is_file() and removed
    with pytest.raises(FileNotFoundError):perform_file_action('open',tmp_path/'missing.csv',W.QWidget(),lambda:None)

def test_pretreatment_remove_targets_clicked_record(view):
    _,pre,_,errors=view
    original=pre.record();pre.remove_file_at(0)
    assert original not in pre.records and not errors
