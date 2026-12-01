import numpy as np
import pandas as pd
import pytest
from fiberstudio.curves import process_curves
from fiberstudio.pretreat_stats import window_statistics,integrate_window,calculate_statistics
from fiberstudio.core import detect_events


def table(t,values,events=None):
    return pd.DataFrame({'Time(s)':t,'Events':np.zeros(len(t),int) if events is None else events,
                         'A | raw':np.array(values)+100,'A | processed':values,
                         'A | dF_F0':np.array(values)/100,'A | zscore':np.array(values)/2})


def test_centered_mean_uses_time_neighborhood_and_preserves_source():
    t=np.array([0.,.2,.7,1.,2.]);y=np.array([1.,2.,4.,8.,16.]);source=table(t,y)
    out,info=process_curves(source,dict(smooth=True,window_s=1.))
    expected=np.array([np.mean(y[(t>=x-.5)&(t<=x+.5)]) for x in t])
    np.testing.assert_allclose(out['A | processed'],expected)
    np.testing.assert_allclose(out['A | dF_F0'],expected/100)
    np.testing.assert_allclose(out['A | zscore'],expected/2)
    np.testing.assert_equal(out['A | raw'],y+100)
    np.testing.assert_equal(source['A | processed'],y)
    assert info['order'].startswith('after')


def test_smoothing_never_bridges_nan_or_long_time_gaps():
    t=np.r_[np.arange(5.),100+np.arange(5.)];y=np.array([1,1,np.nan,10,10,100,100,100,100,100.])
    out,_=process_curves(table(t,y),dict(smooth=True,window_s=500))
    np.testing.assert_allclose(out['A | processed'],y,equal_nan=True)


def test_decimation_selects_every_nth_point_without_changing_time_or_events():
    t=np.arange(10.);out,info=process_curves(table(t,t),dict(downsample=True,stride=3,preserve_events=False))
    np.testing.assert_equal(out['Time(s)'].to_numpy(),[0,3,6,9])
    np.testing.assert_equal(out['A | processed'].to_numpy(),[0,3,6,9])
    assert info['output_rows']==4


def test_decimation_preserves_two_same_code_event_runs_and_missing_markers():
    t=np.arange(12.);e=np.zeros(12,int);e[[1,7]]=1;y=t.copy();y[4:6]=np.nan
    source=table(t,y,e);out,info=process_curves(source,dict(downsample=True,stride=5))
    assert [e['time'] for e in detect_events(out['Time(s)'].to_numpy(),out.Events.to_numpy())]==[1,7]
    assert out['A | processed'].isna().any()
    assert info['extra_boundary_rows']>0


@pytest.mark.parametrize('method',['savgol','butterworth'])
def test_other_filters_keep_constant_and_do_not_shift_time(method):
    t=np.arange(0,20,.1);source=table(t,np.full(len(t),2.))
    out,_=process_curves(source,dict(smooth=True,method=method,window_s=1,cutoff_hz=2))
    np.testing.assert_allclose(out['A | processed'],2.,atol=1e-10)
    np.testing.assert_equal(out['Time(s)'],t)


def test_invalid_nyquist_and_stride_are_rejected():
    source=table(np.arange(20.),np.arange(20.))
    with pytest.raises(ValueError,match='Nyquist'):process_curves(source,dict(smooth=True,method='butterworth',cutoff_hz=1))
    with pytest.raises(ValueError):process_curves(source,dict(stride=0))


def test_statistics_extrema_ties_mean_sample_sd_and_signed_areas():
    t=np.arange(4.);y=np.array([-1.,1.,1.,-1.])
    result=window_statistics(t,y,1,3,origin=1)
    assert result['n']==3 and result['mean']==pytest.approx(1/3)
    assert result['sd']==pytest.approx(np.std([1,1,-1],ddof=1))
    assert result['maximum_time_s']==0 and result['minimum_time_s']==2
    assert result['auc']==pytest.approx(1)
    assert result['positive_auc']==pytest.approx(1.25)
    assert result['negative_auc']==pytest.approx(-.25)
    assert result['time_weighted_mean']==pytest.approx(.5)


def test_auc_interpolates_boundaries_using_real_time():
    result=window_statistics(np.array([0.,2.,4.]),np.array([0.,2.,4.]),.5,3.5)
    assert result['auc']==pytest.approx(6.) and result['coverage']==pytest.approx(1.)
    assert result['n']==1 and np.isnan(result['sd'])


def test_auc_does_not_bridge_missing_values_or_long_sampling_gaps():
    result=window_statistics(np.array([0.,1.,2.]),np.array([0.,np.nan,2.]),0,2)
    assert result['n']==2 and np.isnan(result['auc']) and result['coverage']==0
    auc,_,_,duration=integrate_window(np.array([0.,1.,2.,100.,101.]),np.ones(5),0,101)
    assert auc==3 and duration==3


def test_statistics_uses_decimated_curve_but_original_event_times():
    t=np.arange(12.);events=np.zeros(12,int);events[1]=1;events[7]=2
    source=table(t,np.arange(12.),events)
    out,info=process_curves(source,dict(downsample=True,stride=3,preserve_events=False))
    frame=calculate_statistics(out,[dict(label='response',start=-1,end=2)],codes={2},event_number=2,
        events_override=detect_events(t,events),max_gap=info['statistics_max_gap_s'])
    row=frame[frame.metric=='dF_F0'].iloc[0]
    assert row.event_time_s==7 and row.n==2 and row.maximum_time_s==2
    assert row['mean']==pytest.approx(.075)


def test_auc_keeps_source_time_gaps_after_decimation():
    t=np.r_[np.arange(20.),100+np.arange(20.)];source=table(t,np.ones(len(t)))
    out,info=process_curves(source,dict(downsample=True,stride=10))
    result=window_statistics(out['Time(s)'].to_numpy(),out['A | processed'].to_numpy(),0,110,
        max_gap=info['statistics_max_gap_s'],forbidden=info['source_time_gaps'])
    assert result['auc']==20 and result['coverage']<1


def test_statistics_filters_channels_metrics_and_preserves_empty_windows():
    source=table(np.arange(5.),np.ones(5))
    frame=calculate_statistics(source,[dict(label='outside',start=10,end=12)],time_mode='absolute',metrics=('z',),channels=['A'])
    assert len(frame)==1 and frame.iloc[0].n==0 and np.isnan(frame.iloc[0]['mean'])
    assert 'No observed valid samples' in frame.iloc[0].note
    assert calculate_statistics(source,[dict(label='x',start=0,end=2)],time_mode='absolute',channels=['Other']).empty


def test_statistics_rejects_invalid_windows():
    with pytest.raises(ValueError):calculate_statistics(table(np.arange(5.),np.ones(5)),[dict(label='bad',start=2,end=1)])


def test_single_remaining_sample_has_descriptive_stats_but_no_sd_or_auc():
    frame=calculate_statistics(table(np.array([0.]),np.array([2.])),[dict(label='one',start=0,end=1)],time_mode='absolute')
    row=frame[frame.metric=='dF_F0'].iloc[0]
    assert row.n==1 and row['mean']==.02 and np.isnan(row.sd) and np.isnan(row.auc)
