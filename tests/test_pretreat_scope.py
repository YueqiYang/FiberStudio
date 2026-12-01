import copy
import numpy as np
from fiberstudio.pretreat import process,config_from_dict
from test_multi_preview import view,app,await_work


def test_partial_bleach_accumulates_and_motion_keeps_other_channels(view):
    _,pre,_,errors=view;r=pre.record();cfg=copy.deepcopy(r['config']);cfg.channels=[c for c in cfg.channels if not c.derived_from]
    first,info=process(r['frame'],cfg,stage='bleach',selected_channels=['CH1-410'])
    assert 'CH1-410 | bleach' in first and 'CH1-470 | bleach' not in first
    second,info=process(r['frame'],cfg,stage='bleach',previous=(first,info),selected_channels=['CH1-470'])
    np.testing.assert_array_equal(first['CH1-410 | bleach'],second['CH1-410 | bleach'])
    output,details=process(r['frame'],cfg,stage='motion',previous=(second,info),selected_channels=['CH1-470'])
    assert 'CH1-470 | processed' in output and 'CH1-Ratio | processed' in output
    assert 'CH1-410 | processed' not in output
    cfg=config_from_dict(details['config'])
    final,_=process(r['frame'],cfg,stage='motion',previous=(output,details),selected_channels=['CH1-410'])
    np.testing.assert_array_equal(final['CH1-470 | processed'],output['CH1-470 | processed'])
    assert 'CH1-410 | processed' in final and not errors


def test_stage_buttons_use_chosen_channels_and_cancel(view,monkeypatch,app):
    _,pre,_,errors=view
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:None)
    monkeypatch.setattr(pre,'start_worker',lambda jobs:(_ for _ in ()).throw(AssertionError('Cancelled')))
    pre.confirm_levels();pre.run_bleach();pre.run_motion()
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:['CH1-410'])
    jobs=[];monkeypatch.setattr(pre,'start_worker',jobs.extend)
    for c in pre.config().channels:c.levels_confirmed=False
    pre.confirm_levels()
    assert pre.config().channels[0].levels_confirmed and not pre.config().channels[1].levels_confirmed
    pre.run_bleach();assert jobs[-1][5]==['CH1-410']
    pre.run_motion();assert jobs[-1][4:] == ('motion_only',['CH1-410'])
    assert not errors
