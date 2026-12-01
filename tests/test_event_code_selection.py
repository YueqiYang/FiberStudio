from types import SimpleNamespace
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app

def test_code_selection_matches_repeated_events_and_cancel(view,monkeypatch):
    w,_,_,errors=view;w.set_project_mode('trials')
    source=SimpleNamespace(selected_events=None);monkeypatch.setattr(w,'current_source',lambda:source)
    w.event_cache=[{'index':i,'code':code} for i,code in enumerate([2,1,2,3,1,2])]
    chosen=[];monkeypatch.setattr(w,'set_marker_selection',lambda values:chosen.append(values))
    def accept(dialog):
        choices=dialog.findChild(W.QListWidget)
        assert [choices.item(i).text() for i in range(choices.count())]==['2','1','3']
        all_box=dialog.findChild(W.QCheckBox);all_box.setCheckState(QtCore.Qt.Unchecked)
        assert all(choices.item(i).checkState()==QtCore.Qt.Unchecked for i in range(3))
        choices.item(0).setCheckState(QtCore.Qt.Checked);choices.item(2).setCheckState(QtCore.Qt.Checked)
        return W.QDialog.Accepted
    monkeypatch.setattr(W.QDialog,'exec_',accept);w.select_event_codes();assert chosen==[[0,2,3,5]]
    monkeypatch.setattr(W.QDialog,'exec_',lambda _:W.QDialog.Rejected);w.select_event_codes();assert len(chosen)==1
    assert not errors


def test_named_codes_show_full_inper_and_rwd_names(view,monkeypatch):
    w,_,_,errors=view;w.set_project_mode('trials')
    monkeypatch.setattr(w,'current_source',lambda:SimpleNamespace(selected_events=None))
    labels=['Input_DIO-4','Marker_Manual-1-A','Reward delivery']
    w.event_cache=[dict(index=i,code=code,label=labels[code-1]) for i,code in enumerate([1,2,1,3])]
    chosen=[];monkeypatch.setattr(w,'set_marker_selection',chosen.append)
    def accept(dialog):
        choices=dialog.findChild(W.QListWidget)
        assert [choices.item(i).text() for i in range(3)]==['1 · Input_DIO-4','2 · Marker_Manual-1-A','3 · Reward delivery']
        for i in range(3):
            item=choices.item(i);assert item.toolTip()==item.text();item.setCheckState(QtCore.Qt.Checked if i==0 else QtCore.Qt.Unchecked)
        return W.QDialog.Accepted
    monkeypatch.setattr(W.QDialog,'exec_',accept);w.select_event_codes();assert chosen==[[0,2]] and not errors
