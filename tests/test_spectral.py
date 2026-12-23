import pytest
import numpy as np
from scipy import signal
from fiberstudio.spectral import DEFAULTS, analyze, aggregate, ranges

t=np.arange(0,300,.05)
a=np.sin(2*np.pi*.5*t)
b=np.sin(2*np.pi*.5*(t-.5))
opts=dict(DEFAULTS,low=.05,high=3.,window=40.,bands='.3,.7,peak')

@pytest.mark.parametrize('method',['Welch','FFT','Multitaper'])
def test_power(method):
    r=analyze(t,a,dict(opts,method=method))
    assert abs(r['stats'].iloc[0].peak_Hz-.5)<.08
    assert r['stats'].iloc[0].AUC==pytest.approx(.5,abs=.005)
    if method=='Welch':
        f,p=signal.welch(a,20,nperseg=800)
        np.testing.assert_allclose(r['spectrum'].PSD,p[2:121],atol=1e-8)

@pytest.mark.parametrize('method',['STFT','CWT','WTC'])
def test_maps(method):
    o=dict(opts,method=method,mode='Pair' if method=='WTC' else 'TF')
    r=analyze(t,a,o,b if method=='WTC' else None)
    df=r['spectrum']
    if method=='WTC':
        assert .98<df['mean'].iloc[np.argmin(abs(df.Hz-.5))]<=1
    else:
        assert abs(df.Hz.iloc[df['mean'].idxmax()]-.5)<.04
    assert 'band_peak' in r['traces'][0]

def test_pair():
    r=analyze(t,a,dict(opts,mode='Pair'),b)
    row=r['spectrum'].iloc[r['spectrum'].PSD.idxmax()]
    assert row.coherence==pytest.approx(1) and row.phase_deg==pytest.approx(90)
    with pytest.raises(ValueError):analyze(t,a,dict(opts,mode='Pair',window=300),b)

@pytest.mark.parametrize('norm,value',[('reference',3),('max',0),('frequency',0),('total',0)])
def test_normalization(norm,value):
    r=analyze(t,2*a,dict(opts,norm=norm,anchor=.5),reference=(t,a,None))
    assert r['spectrum']['diff'].abs().max()==pytest.approx(value,abs=1e-9)

@pytest.mark.parametrize('mode,value',[('percent',300),('dB',6.0206),('ratio',4)])
def test_baseline(mode,value):
    r=analyze(t,np.where(t>150,2*a,a),dict(opts,method='STFT',base=mode))
    assert r['maps'][0][1][18,-1]==pytest.approx(value,abs=.001)

def test_gaps():
    y=a.copy();y[1500:2000]=np.nan
    r=analyze(t,y,dict(opts,method='STFT'))
    assert len(r['maps'])==2 and r['qc']['blocks']==2
    with pytest.raises(ValueError):analyze(t,y,dict(opts,method='FFT'))
    with pytest.raises(ValueError):analyze(t[::-1],a,opts)
    with pytest.raises(ValueError):ranges('1,1')
    with pytest.raises(ValueError):analyze(t,a,dict(opts,low=12,high=15))
    df=analyze(t,a,opts)['spectrum']
    g=aggregate([('A',df),('A',df),('B',df)],'power')
    assert (g.n==2).all() and (g.SEM==0).all()

