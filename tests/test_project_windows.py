import json,time
from PyQt5 import QtWidgets as W
from test_multi_preview import view,app,settle,await_work
from test_aligned_analysis import aligned_result
from fiberstudio.core import Source


def trial_project(window,pre):
    record=pre.record();window.set_project_mode('trials')
    window.sources=[Source(record['config'].path,record['frame'],'Time','Events',['CH1-410'],animal='Original')]
    window.refresh_files();result=aligned_result(pre);window.analysis_done(result);return result


def test_declining_mode_switch_preserves_original_project(view,app,monkeypatch):
    window,pre,_,errors=view;result=trial_project(window,pre);sources=window.sources;before=set(window.project_windows())
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:W.QMessageBox.No)
    window.mode.setCurrentIndex(window.mode.findData('files'));settle(app)
    assert window.mode.currentData()=='trials' and window.sources is sources and window.result is result
    assert set(window.project_windows())==before and not errors


def test_new_analysis_window_is_empty_and_pretreatment_does_not_bypass_exclusivity(view,app,monkeypatch):
    window,pre,_,errors=view;result=trial_project(window,pre);sources=window.sources;questions=[]
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:questions.append(a) or W.QMessageBox.Yes)
    window.mode.setCurrentIndex(window.mode.findData('pretreat'));settle(app)
    assert not questions and window.result is result and pre.records
    window.mode.setCurrentIndex(window.mode.findData('trials'));assert not questions
    window.mode.setCurrentIndex(window.mode.findData('pretreat'))
    window.mode.setCurrentIndex(window.mode.findData('files'));settle(app)
    child=next(project for project in window.project_windows() if project is not window)
    try:
        assert len(questions)==1 and window.mode.currentData()=='pretreat'
        assert child.mode.currentData()=='files' and not child.sources and not child.pretreat_workspace.records and child.result is None
        assert window.sources is sources and window.result is result and window.isVisible()
        child.step.setValue(.7);assert window.step.value()!=.7
        assert child.project_id!=window.project_id and child.project_path is None
    finally:child._restarting=True;child.close();settle(app)
    assert window.isVisible() and not errors


def test_file_new_opens_blank_window_and_saves_independently(view,app,tmp_path,monkeypatch):
    window,pre,_,errors=view;trial_project(window,pre)
    action=next(action for action,key in window.menu_bindings if key=='new_project');action.trigger();settle(app)
    child=next(project for project in window.project_windows() if project is not window)
    paths=iter([str(tmp_path/'first.json'),str(tmp_path/'second.json')])
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:(next(paths),'Project (*.json)'))
    try:
        assert not child.sources and not child.pretreat_workspace.records
        window.save_project();child.save_project()
        first=json.loads((tmp_path/'first.json').read_text(encoding='utf-8'));second=json.loads((tmp_path/'second.json').read_text(encoding='utf-8'))
        assert first['project_id']==window.project_id and second['project_id']==child.project_id and first['sources'] and not second['sources']
        assert window.project_path!=child.project_path
    finally:child._restarting=True;child.close();settle(app)
    assert not errors,errors


def wait_update(window,app):
    deadline=time.monotonic()+15
    while window.update_worker and window.update_worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    settle(app);assert not window.update_worker.isRunning()


def test_restart_failure_keeps_all_projects_and_snapshot_contains_each(view,app,tmp_path):
    window,_,_,errors=view;child=window.new_project('files');child.step.setValue(.4);child.codes.setText('2')
    window.update_manifest_override=tmp_path/'no-update.json';window.launch_detached=lambda *a:False
    try:
        window.restart_application();wait_update(window,app)
        snapshot=json.loads(window._restart_state_path.read_text(encoding='utf-8'))
        assert len(snapshot['open_projects'])==1 and snapshot['open_projects'][0]['project_id']==child.project_id
        assert snapshot['open_projects'][0]['settings']['step']==.4
        assert window.isVisible() and child.isVisible() and window.root.isEnabled() and child.root.isEnabled()
        assert errors and getattr(W.QApplication.instance(),'_fiber_restart_owner',None) is None
    finally:child._restarting=True;child.close();settle(app)


def test_restart_bundle_restores_project_id_mode_and_parameters(view,app):
    window,pre,_,errors=view;child=window.new_project('files');child.step.setValue(.4);child.codes.setText('2')
    state=window.session_snapshot();state['open_projects']=[child.session_snapshot()];identity=child.project_id
    child._restarting=True;child.close();settle(app)
    restored=window.restore_restart_session(state);await_work(pre,app)
    try:
        assert len(restored)==2 and restored[1].project_id==identity
        assert restored[1]._analysis_mode=='files' and restored[1].step.value()==.4 and restored[1].codes.text()=='2'
        assert not restored[1].sources and pre.records
    finally:restored[1]._restarting=True;restored[1].close();settle(app)
    assert not errors,errors


def test_restart_success_closes_all_project_windows_after_handoff(view,app,tmp_path):
    window,_,_,errors=view;child=window.new_project('files');identity=child.project_id
    window.update_manifest_override=tmp_path/'no-update.json';launches=[]
    window.launch_detached=lambda program,args:launches.append((program,args)) or True
    window.restart_application();wait_update(window,app)
    assert window._restarting and window._project_closed and child._project_closed
    assert not window.project_windows() and launches
    state=json.loads(window._restart_state_path.read_text(encoding='utf-8'))
    assert state['open_projects'][0]['project_id']==identity and not errors


def test_restart_rebuilds_alignment_without_leaving_pretreatment(view,app,tmp_path):
    window,pre,_,errors=view;frame=pre.record()['frame'].copy();frame['Events']=0;frame.loc[50,'Events']=1;frame.loc[150,'Events']=2
    path=tmp_path/'analysis.csv';frame.to_csv(path,index=False)
    window.set_project_mode('trials');window.sources=[Source(str(path),frame,'Time','Events',['CH1-410'])];window.refresh_files()
    window.bstart.setValue(-5);window.bend.setValue(0);window.wstart.setValue(-2);window.wend.setValue(4);window.step.setValue(.2)
    window.run_analysis()
    deadline=time.monotonic()+20
    while window.worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    settle(app);assert window.result is not None and not errors
    window.mode.setCurrentIndex(window.mode.findData('pretreat'));state=window.session_snapshot()
    window.restore_restart_session(state)
    deadline=time.monotonic()+25
    while (window.result is None or pre.busy() or (window.worker and window.worker.isRunning())) and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    settle(app)
    assert window.mode.currentData()=='pretreat' and window.result is not None and window.result.settings.mode=='trials'
    assert not errors,errors
