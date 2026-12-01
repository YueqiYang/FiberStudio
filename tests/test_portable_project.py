import json
import pandas as pd
from test_multi_preview import view,app
from fiberstudio.core import Source
from fiberstudio.project_io import read_project

class Worker:
    class Progress:
        def emit(self,*args):pass
    progress=Progress()
    def check(self):pass

def test_embedded_project_restores_without_any_source_files(view,tmp_path,monkeypatch):
    window,pre,_,errors=view
    original=pre.record()['frame'].copy(deep=True)
    frame=pd.DataFrame({'time':[0.,1.,2.],'events':[0,1,0],'signal':[1.,2.,3.]})
    frame.attrs={'file_identity':{'animal':'001','session':'day1'}}
    window.sources=[Source(str(tmp_path/'missing.csv'),frame,'time','events',['signal'],animal='001')]
    state=window.session_snapshot()
    import fiberstudio.app as appmod
    import fiberstudio.pretreat_ui as premod
    import fiberstudio.project_io as iomod
    def forbidden(*a,**k):raise AssertionError('Project must not read external source')
    for module in (appmod,premod,iomod):monkeypatch.setattr(module,'read_table',forbidden)
    window.restore_project(state)
    pd.testing.assert_frame_equal(window.sources[0].frame,frame)
    pd.testing.assert_frame_equal(pre.record()['frame'],original)
    assert window.sources[0].animal=='001'
    path=tmp_path/'moved.json';path.write_text(json.dumps(state),encoding='utf-8')
    _,prepared=read_project(path,Worker())
    window.restore_project(state,prepared=prepared)
    pd.testing.assert_frame_equal(window.sources[0].frame,frame)
    pd.testing.assert_frame_equal(pre.record()['frame'],original)
    assert not errors
