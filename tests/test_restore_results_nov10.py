import copy
import numpy as np
import pandas as pd
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result
from fiberstudio.pretreat import Config,Channel,Level,process
from fiberstudio.result_cache import pack,unpack

def test_result_cache_retains_attrs_and_missing_values():
    f=pd.DataFrame({'Time(s)':[0.,1.],'signal':[1.25,np.nan],'event':['a','']});f.attrs={'rwd_onset_rows':[0]}
    restored=unpack(pack(f),frame=True)
    pd.testing.assert_frame_equal(f,restored,check_dtype=False);assert restored.attrs==f.attrs

def test_open_saved_results_never_runs_workers(view,app,monkeypatch):
    w,pre,panel,errors=view
    w.set_project_mode('files');w.analysis_done(aligned_result(pre));state=w.session_snapshot();expected=pre.record()['result'].copy();matrix=next(iter(w.result.channels.values())).matrix.copy();history=copy.deepcopy(w.log.entries)
    monkeypatch.setattr(pre,'start_worker',lambda *a:(_ for _ in ()).throw(AssertionError('Must restore cached results')))
    w.restore_project(state);settle(app)
    assert not w.project_busy() and w.file_menu_button.isEnabled()
    pd.testing.assert_frame_equal(pre.record()['result'],expected,check_dtype=False,atol=1e-13)
    np.testing.assert_allclose(next(iter(w.result.channels.values())).matrix,matrix,equal_nan=True)
    assert w.log.entries==history and not errors

def test_bleach_channel_error_does_not_discard_other_channel():
    t=np.arange(0,60,.1);f=pd.DataFrame({'Time':t,'Events':0,'good':100+np.sin(t),'bad':50+np.sin(t)})
    c=Config('file','Time','Events',channels=[Channel('good','ch1',model='none',baseline=Level(value=100)),Channel('bad','ch2',model='single',baseline=Level(value=10),offset=Level(value=20))])
    out,details=process(f,c,stage='bleach')
    assert 'good | bleach' in out and 'bad | bleach' not in out
    assert 'good' in details['channels'] and any('bad' in text for text in details['warnings'])

def test_exponential_page_sets_current_window_fall(view,app):
    w,pre,_,errors=view;k=pre.research.kinetic;k.refresh();k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('exponential'));settle(app)
    k.windows.setCurrentCell(0,0);k.fit_direction.setCurrentIndex(k.fit_direction.findData('fall'));settle(app)
    assert k.windows.cellWidget(0,3).currentData()=='fall'
    assert k.windows_options()[0]['direction']=='fall' and not errors


def test_nonpositive_fit_failure_isolated(monkeypatch):
    import fiberstudio.pretreat as pre
    t=np.arange(0,60,.1);f=pd.DataFrame({'Time':t,'Events':0,'good':100+np.sin(t),'bad':50+np.sin(t)})
    config=Config('file','Time','Events',channels=[Channel('bad','ch2',model='single',baseline=Level(value=50)),Channel('good','ch1',model='single',baseline=Level(value=100))])
    def fake_fit(time,raw,level,channel,mask,cancelled=None):return np.full(len(time),-1 if channel.name=='bad' else 100.),dict(converged=True)
    monkeypatch.setattr(pre,'fit_curve',fake_fit)
    out,details=process(f,config,stage='bleach')
    assert list(details['channel_errors'])==['bad'] and 'good | bleach' in out
    assert 'bad | bleach' not in out
