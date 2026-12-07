import numpy as np,pytest
from pathlib import Path

def test_fft_pairwise_missing_matches_direct():
    from fiberstudio.fast_correlation import pearson_lags
    rng=np.random.default_rng(5);x=rng.normal(size=4000);y=np.roll(x,4)+rng.normal(size=4000)*.2;x[100:180]=np.nan;y[800:900]=np.nan
    r,n=pearson_lags(x,y,30)
    for index,k in enumerate(range(-30,31)):
        a,b=(x[:-k],y[k:]) if k>0 else (x[-k:],y[:k]) if k<0 else (x,y)
        good=np.isfinite(a)&np.isfinite(b)
        assert n[index]==good.sum();np.testing.assert_allclose(r[index],np.corrcoef(a[good],b[good])[0,1],atol=1e-12)

def test_checkpoint_deduplicates_and_detects_corruption(tmp_path):
    from fiberstudio.checkpoint_store import write_checkpoint,read_project_json
    data={'frame':'A'*10000,'copy':'A'*10000,'version':1}
    for i in range(3):write_checkpoint(tmp_path/f'{i}.json',data)
    blobs=list((tmp_path/'_blobs').glob('*.blob'));assert len(blobs)==1
    assert read_project_json(tmp_path/'2.json')==data
    blobs[0].write_text('bad')
    with pytest.raises(ValueError):read_project_json(tmp_path/'2.json')
    write_checkpoint(tmp_path/'3.json',data)
    assert read_project_json(tmp_path/'3.json')==data

@pytest.mark.parametrize('scale,offset',[(1e-8,0),(1,1e8)])
def test_fft_amplitude_and_offset(scale,offset):
    from fiberstudio.fast_correlation import pearson_lags
    rng=np.random.default_rng(25);x=rng.normal(size=4000)*scale+offset;y=np.roll(x,3)
    actual,_=pearson_lags(x,y,10)
    for index,k in enumerate(range(-10,11)):
        a,b=(x[:-k],y[k:]) if k>0 else (x[-k:],y[:k]) if k<0 else (x,y)
        np.testing.assert_allclose(actual[index],np.corrcoef(a,b)[0,1],atol=1e-12)

def test_adaptive_plot_returns_full_local_samples():
    from matplotlib.figure import Figure
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from fiberstudio.plots import adaptive_line
    figure=Figure();FigureCanvasAgg(figure);ax=figure.subplots();x=np.arange(200000.);y=np.sin(x);y[12345]=100
    line=adaptive_line(ax,x,y);assert len(line.get_xdata())<10000 and max(line.get_ydata())==100
    ax.set_xlim(12000,12500)
    assert len(line.get_xdata())>=500 and max(line.get_ydata())==100
    np.testing.assert_array_equal(line._fiber_full_trace[1],y)

def test_fit_cache_invalidates_mutations_and_copies_results():
    from fiberstudio.fit_cache import cached_fit
    from fiberstudio.pretreat import Channel
    calls=[];x=np.arange(30.);y=x.copy();mask=np.ones(30,bool)
    def compute(*args):calls.append(1);return args[1].copy(),{'converged':True}
    c=Channel('cache-test',model='single')
    first,_=cached_fit(compute,x,y,1,c,mask);first[0]=999
    second,_=cached_fit(compute,x,y,1,c,mask);assert len(calls)==1 and second[0]==0
    y[0]=2;cached_fit(compute,x,y,1,c,mask);assert len(calls)==2
