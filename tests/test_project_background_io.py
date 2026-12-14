import json,time,threading
import numpy as np
import pandas as pd
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle
from fiberstudio.result_cache import pack,unpack

def wait_io(window,app):
    deadline=time.monotonic()+20
    while window.project_busy() and time.monotonic()<deadline:app.processEvents();time.sleep(.005)
    settle(app);assert not window.project_busy()

def test_cache_detects_inplace_data_and_attrs_changes():
    f=pd.DataFrame({'a':[1.,2.],'b':[3.,4.]})
    first=pack(f);assert pack(f) is first
    f.loc[0,'a']=9.;second=pack(f);assert second!=first
    f.attrs['label']='changed';third=pack(f);assert third!=second
    loaded=unpack(third,frame=True);assert pack(loaded) is third


def test_async_save_open_and_clean_close(view,app,tmp_path,monkeypatch):
    window,pre,_,errors=view;target=tmp_path/'async.json'
    monkeypatch.setattr(window,'large_project',lambda:True)
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),'Project (*.json)'))
    import fiberstudio.project_io as io
    original=io.write_project;threads=[]
    def slow(*args):threads.append(threading.get_ident());time.sleep(.15);return original(*args)
    monkeypatch.setattr(io,'write_project',slow)
    start=time.monotonic();assert window.save_project();assert time.monotonic()-start<.5
    assert window.project_busy() and not window.close() and window.isVisible()
    wait_io(window,app);assert target.is_file() and threads[0]!=threading.get_ident()
    assert window.confirm_close_project()
    state=json.loads(target.read_text(encoding='utf-8'));state['test_padding']=' '*4500000;target.write_text(json.dumps(state),encoding='utf-8')
    before=pre.record()['result'].copy();start=time.monotonic();window.load_project(str(target),_reuse_window=True);assert time.monotonic()-start<.5
    wait_io(window,app);pd.testing.assert_frame_equal(before,pre.record()['result'],check_dtype=False,atol=1e-13)
    assert window.file_menu_button.isEnabled() and not errors

def test_save_before_close_waits_for_atomic_write(view,app,tmp_path,monkeypatch):
    window,_,_,errors=view;target=tmp_path/'close.json'
    monkeypatch.setattr(window,'large_project',lambda:True)
    monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),'Project (*.json)'))
    monkeypatch.setattr(W.QMessageBox,'question',lambda *a,**k:W.QMessageBox.Save)
    assert not window.close();wait_io(window,app);settle(app)
    assert target.is_file() and window._project_closed and not window.isVisible() and not errors


def test_legacy_json_result_stays_readable_and_can_upgrade():
    import base64,zlib
    from fiberstudio.result_cache import defer_results,resolve_results
    frame=pd.DataFrame({'time':[0.,1.],'value':[np.nan,1.23456789012345],'label':['a','']});frame.attrs={'events':[1]}
    legacy=base64.b64encode(zlib.compress(json.dumps({'table':frame.to_json(orient='split',double_precision=15),'attrs':frame.attrs}).encode())).decode()
    restored=unpack(legacy,frame=True)
    assert pack(restored)==legacy
    with defer_results():pending={'frame':pack(restored)}
    upgraded=resolve_results(pending)['frame'];assert base64.b64decode(upgraded).startswith(b'PK')
    pd.testing.assert_frame_equal(unpack(upgraded,frame=True),restored)
