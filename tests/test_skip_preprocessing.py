import copy
import numpy as np
import pandas as pd
from fiberstudio.pretreat import Config,Channel
from fiberstudio.pretreat_skip import bypass_preprocessing
from test_multi_preview import view,app,await_work


def test_bypass_existing_normalized_metrics_preserves_negative_nan_values():
    table=pd.DataFrame({'Time':np.arange(5.),'Events':[0,1,0,0,2],'A | dR_R0':[-.2,0,.3,np.nan,.1],'A | zscore':[-2,0,3,np.nan,1.]})
    config=Config('a.csv','Time','Events',channels=[Channel('A | dR_R0'),Channel('A | zscore')])
    before=table.copy(deep=True);out,details=bypass_preprocessing(table,config)
    for name in ('A | dR_R0','A | zscore'):np.testing.assert_allclose(out[name],table[name],equal_nan=True)
    assert [c['name'] for c in details['config']['channels']]==['A']
    assert details['skipped_stages']==['levels','bleach','motion','normalize']
    pd.testing.assert_frame_equal(before,table)


def test_skip_all_opens_multi_preview_without_normalization(view,app,monkeypatch):
    _,pre,_,errors=view;original=pre.record()['frame'].copy(deep=True)
    monkeypatch.setattr(pre,'ask_skip_mode',lambda:'all');monkeypatch.setattr(pre,'ask_bypass_kind',lambda records:'dff')
    pre.skip_preprocessing(1);await_work(pre,app)
    assert not errors and pre.tabs.currentWidget() is pre.multi_preview
    for channel in pre.config().channels:
        np.testing.assert_allclose(pre.record()['result'][channel.name+' | dF_F0'],original[channel.name],equal_nan=True)
    assert pre.record()['details']['stage']=='bypass'
    state=pre.snapshot(commit=False);assert state['records'][0]['config']['import_options']['bypassed_preprocessing']


def test_skip_background_then_bleach_then_motion(view,app,monkeypatch):
    _,pre,_,errors=view
    monkeypatch.setattr(pre,'ask_skip_mode',lambda:'current')
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:[c.name for c in pre.config().channels])
    pre.skip_preprocessing(0)
    assert pre.record()['result'] is None and all(c.offset.value==0 and c.levels_confirmed for c in pre.config().channels)
    pre.skip_preprocessing(1);await_work(pre,app)
    assert pre.record()['bleach_result'] is not None
    pre.skip_preprocessing(2);await_work(pre,app)
    assert pre.record()['motion_result'] is not None and not errors
    assert all(c.motion=='none' for c in pre.config().channels)
