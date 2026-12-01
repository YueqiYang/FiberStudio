import copy
import numpy as np
import pandas as pd
import pytest
from fiberstudio.pretreat import Config,Channel,Level,apply_channel_intervals


def setup():
    frame=pd.DataFrame({'Time':np.arange(10.),'A':np.arange(10.)+10,'B':np.arange(10.)*3+20,'C':np.arange(10.)+30})
    channels=[Channel(name,baseline=Level(value=100),levels_confirmed=True) for name in ('A','B','C')]
    channels[0].offset=Level('mean',12.5,[2,4]);channels[0].fit_regions=[[1,3],[5,8]]
    return frame,Config('test','Time',channels=channels)


def test_apply_mean_intervals_recomputes_each_target_and_preserves_source():
    frame,config=setup();original=copy.deepcopy(config.channels[0])
    assert apply_channel_intervals(frame,config,'offset','A',['A','B','C'])==['B','C']
    assert config.channels[0]==original
    assert config.channels[1].offset.value==27.5 and config.channels[2].offset.value==32.5
    assert config.channels[1].offset.window==[2,4] and not config.channels[1].levels_confirmed
    config.channels[1].offset.window[0]=0;assert config.channels[0].offset.window==[2,4]


def test_reuse_baseline_and_multiple_bleaching_intervals():
    frame,config=setup();config.channels[0].baseline=Level('mean',14.5,[4,6])
    apply_channel_intervals(frame,config,'baseline','A',['B'])
    assert config.channels[1].baseline.value==33.5 and config.channels[1].offset.value==0
    apply_channel_intervals(frame,config,'fit','A',['B','C'])
    assert config.channels[2].fit_regions==[[1,3],[5,8]]
    config.channels[1].fit_regions[0][0]=0;assert config.channels[0].fit_regions[0][0]==1


def test_interval_transfer_validation_is_transactional():
    frame,config=setup();frame.loc[2:3,'C']=np.nan;original=copy.deepcopy(config.channels)
    with pytest.raises(ValueError):apply_channel_intervals(frame,config,'offset','A',['B','C'])
    assert config.channels==original
    with pytest.raises(ValueError,match='no mean interval'):apply_channel_intervals(frame,config,'offset','B',['C'])
