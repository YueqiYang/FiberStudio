import time
import numpy as np
from PyQt5 import QtCore
from test_multi_preview import view,app,await_work
from fiberstudio.core import Source,Settings,analyze
from fiberstudio.aligned_analysis import aligned_records

def aligned_result(pre):
    record=pre.record();frame=record['frame'].copy();frame['Events']=0;frame.loc[50,'Events']=1;frame.loc[150,'Events']=2
    source=Source(record['config'].path,frame,'Time','Events',['CH1-410','CH1-470'],animal='M01')
    return analyze([source],Settings(mode='trials',window_start=-2,window_end=4,baseline_start=-3,baseline_end=0,step=.2,calculate_z=True))

def test_adapter_preserves_trials_channels_z_and_animal(view,app):
    window,pre,_,errors=view;result=aligned_result(pre);records,meta=aligned_records(result)
    assert len(records)==2 and {m['animal'] for m in meta}=={'M01'}
    ch=next(c for c in result.channels.values() if c.metric=='dff');np.testing.assert_allclose(records[0]['result'][ch.name+' | dF_F0'],ch.matrix[0])
    window.mode.setCurrentIndex(window.mode.findData('trials'));window.result=result;panel=window.aligned_workspace;panel.load_result(result);window.tabs.setCurrentWidget(panel)
    panel.statistics.windows.item(0,1).setText('0');panel.statistics.windows.item(0,2).setText('2');panel.statistics.calculate();await_work(panel,app)
    assert not errors,errors
    assert len(panel.statistics.frame)==4 and panel.statistics.frame.file.nunique()==1
    assert len({record['config'].path for record in panel.records})==2
    assert {m['animal'] for m in panel.research.metadata()}=={'M01'}
    panel.research.tabs.setCurrentIndex(2);assert window.active_cursor_manager() is panel.research.kinetic.canvas.cursors
    state=panel.snapshot();panel.restore(state);panel.load_result(result);assert len(panel.statistics.frame)==4
    panel.individual.setChecked(False);panel.mean.setChecked(True);assert len(panel.records)==1 and 'descriptive' in panel.research.metadata()[0]['animal']


def test_individual_and_mean_can_be_selected_together_without_inflating_n(view,app):
    from fiberstudio.research import summarize_conditions
    window,pre,_,errors=view;result=aligned_result(pre)
    window.result=result;panel=window.aligned_workspace;panel.load_result(result);panel.mean.setChecked(True)
    assert panel.individual.isChecked() and panel.mean.isChecked() and len(panel.records)==3
    panel.statistics.windows.item(0,1).setText('0');panel.statistics.windows.item(0,2).setText('2')
    panel.statistics.calculate();await_work(panel,app)
    assert not errors,errors
    assert len(panel.statistics.frame)==6
    frame=panel.research.group_frame()
    assert len(frame)==4 and frame.file.nunique()==2
    summary=summarize_conditions(frame,panel.research.metadata(),'mean',stratify_events=False)
    assert set(summary.animal)=={'M01'} and not summary.animal.str.contains('Grand mean').any()
    state=panel.snapshot();panel.restore(state);panel.load_result(result)
    assert panel.individual.isChecked() and panel.mean.isChecked() and len(panel.records)==3
    assert len(panel.research.group_frame())==4


def test_file_mode_keeps_animal_identity_and_uses_first_event(view):
    window,pre,_,errors=view;source=pre.record();frame=source['frame'].copy()
    frame['Events']=0;frame.loc[50,'Events']=1;frame.loc[150,'Events']=2
    sources=[Source(source['config'].path+str(i),frame,'Time','Events',['CH1-410','CH1-470'],animal='M'+str(i)) for i in range(3)]
    result=analyze(sources,Settings(mode='files',window_start=-2,window_end=4,baseline_start=-3,baseline_end=0,step=.2))
    records,meta=aligned_records(result)
    assert len(records)==3 and {m['animal'] for m in meta}=={'M0','M1','M2'}
    assert {r['aligned_identity']['event_number'] for r in records}=={1}
    assert all(r['analysis_events'][0]['time']==0 for r in records)


def test_aligned_selection_and_kinetic_group_measure_persist(view):
    window,pre,_,_=view;result=aligned_result(pre);window.result=result
    panel=window.aligned_workspace;panel.load_result(result);panel.mean.setChecked(True)
    panel.files.item(1).setCheckState(QtCore.Qt.Unchecked)
    panel.research.group_source.setCurrentIndex(panel.research.group_source.findData('kinetics'))
    panel.research.measure.setCurrentIndex(panel.research.measure.findData('tau_s'))
    state=panel.snapshot();panel.restore(state);panel.load_result(result)
    assert panel.files.item(1).checkState()==QtCore.Qt.Unchecked
    assert panel.research.measure.currentData()=='tau_s'


def test_condition_comparison_ui_does_not_infer_from_one_animal(view,app):
    window,pre,_,errors=view;result=aligned_result(pre);window.result=result
    panel=window.aligned_workspace;panel.load_result(result)
    panel.statistics.windows.item(0,1).setText('0');panel.statistics.windows.item(0,2).setText('2')
    panel.statistics.calculate();await_work(panel,app)
    research=panel.research;research.condition_source.setCurrentIndex(research.condition_source.findData('events'))
    assert research.conditions.count()==2
    assert research.comparison_method.findData('paired_t')>=0
    research.groups();await_work(panel,app)
    assert not errors,errors
    overall=research.frames['omnibus_tests']
    assert overall.p.isna().all() and (overall.n_subjects==1).all()
    assert research.frames['posthoc_tests'].empty
