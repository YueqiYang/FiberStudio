import copy
from dataclasses import asdict
import numpy as np
import pandas as pd
import pytest
from fiberstudio.pretreat import Config,Channel,Level,remap_columns


def fixture():
    t=np.arange(100.)
    frame=pd.DataFrame({'Time':t*1000,'Events':np.zeros(100,int),'OtherEvents':np.ones(100,int),'CH1-410':100+t/50,'CH1-470':200+t/30,'Extra':300+t})
    channels=[Channel('CH1-410','custom region',enabled=False,offset=Level('mean',2,[2,8]),baseline=Level('mean',100,[8,15]),model='pls',beta=7.123,fit_regions=[[3,30],[50,80]]),Channel('CH1-470','custom region',offset=Level(value=3),baseline=Level(value=201),motion='ratio',reference='CH1-410',ratio_output='channel',ratio_channel_name='CH1-Ratio'),Channel('CH1-Ratio','custom region',derived_from='CH1-470',derived_reference='CH1-410',baseline=Level(value=2),model='linear',fit_regions=[[4,60]])]
    config=Config('data.csv','Time','Events',unit='ms',channels=channels,f0_window=[5,12],curve={'method':'mean','window_s':2},zscore=True)
    return frame,config


def test_unchanged_mapping_preserves_every_parameter_and_absent_derived_signal():
    frame,config=fixture();before=asdict(config)
    updated=remap_columns(frame,config,'Time','Events','ms')
    assert asdict(updated)==before and asdict(config)==before
    assert updated.channels[-1].derived_from=='CH1-470'


def test_event_mapping_change_keeps_calibration_models_and_derived_dependencies():
    frame,config=fixture();before=asdict(config)
    updated=remap_columns(frame,config,'Time','OtherEvents','ms')
    for old in config.channels:
        assert asdict(next(c for c in updated.channels if c.name==old.name))==asdict(old)
    assert updated.zscore and updated.f0_window==[5,12] and updated.curve==config.curve
    assert any(c.name=='Extra' for c in updated.channels)
    assert not any(c.name=='Events' for c in updated.channels)
    assert asdict(config)==before


def test_time_unit_change_preserves_seconds_intervals_but_requires_reconfirmation():
    frame,config=fixture()
    for channel in config.channels:channel.levels_confirmed=True
    updated=remap_columns(frame,config,'Time','Events','s')
    for old in config.channels:
        new=next(c for c in updated.channels if c.name==old.name)
        assert new.offset==old.offset and new.baseline==old.baseline and new.fit_regions==old.fit_regions
        assert not new.levels_confirmed
    assert updated.f0_window==config.f0_window


def test_invalid_mapping_leaves_original_config_untouched():
    frame,config=fixture();before=copy.deepcopy(asdict(config))
    with pytest.raises(ValueError):remap_columns(frame,config,'Events','OtherEvents','ms')
    assert asdict(config)==before
