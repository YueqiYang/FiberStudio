import copy
import numpy as np
from fiberstudio.pretreat import process,calculate_normalized,config_from_dict
from test_multi_preview import view,app,await_work


def test_motion_then_normalization_uses_cached_final_signal(view,monkeypatch):
    _,pre,_,_=view;r=pre.record();cfg=copy.deepcopy(r['config'])
    cfg.channels=[c for c in cfg.channels if not c.derived_from]
    expected,_=process(r['frame'],cfg)
    motion,info=process(r['frame'],cfg,normalize_result=False)
    assert info['stage']=='motion_only'
    assert not any(c.endswith((' | dF_F0',' | dR_R0',' | zscore')) for c in motion)
    monkeypatch.setattr('fiberstudio.pretreat.fit_curve',lambda *a,**k:(_ for _ in ()).throw(AssertionError('Must not refit')))
    cfg=config_from_dict(info['config'])
    result,details=calculate_normalized(motion,cfg,info)
    for c in expected:np.testing.assert_allclose(expected[c],result[c])
    assert details['stage']=='motion'
    cfg.f0_window=[10,20]
    changed,_=calculate_normalized(result,cfg,details,['CH1-410'])
    np.testing.assert_array_equal(changed['CH1-470 | dF_F0'],result['CH1-470 | dF_F0'])
    assert not np.array_equal(changed['CH1-410 | dF_F0'],result['CH1-410 | dF_F0'])


def test_ui_fourth_step_and_f0_edit_retains_motion(view,monkeypatch,app):
    _,pre,_,errors=view
    monkeypatch.setattr(pre,'choose_stage_channels',lambda:['CH1-410'])
    pre.run_motion();await_work(pre,app)
    r=pre.record()
    assert r['details']['stage']=='motion_only' and r['motion_result'] is not None
    assert 'CH1-410 | dF_F0' not in r['result']
    pre.f0_end.setValue(8);pre.apply_global()
    assert r['motion_result'] is not None and r['result'] is None
    pre.run_normalization();await_work(pre,app)
    assert 'CH1-410 | dF_F0' in r['result'] and not errors
