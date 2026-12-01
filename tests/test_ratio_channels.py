import copy
import numpy as np
import pandas as pd
import pytest
from fiberstudio.pretreat import Config,Channel,Level,process,config_from_dict,export_results


def setup():
    t=np.arange(0,40,.2);ref=100+np.sin(t)*.1;signal=200+np.sin(t)*.3
    frame=pd.DataFrame({'Time':t,'Events':np.zeros(len(t),int),'CH1-410':ref,'CH1-470':signal})
    cfg=Config('test.csv','Time','Events',channels=[Channel('CH1-410','ch1',model='none',baseline=Level(value=100)),Channel('CH1-470','ch1',model='none',baseline=Level(value=200),motion='ratio',reference='CH1-410',ratio_output='channel')],f0_window=[0,5],zscore=True)
    return frame,cfg


def test_separate_ratio_keeps_470_and_restores_as_first_class_channel():
    frame,cfg=setup();original=frame.copy();out,info=process(frame,cfg)
    np.testing.assert_allclose(out['CH1-470 | processed'],frame['CH1-470'])
    np.testing.assert_allclose(out['CH1-Ratio | processed'],frame['CH1-470']/frame['CH1-410'])
    assert 'CH1-470 | dF_F0' in out and 'CH1-Ratio | dR_R0' in out and 'CH1-Ratio | zscore' in out
    restored=config_from_dict(info['config']);assert restored.channels[-1].derived_from=='CH1-470'
    again,_=process(frame,restored);pd.testing.assert_frame_equal(out,again);pd.testing.assert_frame_equal(frame,original)


def test_separate_ratio_motion_confirmation_reuses_cached_bleaching():
    frame,cfg=setup();cfg.channels[1].ratio_output='replace';bleach,details=process(frame,cfg,stage='bleach')
    cfg.channels[1].ratio_output='channel'
    out,info=process(frame,cfg,stage='motion',previous=(bleach,details))
    assert 'CH1-Ratio | processed' in out and info['channels']['CH1-470']['motion']['output']=='separate_channel'
    assert not any(' | Ratio | processed' in c for c in out)


def test_ratio_is_rebuilt_when_sources_change_and_accepts_own_processing():
    frame,cfg=setup();out,info=process(frame,cfg);cfg=config_from_dict(info['config'])
    cfg.channels[1].offset.value=2;cfg.channels[-1].offset.value=.1;cfg.channels[-1].model='linear'
    rebuilt,details=process(frame,cfg)
    np.testing.assert_allclose(rebuilt['CH1-Ratio | raw'],(frame['CH1-470']-2)/frame['CH1-410'])
    assert details['channels']['CH1-Ratio']['fit']['model']=='linear'
    assert not np.allclose(rebuilt['CH1-Ratio | processed'],out['CH1-Ratio | processed'])


def test_only_ratio_selected_exports_only_ratio_and_keeps_dependencies_internal(tmp_path):
    frame,cfg=setup();_,info=process(frame,cfg);cfg=config_from_dict(info['config'])
    for c in cfg.channels:c.enabled=bool(c.derived_from)
    out,details=process(frame,cfg)
    final=[c for c in out if c.endswith(' | processed')];assert final==['CH1-Ratio | processed']
    export_results([('test.csv',out,details)],tmp_path/'out',stages=False)
    exported=pd.read_csv(next((tmp_path/'out').glob('*.csv')))
    assert all(not c.startswith(('CH1-410','CH1-470')) for c in exported)


def test_ratio_name_collision_and_ordinary_inplace_ratio():
    frame,cfg=setup();cfg.channels[1].ratio_channel_name='CH1-410'
    with pytest.raises(ValueError,match='already exists'):process(frame,cfg)
    cfg.channels[1].ratio_output='replace'
    out,info=process(frame,cfg);assert len(info['config']['channels'])==2
    key=next(c for c in out if c.endswith(' | processed') and c.startswith('CH1-470'))
    np.testing.assert_allclose(out[key],frame['CH1-470']/frame['CH1-410'])

def test_generated_ratio_name_is_committed_in_result_config():
    frame,cfg=setup();assert cfg.channels[1].ratio_channel_name==''
    _,info=process(frame,cfg)
    restored=config_from_dict(info['config'])
    assert restored.channels[1].ratio_channel_name=='CH1-Ratio'

def test_separate_ratio_step3_does_not_require_f0_window():
    frame,cfg=setup();cfg.f0_window=[1000,1010]
    bleach,info=process(frame,cfg,stage='bleach',normalize_result=False)
    output,details=process(frame,cfg,stage='motion',previous=(bleach,info),normalize_result=False)
    assert 'CH1-Ratio | processed' in output
    assert not any(c.endswith((' | dF_F0',' | dR_R0',' | zscore')) for c in output)
    restored=config_from_dict(details['config'])
    assert restored.channels[-1].baseline.method=='manual'
    from fiberstudio.pretreat import calculate_normalized
    with pytest.raises(ValueError,match='F0'):calculate_normalized(output,restored,details)


def test_separate_ratio_with_region_specific_missing_f0_reference():
    frame,cfg=setup();frame['CH2-410']=100.;frame['CH2-470']=200.
    cfg.channels.extend([Channel('CH2-410','ch2',model='none',baseline=Level(value=100)),Channel('CH2-470','ch2',model='none',baseline=Level(value=200),motion='ratio',reference='CH2-410',ratio_output='channel')])
    frame.loc[frame.Time<5,'CH1-410']=0.
    bleach,info=process(frame,cfg,stage='bleach',normalize_result=False)
    output,details=process(frame,cfg,stage='motion',previous=(bleach,info),normalize_result=False)
    assert output.loc[frame.Time<5,'CH1-Ratio | processed'].isna().all()
    assert output['CH2-Ratio | processed'].notna().all()
    np.testing.assert_allclose(output.loc[frame.Time>=5,'CH1-Ratio | processed'],frame.loc[frame.Time>=5,'CH1-470']/frame.loc[frame.Time>=5,'CH1-410'])
