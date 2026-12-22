import copy
from dataclasses import asdict
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app


def add_other(pre):
    r=copy.deepcopy(pre.record());r['config'].path='other.csv'
    r['motion_result']=r['base_result'];r['motion_details']=r['details'];pre.records.append(r)
    item=W.QListWidgetItem('other.csv');item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item)
    pre.files.item(pre.current).setCheckState(QtCore.Qt.Unchecked)
    return r


def test_cancel_stops_every_processing_entry_before_changes(view,monkeypatch):
    _,pre,_,errors=view;add_other(pre)
    before=[asdict(r['config']) for r in pre.records]
    prompts=[];monkeypatch.setattr(pre,'ask_unchecked_processing_file',lambda:(prompts.append(True),None)[1])
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:(_ for _ in ()).throw(AssertionError('No channel prompt on cancel')))
    monkeypatch.setattr(pre,'start_worker',lambda jobs:(_ for _ in ()).throw(AssertionError('No processing on cancel')))
    for action in (pre.confirm_levels,pre.run_bleach,pre.run_motion,pre.run_normalization,pre.run_selected,pre.curves.apply_checked):action()
    assert len(prompts)==6 and [asdict(r['config']) for r in pre.records]==before
    assert pre.files.item(pre.current).checkState()==QtCore.Qt.Unchecked and not errors


def test_other_checked_files_only_remains_consistent_for_stages_and_curves(view,monkeypatch):
    _,pre,_,errors=view;other=add_other(pre)
    for r in pre.records:
        for c in r['config'].channels:c.levels_confirmed=False
    before=copy.deepcopy(asdict(pre.config()))
    monkeypatch.setattr(pre,'ask_unchecked_processing_file',lambda:'checked')
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:[pre.channel().name])
    jobs=[];monkeypatch.setattr(pre,'start_worker',lambda batch:jobs.append(batch))
    pre.confirm_levels()
    assert next(c for c in other['config'].channels if c.name==pre.channel().name).levels_confirmed
    assert asdict(pre.config())==before
    for action in (pre.run_bleach,pre.run_motion,pre.run_normalization,pre.run_selected,pre.curves.apply_checked):
        action();assert jobs[-1] and all(job[0]==1 for job in jobs[-1])
    assert asdict(pre.config())==before and pre.files.item(pre.current).checkState()==QtCore.Qt.Unchecked
    assert not errors


def test_select_adds_current_and_dialog_disables_empty_other_scope(view,monkeypatch):
    _,pre,_,errors=view
    pre.files.item(0).setCheckState(QtCore.Qt.Unchecked)
    def cancelled(dialog):
        buttons=dialog.findChild(W.QDialogButtonBox).buttons()
        assert len(buttons)==3
        assert sum(not b.isEnabled() for b in buttons)==1
        return 0
    monkeypatch.setattr(W.QDialog,'exec_',cancelled)
    assert not pre.ensure_processing_file_scope()
    monkeypatch.setattr(W.QDialog,'exec_',lambda dialog:1)
    assert pre.ensure_processing_file_scope()
    assert pre.files.item(0).checkState()==QtCore.Qt.Checked
    monkeypatch.setattr(pre,'ask_unchecked_processing_file',lambda:(_ for _ in ()).throw(AssertionError('Checked current file needs no prompt')))
    assert pre.ensure_processing_file_scope() and not errors


def test_curve_file_menu(view,monkeypatch):
    _,pre,_,errors=view
    other=add_other(pre)
    calls=[]
    monkeypatch.setattr(pre,'start_worker',lambda jobs:calls.append([j[0] for j in jobs]))
    monkeypatch.setattr(pre,'ask_unchecked_processing_file',lambda:'checked')
    menu=pre.curves.apply.menu()
    assert [a.data() for a in menu.actions()]==['current','checked','all']
    for action in menu.actions():
        action.trigger()
    assert calls==[[0],[1],[0,1]] and not errors
    assert pre.files.item(0).checkState()==QtCore.Qt.Unchecked
    assert pre.files.item(1).checkState()==QtCore.Qt.Checked
    other['base_result']=None
    before=copy.deepcopy(pre.config().curve)
    pre.curves.stride.setValue(5)
    menu.actions()[2].trigger()
    assert 'other.csv' in errors.pop() and len(calls)==3
    assert pre.config().curve==before
