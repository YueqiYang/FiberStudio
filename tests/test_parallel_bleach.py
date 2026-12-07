import copy,threading
import numpy as np,pandas as pd,pytest
from fiberstudio import pretreat as pre

def test_parallel_fits_match_serial_and_isolate_channel_failure(monkeypatch):
    x=np.linspace(0,100,12000);frame=pd.DataFrame({'Time':x,'Events':0})
    for i in range(3):frame[f'CH{i}-470']=100+20*np.exp(-x/(20+i))
    cfg=pre.Config('synthetic','Time','Events',channels=[pre.Channel(f'CH{i}-470',model='single',baseline=pre.Level(value=100)) for i in range(3)])
    original=pre.fit_curve;threads=[]
    def measured(*a,**k):threads.append(threading.get_ident());return original(*a,**k)
    monkeypatch.setattr(pre,'fit_curve',measured)
    table,details=pre.process(frame,cfg,stage='bleach');assert any(t!=threading.get_ident() for t in threads)
    for channel in cfg.channels:
        curve,fit=original(x,frame[channel.name].to_numpy(),100,channel,np.ones(len(x),bool))
        np.testing.assert_allclose(table[channel.name+' | fit'],curve,rtol=1e-10,atol=1e-10)
    broken=copy.deepcopy(cfg);broken.channels[1].baseline.value=-1
    table,details=pre.process(frame,broken,stage='bleach')
    assert 'CH1-470' in details['channel_errors'] and 'CH0-470 | fit' in table and 'CH2-470 | fit' in table
    with pytest.raises(InterruptedError):pre.process(frame,cfg,stage='bleach',cancelled=lambda:True)
