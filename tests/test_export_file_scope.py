import copy
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app


def test_export_scope_current_all_specific_and_cancel(view,monkeypatch):
    _,pre,_,_=view
    assert pre.choose_export_files()==[0]
    other=copy.deepcopy(pre.records[0]);other['config'].path='second.csv';pre.records.append(other)
    item=W.QListWidgetItem('second.csv');item.setCheckState(QtCore.Qt.Unchecked);pre.files.addItem(item)
    monkeypatch.setattr(W.QInputDialog,'getItem',lambda *a:(a[3][0],True))
    assert pre.choose_export_files()==[pre.current]
    monkeypatch.setattr(W.QInputDialog,'getItem',lambda *a:(a[3][2],True))
    assert pre.choose_export_files()==[0,1]
    monkeypatch.setattr(W.QInputDialog,'getItem',lambda *a:(a[3][1],True))
    def choose(dialog):
        files=dialog.findChild(W.QListWidget)
        files.item(0).setCheckState(QtCore.Qt.Unchecked);files.item(1).setCheckState(QtCore.Qt.Checked)
        return W.QDialog.Accepted
    monkeypatch.setattr(W.QDialog,'exec_',choose)
    assert pre.choose_export_files()==[1]
    assert pre.files.item(0).checkState()==QtCore.Qt.Checked
    assert pre.files.item(1).checkState()==QtCore.Qt.Unchecked
    monkeypatch.setattr(W.QInputDialog,'getItem',lambda *a:('',False))
    assert pre.choose_export_files()==[]
