from PyQt5 import QtWidgets as W
from test_multi_preview import view,app

def test_menu_zip_selection_and_cancel(view,monkeypatch):
    w,_,_,errors=view;calls=[]
    assert w.file_menu.actions()[-1] is w.zip_update_action
    monkeypatch.setattr(w,'restart_application',lambda **kw:calls.append(kw))
    monkeypatch.setattr(W.QFileDialog,'getOpenFileName',lambda *a:('',''))
    w.update_from_zip();assert not calls
    monkeypatch.setattr(W.QFileDialog,'getOpenFileName',lambda *a:('new Windows.zip',''))
    w.update_from_zip();assert calls==[{'package':'new Windows.zip'}]
    monkeypatch.setattr(w,'project_busy',lambda:True)
    w.update_from_zip();assert len(calls)==1 and errors


def test_zip_restart_failure_keeps_data_and_uses_chosen_package(view,app,tmp_path,monkeypatch):
    import json,time
    from test_updating import feed
    from test_multi_preview import settle
    w,pre,_,errors=view;_,package=feed(tmp_path,version='99.0.0')
    monkeypatch.setattr(w,'installation_directory',lambda:tmp_path/'versions')
    launches=[];monkeypatch.setattr(w,'launch_detached',lambda p,a:launches.append((p,a)) or False)
    original=pre.record()['result'].copy();w.restart_application(package=str(package))
    deadline=time.monotonic()+30
    while w.update_worker.isRunning() and time.monotonic()<deadline:settle(app)
    settle(app)
    assert launches and '99.0.0-' in launches[0][0]
    assert w.isVisible() and w.root.isEnabled() and errors
    state=json.loads(w._restart_state_path.read_text(encoding='utf-8'))
    assert state['view']['pretreat']['records'][0]['computed']['frame']
    import pandas as pd
    pd.testing.assert_frame_equal(pre.record()['result'],original)
