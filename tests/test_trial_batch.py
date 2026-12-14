import numpy as np
import pandas as pd
import pytest
from PyQt5 import QtCore,QtWidgets as W
from fiberstudio.core import Source,Settings,analyze
from fiberstudio.aligned_analysis import aligned_records
from test_multi_preview import view,app,settle,await_work


def sources(tmp_path):
    t=np.arange(0,40,.1);events=np.zeros(len(t),int);events[[100,200]]=1
    return [Source(str(tmp_path/f'F{i}.csv'),pd.DataFrame({'Time':t,'Events':events,'A':np.sin(t)+offset}),'Time','Events',['A'],animal=f'M{i}') for i,offset in enumerate((1.,10.),1)]


def test_batch_keeps_trials_means_and_mean_records_separate(tmp_path):
    src=sources(tmp_path);settings=Settings(mode='trials',trial_batch=True,input_kind='dff',window_start=-1,window_end=3,step=.1)
    result=analyze(src,settings)
    assert len(result.channels)==2
    channels=list(result.channels.values());assert all(c.matrix.shape[0]==2 for c in channels)
    np.testing.assert_allclose(channels[1].mean-channels[0].mean,9.)
    assert {c.source_label for c in channels}=={'F1.csv','F2.csv'}
    records,_=aligned_records(result);assert len(records)==4
    means,_=aligned_records(result,True);assert len(means)==2
    settings.trial_batch=False
    with pytest.raises(ValueError,match='exactly one'):analyze(src,settings)


def test_batch_statistics_scope_and_project_results_roundtrip(view,app,tmp_path,monkeypatch):
    window,pre,_,errors=view;src=sources(tmp_path)
    window.set_project_mode('trials');window.trial_batch.setChecked(True);window.sources=src;window.refresh_files()
    result=analyze(src,Settings(mode='trials',trial_batch=True,input_kind='dff',window_start=-1,window_end=3,step=.1));window.analysis_done(result)
    panel=window.aligned_workspace;stats=panel.statistics
    stats.windows.item(0,1).setText('0');stats.windows.item(0,2).setText('2')
    first=[i for i,r in enumerate(panel.records) if r['aligned_identity']['file']==src[0].path]
    monkeypatch.setattr(panel,'choose_analysis_scope',lambda:first)
    stats.calculate();await_work(pre,app)
    while stats.busy():app.processEvents()
    assert len(stats.frame)==2 and all(panel.records[i].get('statistics') is None for i in range(len(panel.records)) if i not in first)
    from fiberstudio.result_cache import analysis_pack,analysis_unpack
    restored=analysis_unpack(analysis_pack(result))
    assert restored.settings.trial_batch and len(restored.channels)==2
    assert [c.source_label for c in restored.channels.values()]==['F1.csv','F2.csv']
    assert window.session_snapshot()['settings']['trial_batch'] and not errors


@pytest.mark.parametrize('choice',['current','checked','cancel'])
def test_batch_post_alignment_scope_and_file_checks(view,app,tmp_path,monkeypatch,choice):
    window,_,_,errors=view;src=sources(tmp_path)
    window.set_project_mode('trials');window.trial_batch.setChecked(True);window.sources=src;window.refresh_files()
    result=analyze(src,Settings(mode='trials',trial_batch=True,input_kind='dff',window_start=-1,window_end=3,step=.1));window.analysis_done(result);settle(app)
    window.file_list.item(1).setCheckState(QtCore.Qt.Unchecked)
    assert window.result is result
    panel=window.aligned_workspace
    def choose(box):
        wanted={'current':'当前文件','checked':'勾选文件','cancel':'取消'}[choice]
        box.clickedButton=lambda:next(b for b in box.buttons() if b.text()==wanted)
        return 0
    monkeypatch.setattr(W.QMessageBox,'exec_',choose)
    indices=panel.choose_analysis_scope()
    if choice=='cancel':assert indices is None
    else:assert len(indices)==2 and {panel.records[i]['aligned_identity']['file'] for i in indices}=={src[0].path}
    assert not errors
