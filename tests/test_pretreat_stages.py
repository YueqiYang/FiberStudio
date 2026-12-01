import copy
import numpy as np
import pandas as pd
import pytest
from fiberstudio.pretreat import Config,Channel,Level,process,bleach_signature


def fixture():
    t=np.arange(0,60,.2);ref=100+np.sin(t)*.1;signal=200+np.sin(t)*.3+10*np.exp(-t/30)
    frame=pd.DataFrame({'Time':t,'Events':np.zeros(len(t),int),'CH1-410':ref,'CH1-470':signal})
    config=Config('test.csv','Time','Events',channels=[Channel('CH1-410','ch1',model='none',baseline=Level(value=100)),Channel('CH1-470','ch1',model='linear',baseline=Level(value=200),motion='ratio',reference='CH1-410')],f0_window=[0,5])
    return frame,config


def test_confirmed_stages_match_one_pass_and_do_not_refit_motion(monkeypatch):
    frame,config=fixture();expected,_=process(frame,config)
    bleach,details=process(frame,config,stage='bleach')
    assert details['stage']=='bleach' and not any(c.endswith((' | processed',' | dF_F0',' | dR_R0',' | zscore')) for c in bleach)
    def unexpected(*args,**kwargs):raise AssertionError('motion refitted bleaching')
    monkeypatch.setattr('fiberstudio.pretreat.fit_curve',unexpected)
    actual,info=process(frame,config,stage='motion',previous=(bleach,details))
    pd.testing.assert_frame_equal(actual,expected);assert info['stage']=='motion'


def test_motion_changes_reuse_bleaching_but_bleach_edits_are_rejected():
    frame,config=fixture();bleach,details=process(frame,config,stage='bleach')
    config.channels[1].motion='none';process(frame,config,stage='motion',previous=(bleach,details))
    config.channels[1].offset.value=1
    with pytest.raises(ValueError,match='Bleaching settings changed'):process(frame,config,stage='motion',previous=(bleach,details))
    with pytest.raises(ValueError,match='bleaching correction first'):process(frame,config,stage='motion')


def test_mean_computed_value_does_not_invalidate_bleach_signature():
    _,config=fixture();config.channels[0].baseline=Level('mean',0,[0,5]);original=bleach_signature(config)
    config.channels[0].baseline.value=100;config.channels[0].levels_confirmed=True
    assert original==bleach_signature(config)
    config.channels[0].baseline.window=[1,6];assert original!=bleach_signature(config)
