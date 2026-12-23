import copy,json
import numpy as np
import pandas as pd
from test_multi_preview import view,app,await_work
from fiberstudio.pretreat import process,ratio_values,fit_curve,Channel,Config,Level,export_results
from fiberstudio.pretreat_export import ordered_channels,select_export,inspect_processed
from fiberstudio.core import read_table,analyze,Source,Settings


def test_event_and_normalization_pages_and_export_defaults(view):
    _,pre,_,_=view
    assert [pre.side_tabs.tabText(i) for i in range(pre.side_tabs.count())]==['数据列','Events','通道预处理','计算 ΔF/F0 和 Z-score','保存选项']
    assert pre.run_button.objectName()!='primary'
    assert pre.export_options.options()[0]==['dff','z']
    order=pre.export_options.options()[1]
    assert order.index('CH1-470')<order.index('CH1-410')<order.index('CH1-Ratio')


def test_export_selection_order_roundtrip_and_both_analysis_modes(view,tmp_path):
    _,pre,_,_=view;r=pre.record();order=['CH1-Ratio','CH1-470']
    selected,_=select_export(r['result'],r['details'],['dff'],order)
    names=[c for c in selected if c.endswith((' | dF_F0',' | dR_R0'))]
    assert names==['CH1-Ratio | dR_R0','CH1-470 | dF_F0']
    export_results([(r['config'].path,r['result'],r['details'])],tmp_path/'out',unit='min',stages=False,metrics=['dff'],channels=order)
    file=next((tmp_path/'out').glob('*.csv'));frame=read_table(file);info=inspect_processed(frame)
    assert info['kind']=='dff' and info['unit']=='min' and info['signals']==names
    # Give the exported recording one event for a downstream alignment check.
    frame['Events']=0;frame.loc[100,'Events']=1
    source=Source(str(file),frame,info['time'],'Events',info['signals'])
    for mode in ('trials','files'):
        result=analyze([source],Settings(mode=mode,input_kind='dff',time_unit='min',window_start=-2,window_end=2,step=.2))
        for name,c in result.channels.items():
            column=next(column for column in names if c.name==column)
            np.testing.assert_allclose(c.matrix[0],np.interp(c.time+20,frame[info['time']]*60,frame[column]),rtol=1e-7,atol=1e-9)


def test_selected_event_exclusion_only_masks_checked_marker():
    t=np.arange(0,60,.2);frame=pd.DataFrame({'Time':t,'Events':0,'CH1-410':100+np.sin(t),'CH1-470':200+2*np.sin(t)})
    frame.loc[50,'Events']=1;frame.loc[150,'Events']=2
    cfg=Config('data','Time','Events',channels=[Channel('CH1-410','ch1',baseline=Level(value=100),model='none'),Channel('CH1-470','ch1',baseline=Level(value=200),model='none',motion='robust',reference='CH1-410')],normalize=False,excluded_events=[1],exclude_before=2,exclude_after=3)
    _,details=process(frame,cfg)
    assert details['channels']['CH1-470']['motion']['samples']==len(t)-25


def test_pls_can_ignore_nonpositive_points_outside_selected_fit_region():
    t=np.arange(200.);y=50+10*np.exp(-t/50);y[-15:]=-1
    channel=Channel('signal',model='pls',fit_regions=[[0,150]])
    curve,info=fit_curve(t,y,50,channel,t<150)
    assert np.isfinite(curve).all() and (curve>0).all()


def test_ratio_invalid_reference_samples_are_missing_not_infinite():
    result=ratio_values(np.array([2.,4.,6.,8.]),np.array([1.,0.,-1.,2.]),'Ratio')
    np.testing.assert_allclose(result,[2.,np.nan,np.nan,4.],equal_nan=True)


def test_gui_handoff_automatically_selects_normalized_data_and_checkpoint(view,app):
    window,pre,_,errors=view
    pre.export_options.handoff('trials')
    assert not errors and window.mode.currentData()=='trials' and window.input_kind.currentData()=='dff'
    assert window.sources and all(name.endswith((' | dF_F0',' | dR_R0')) for name in window.sources[0].signals)
    window.mode.setCurrentIndex(window.mode.findData('pretreat'))
    pre.run_selected();await_work(pre,app)
    files=list((window.preference_path.parent/'recovery').glob('*.json'))
    from fiberstudio.checkpoint_store import read_project_json
    assert files and read_project_json(files[-1])['format']=='fiberstudio-project'


def test_output_time_crop_leaves_raw_calibration_data_unchanged(view):
    _,pre,_,_=view
    from fiberstudio.curves import process_curves
    original=pre.record()['base_result'].copy()
    output,info=process_curves(original,dict(trim=True,trim_start_s=10,trim_end_s=20))
    assert output['Time(s)'].min()==10 and output['Time(s)'].max()==20
    assert info['output_rows']==len(output) and len(output)<len(original)
    pd.testing.assert_frame_equal(original,pre.record()['base_result'])


def test_imported_normalized_data_cannot_be_relabelled_as_unavailable_zscore(view,tmp_path):
    window,pre,_,errors=view;r=pre.record()
    export_results([(r['config'].path,r['result'],r['details'])],tmp_path/'only-dff',stages=False,metrics=['dff'])
    window.mode.setCurrentIndex(window.mode.findData('trials'));window.sources=[]
    window.import_paths(list((tmp_path/'only-dff').glob('*.csv')),interactive=False)
    assert window.input_kind.currentData()=='dff'
    window.input_kind.setCurrentIndex(window.input_kind.findData('z'))
    window.run_analysis()
    assert errors and 'Selected input type is missing' in str(errors[-1])
    assert not window.sources[0].signals
    window.input_kind.setCurrentIndex(window.input_kind.findData('dff'))
    assert window.sources[0].signals


def test_export_specific_channels_and_order_survive_project_restore(view,app):
    window,pre,_,errors=view;options=pre.export_options
    options.all.setChecked(False);options.checks['CH1-410'].setChecked(False)
    options.reorder(list(reversed(options.orders)));options.z.setChecked(False)
    expected=options.options();snapshot=window.session_snapshot();window.restore_project(snapshot);await_work(pre,app)
    assert not errors and options.options()==expected
