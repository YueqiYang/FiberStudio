from test_multi_preview import view,app,settle,await_work
from test_aligned_analysis import aligned_result
from fiberstudio.activity_log import ActivityLogTabs
import copy


def test_log_categories_persist_translate_and_record_real_operations(view,app,monkeypatch):
    window,pre,_,errors=view
    assert pre.log.count()==3 and window.log.count()==2
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:[c.name for c in pre.config().channels])
    pre.confirm_levels();assert pre.log.entries[-1]['action']=='levels'
    pre.run_bleach();await_work(pre,app)
    pre.run_motion();await_work(pre,app)
    pre.run_normalization();await_work(pre,app)
    pre.run_curves(pre.curves.options());await_work(pre,app)
    actions={r['action'] for r in pre.log.entries};assert {'levels','bleach','motion_only','normalize','curves'}<=actions
    pre.statistics.time_mode.setCurrentIndex(pre.statistics.time_mode.findData('absolute'));pre.statistics.calculate();await_work(pre,app)
    assert pre.log.entries[-1]['section']=='analysis' and pre.log.entries[-1]['action']=='statistics'
    state=pre.log.snapshot();clone=ActivityLogTabs(pre.log.sections,lambda:'en');clone.restore(state)
    assert clone.snapshot()['entries']==state['entries'];clone.close()
    window.set_project_mode('files');window.analysis_done(aligned_result(pre));panel=window.aligned_workspace
    panel.statistics.calculate();await_work(panel,app)
    assert window.log.entries[-1]['action']=='statistics' and window.log.entries[-2]['action']=='alignment'
    before=copy.deepcopy(window.log.entries)
    window.language.setCurrentIndex(window.language.findData('en'));window.language.setCurrentIndex(window.language.findData('zh'));settle(app)
    assert window.log.entries==before
    assert window.log.snapshot()==window.view_settings(include_workspace=False)['activity_log']
    assert not errors,errors
