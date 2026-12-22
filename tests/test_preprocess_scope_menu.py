import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app
from test_processing_file_prompt import add_other


def test_scope_menus(view,monkeypatch):
    w,pre,_,errors=view
    other=add_other(pre)
    intervals=[b for b,zh,en in pre.text_bindings if en=='Apply intervals to…']
    assert len(intervals)==3
    menus=[b.menu() for b in intervals+[pre.levels_button,pre.run_button,pre.motion_button]]
    for menu in menus:
        scopes=['current_selected','current_all','checked_selected','checked_all']
        if menu in [b.menu() for b in (pre.levels_button,pre.run_button,pre.motion_button)]:
            scopes=['current_only','current_selected','current_all','checked_selected','checked_all']
        assert 'QMenu::item:selected' in menu.styleSheet()
        assert [a.data() for a in menu.actions()]==scopes
    for r in pre.records:
        for c in r['config'].channels:c.levels_confirmed=False
    jobs=[]
    monkeypatch.setattr(pre,'start_worker',lambda j:jobs.append(j))
    monkeypatch.setattr(pre,'ask_unchecked_processing_file',lambda:'checked')
    original=pre.scope_channels
    monkeypatch.setattr(pre,'scope_channels',lambda scope,names:[pre.channel().name] if scope.endswith('_selected') else original(scope,names))
    for index,file in [(0,0),(1,0),(2,0),(3,1),(4,1)]:
        for button in (pre.levels_button,pre.run_button,pre.motion_button):
            button.menu().actions()[index].trigger()
        assert pre.records[file]['config'].channels[0].levels_confirmed
        for batch in jobs[-2:]:
            assert [j[0] for j in batch]==[file]
            assert len(batch[0][5])==(len(other['config'].channels) if index in (2,4) else 1)
        assert pre.files.item(0).checkState()==QtCore.Qt.Unchecked
    assert not errors


def test_interval_and_mean(view,monkeypatch):
    w,pre,_,errors=view
    other=add_other(pre)
    name=pre.channel().name
    other['frame'][name]+=10
    monkeypatch.setattr(pre,'ask_unchecked_processing_file',lambda:'checked')
    for key in ('offset','baseline'):
        method,v,a,b=pre.level_controls[key]
        method.setCurrentIndex(method.findData('mean'))
        a.setValue(2);b.setValue(6)
        assert not v.isEnabled()
        assert v.value()==pytest.approx(pre.record()['frame'][name][10:30].mean(),abs=1e-5)
        b.setValue(9)
        assert v.value()==pytest.approx(pre.record()['frame'][name][10:45].mean(),abs=1e-5)
        method.setCurrentIndex(method.findData('manual'))
        assert v.isEnabled()
        v.setValue(0 if key=='offset' else 100)
    method.setCurrentIndex(method.findData('mean'))
    monkeypatch.setattr(pre,'scope_channels',lambda scope,names,interval:[name])
    pre.choose_interval_targets('baseline','checked_selected')
    target=other['config'].channels[0]
    assert target.baseline.window==[2,9]
    assert target.baseline.value==pytest.approx(pre.channel().baseline.value+10)
    assert other['result'] is None
    assert not errors


def test_fit_scope(view,monkeypatch):
    w,pre,_,errors=view
    other=add_other(pre)
    monkeypatch.setattr(pre,'ask_unchecked_processing_file',lambda:'checked')
    pre.channel().fit_regions=[[2,4],[5,8]]
    pre.choose_interval_targets('fit','checked_all')
    assert all(c.fit_regions==[[2,4],[5,8]] for c in other['config'].channels)
    assert pre.config().channels[1].fit_regions!=[[2,4],[5,8]]
    assert not errors


def test_interval_current_all(view):
    from copy import deepcopy
    w,pre,_,errors=view
    other=add_other(pre)
    before=deepcopy(other['config'].channels)
    pre.channel().fit_regions=[[2,4],[5,8]]
    pre.choose_interval_targets('fit','current_all')
    assert all(c.fit_regions==[[2,4],[5,8]] for c in pre.config().channels)
    assert other['config'].channels==before
    assert pre.files.item(0).checkState()==QtCore.Qt.Unchecked
    assert not errors


def test_scope_render(view,app,monkeypatch):
    from test_multi_preview import settle
    import os
    w,pre,_,errors=view
    w.resize(1000,780)
    w.language.setCurrentIndex(w.language.findData('zh'))
    w.apply_fonts(16,10)
    pre.side_tabs.setCurrentIndex(2)
    pre.channel_tabs.setCurrentIndex(0)
    pre.file_panel.set_expanded(False)
    method,v,a,b=pre.level_controls['offset']
    method.setCurrentIndex(method.findData('mean'))
    settle(app)
    if os.getenv('SCOPE_SHOT'):
        pre.side_tabs.grab().save(os.environ['SCOPE_SHOT'])
    assert not v.isEnabled()
    assert not errors


def test_cross_file_validation_before_commit(view,monkeypatch):
    w,pre,_,errors=view
    other=add_other(pre)
    pre.files.item(pre.current).setCheckState(QtCore.Qt.Checked)
    other['frame']=other['frame'].iloc[:10].copy()
    pre.channel().fit_regions=[[15,25]]
    untouched=pre.config().channels[1].fit_regions.copy()
    pre.choose_interval_targets('fit','checked_all')
    assert errors and 'other.csv' in str(errors.pop())
    assert pre.config().channels[1].fit_regions==untouched
    assert other['config'].channels[0].fit_regions==[]
    assert other['result'] is not None


def test_menu_cancel_and_current_only(view,app):
    w,pre,_,errors=view
    other=add_other(pre)
    pre.channel().fit_regions=[[12,25]]
    QtCore.QTimer.singleShot(0,lambda:W.QApplication.activeModalWidget().reject())
    pre.choose_interval_targets('fit','current_selected')
    assert not pre.config().channels[1].fit_regions
    def accept():
        dialog=W.QApplication.activeModalWidget()
        dialog.findChild(W.QListWidget).item(0).setCheckState(QtCore.Qt.Checked)
        dialog.accept()
    QtCore.QTimer.singleShot(0,accept)
    pre.choose_interval_targets('fit','current_selected')
    assert pre.config().channels[1].fit_regions==[[12,25]]
    assert not other['config'].channels[1].fit_regions
    assert not errors


def test_normalization_mixed_completion(view,monkeypatch):
    _,pre,_,errors=view
    other=add_other(pre)
    other['motion_result']=None
    current=pre.record()
    current['motion_result']=current['base_result']
    current['motion_details']=current['details']
    pre.files.item(0).setCheckState(QtCore.Qt.Checked)
    jobs=[]
    monkeypatch.setattr(pre,'start_worker',jobs.append)
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:[pre.channel().name])
    pre.run_normalization()
    assert not jobs and len(errors)==1
    assert 'other.csv' in errors.pop()
    actions={a.data():a for a in pre.normalize_button.menu().actions()}
    assert list(actions)==['current_only','current_selected','current_all','checked_selected','checked_all']
    actions['checked_all'].trigger()
    assert not jobs and 'other.csv' in errors.pop()
    for scope in ('current_only','current_all'):
        actions[scope].trigger()
        batch=jobs.pop()
        assert len(batch)==1 and batch[0][0]==0 and batch[0][4]=='normalize'
        assert len(batch[0][5])==(1 if scope=='current_only' else len(current['config'].channels))
    assert not errors and pre.files.item(1).checkState()==QtCore.Qt.Checked
