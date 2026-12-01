import numpy as np
import pandas as pd
from test_multi_preview import view,app
from fiberstudio.core import read_table,analyze


def test_import_both_metrics_then_switch_analysis_type_without_reimport(view,tmp_path,monkeypatch):
    window,_,_,errors=view;paths=[]
    for i in range(2):
        time=np.arange(101.)*.1
        frame=pd.DataFrame({'Time(s)':time,'Events':np.where(np.arange(101)==50,1,0),
            'X | dF_F0':time*.01+i,'X | zscore':100+time*2+i*10,'Y | dF_F0':time,'Y | zscore':time*3})
        path=tmp_path/f'{i}.csv';frame.to_csv(path,index=False);paths.append(path)
    def choose(parent,path,*args):
        frame=read_table(path);selection=dict(time='Time(s)',event='Events',signals=['X | dF_F0','X | zscore'],unit='s',options={})
        return frame,selection,selection
    monkeypatch.setattr('fiberstudio.import_preview.choose_import',choose)
    window.set_project_mode('files');window.import_paths(paths)
    assert not errors and len(window.sources)==2
    assert all({'X | dF_F0','X | zscore'}.issubset(s.frame) for s in window.sources)
    assert all(s.signals==['X | dF_F0'] for s in window.sources)
    window.input_kind.setCurrentIndex(window.input_kind.findData('z'))
    assert all(s.signals==['X | zscore'] for s in window.sources)
    result=analyze(window.sources,window.settings())
    assert len(result.channels)==1
    channel=next(iter(result.channels.values()));zero=int(np.argmin(abs(channel.time)))
    np.testing.assert_allclose(channel.matrix[:,zero],[110,120])
    window.input_kind.setCurrentIndex(window.input_kind.findData('dff'))
    assert all(s.signals==['X | dF_F0'] for s in window.sources)
    assert not errors


def test_missing_metric_does_not_switch_choice_or_analyze_wrong_scale(view,tmp_path):
    window,_,_,errors=view;paths=[]
    for i in range(2):
        frame=pd.DataFrame({'Time(s)':[0.,1.,2.,3.],'Events':[0,1,0,0],'X | dF_F0':[.1,.2,.3,.4]})
        if i==0:frame['X | zscore']=[1.,2.,3.,4.]
        path=tmp_path/f'{i}.csv';frame.to_csv(path,index=False);paths.append(path)
    window.set_project_mode('files');window.import_paths(paths,interactive=False)
    assert not errors
    window.input_kind.setCurrentIndex(window.input_kind.findData('z'))
    assert window.input_kind.currentData()=='z'
    assert window.sources[0].signals==['X | zscore'] and not window.sources[1].signals
    assert not errors
    window.run_analysis()
    assert len(errors)==1 and 'Selected input type is missing' in errors[0]
    assert window.worker is None
