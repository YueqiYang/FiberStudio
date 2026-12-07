import time,threading,json
from PyQt5 import QtCore
from test_multi_preview import view,app,settle,await_work

def test_checkpoint_io_runs_off_gui_and_retains_recoverable_data(view,app,monkeypatch):
    import fiberstudio.updating as updating
    from fiberstudio.result_cache import unpack
    w,pre,_,errors=view;original=updating.atomic_json;threads=[];heartbeats=[]
    def slow(path,data):
        threads.append(threading.get_ident());time.sleep(.2);return original(path,data)
    monkeypatch.setattr(updating,'atomic_json',slow)
    timer=QtCore.QTimer();timer.timeout.connect(lambda:heartbeats.append(1));timer.start(10)
    start=time.perf_counter();pre.start_worker([(0,pre.record()['result'],pre.config(),pre.record()['details'])]);elapsed=time.perf_counter()-start
    await_work(pre,app);timer.stop()
    assert elapsed<.2 and threads and all(t!=threading.get_ident() for t in threads) and len(heartbeats)>3
    path=max((w.preference_path.parent/'recovery').glob('*.json'),key=lambda p:p.stat().st_mtime)
    from fiberstudio.checkpoint_store import read_project_json
    state=read_project_json(path);frame=unpack(state['view']['pretreat']['records'][0]['computed']['frame'],frame=True)
    assert len(frame)==len(pre.record()['frame']) and pre.worker.timings['checkpoint_s']>=.2 and not errors


def test_resolve_shared_frame_encodes_once_and_detects_later_changes(monkeypatch):
    import pandas as pd
    import fiberstudio.result_cache as cache
    frame=pd.DataFrame({'x':[1.,2.]});calls=[];original=cache.pack
    def count(value,**kwargs):calls.append(value);return original(value,**kwargs)
    with cache.defer_results():snapshot=[cache.pack(frame),cache.pack(frame)]
    monkeypatch.setattr(cache,'pack',count)
    first=cache.resolve_results(snapshot);assert len(calls)==1 and first[0] is first[1]
    frame.iloc[0,0]=9.;second=cache.resolve_results(snapshot);assert len(calls)==2 and first[0]!=second[0]

def test_failed_or_cancelled_checkpoint_never_starts_calculation(app,tmp_path,monkeypatch):
    import pandas as pd
    import fiberstudio.pretreat_ui as ui
    import fiberstudio.updating as updating
    from fiberstudio.pretreat import Config
    calls=[];monkeypatch.setattr(ui,'process',lambda *a,**k:calls.append(1))
    frame=pd.DataFrame({'x':[1.,2.]});jobs=[(0,frame,Config('source.csv','x',''),None)]
    worker=ui.PretreatWorker(jobs);worker.checkpoint=(tmp_path/'checkpoint.json',{})
    monkeypatch.setattr(updating,'atomic_json',lambda *a:(_ for _ in ()).throw(OSError('disk failure')))
    outcomes=[];worker.completed.connect(lambda a,b:outcomes.append((a,b)));worker.run()
    assert not calls and outcomes[0][1] and not (tmp_path/'checkpoint.json').exists()
    cancelled=ui.PretreatWorker(jobs);cancelled.checkpoint=(tmp_path/'cancelled.json',{})
    monkeypatch.setattr(cancelled,'isInterruptionRequested',lambda:True);outcomes=[];cancelled.completed.connect(lambda a,b:outcomes.append((a,b)));cancelled.run()
    assert not calls and outcomes==[([],[])] and not (tmp_path/'cancelled.json').exists()
