import numpy as np
import pandas as pd
import pytest
from fiberstudio.kinetics import kinetics,crossing,state_levels,exponential_fit

def data(direction='rise'):
    t=np.linspace(0,20,2001);v=1-np.exp(-t/2)
    if direction=='fall':v=1-v
    return pd.DataFrame({'Time(s)':t,'A | dF_F0':v,'A | zscore':5*v})

@pytest.mark.parametrize('direction',['rise','fall'])
def test_tau_and_crossings(direction):
    f=data(direction);r,fit=kinetics(f,['A | dF_F0'],[dict(label='w',start=0,end=20)],direction=direction,level_method='manual',low=0,high=1,latency=False)
    row=r.iloc[0];assert row.tau_s==pytest.approx(2,rel=1e-5);assert row.t50_s==pytest.approx(2*np.log(2),abs=.001)
    assert row['rise_time_s' if direction=='rise' else 'fall_time_s']==pytest.approx(2*np.log(9),abs=.001)
    assert row.fit_r2==pytest.approx(1);assert len(fit)==len(f)

def test_latency_and_no_z():
    f=data();r,_=kinetics(f,['A | zscore'],[dict(label='w',start=0,end=20)],threshold=2,fit_tau=False)
    assert r.iloc[0].latency_s==pytest.approx(-2*np.log(.6),abs=.001)
    r,_=kinetics(f.drop(columns='A | zscore'),['A | dF_F0'],[dict(label='w',start=0,end=20)],threshold=.4,fit_tau=False)
    assert r.iloc[0].latency_s==pytest.approx(-2*np.log(.6),abs=.001)
    assert r.iloc[0].threshold==.4 and r.iloc[0].threshold_signal=='A | dF_F0'


def test_falling_t50_starts_at_peak_and_100_percent_marks_peak():
    # Pre-peak values are already below half amplitude; they are not decay.
    t=np.arange(10.,18.)
    f=pd.DataFrame({'Time(s)':t,'A | dR_R0':[.2,.1,.8,1.,.9,.5,.2,0.]})
    result,_=kinetics(f,['A | dR_R0'],[dict(label='decay',start=10,end=17)],direction='fall',level_method='minmax',from_percent=50,to_percent=100,latency=False,fit_tau=False)
    row=result.iloc[0]
    assert row.peak_time_s==row.t50_origin_s==row.first_crossing_s==13
    assert row.t50_time_s==row.last_crossing_s==15
    assert row.t50_s==row.fall_time_s==2
    assert row.first_reference==1 and row.last_reference==.5


def test_falling_half_crossing_never_bridges_gap_after_peak():
    f=pd.DataFrame({'Time(s)':np.arange(7.),'A | dF_F0':[.2,1.,.9,np.nan,.4,.2,0.]})
    result,_=kinetics(f,['A | dF_F0'],[dict(label='gap',start=0,end=6)],direction='fall',level_method='minmax',from_percent=50,to_percent=100,latency=False,fit_tau=False)
    assert result.iloc[0].first_crossing_s==1
    assert np.isnan(result.iloc[0].t50_s)


def test_off_t50_with_zero_reference_without_returning_to_zero():
    f=pd.DataFrame({'Time(s)':np.arange(5.),'A | dR_R0':[.3,1.,.8,.6,.4]})
    result,_=kinetics(f,['A | dR_R0'],[dict(label='off',start=0,end=4)],direction='fall',level_method='minmax',endpoint_level=0.,latency=False,fit_tau=False)
    row=result.iloc[0]
    assert row.low_level==0 and row.high_level==1 and row.endpoint_level==0
    assert row.t50_origin_s==1 and row.t50_time_s==pytest.approx(3.5) and row.t50_s==pytest.approx(2.5)
    assert np.isnan(row.fall_time_s)  # 10% not reached; t50 is nevertheless valid.


def test_on_t50_with_unreached_final_reference():
    f=pd.DataFrame({'Time(s)':np.arange(5.),'A | dF_F0':[0.,.2,.4,.6,.7]})
    result,_=kinetics(f,['A | dF_F0'],[dict(label='on',start=0,end=4)],direction='rise',level_method='minmax',endpoint_level=1.,latency=False,fit_tau=False)
    assert result.iloc[0].t50_s==pytest.approx(2.5)
    assert result.iloc[0].high_level==1


@pytest.mark.parametrize('metric',['dF_F0','dR_R0'])
@pytest.mark.parametrize('direction,sign',[('rise',1),('fall',-1)])
def test_latency_uses_selected_metric_even_when_z_exists(metric,direction,sign):
    f=data();column='A | '+metric;f[column]=sign*f['A | dF_F0']
    r,_=kinetics(f,[column],[dict(label='w',start=0,end=20)],direction=direction,threshold=sign*.4,fit_tau=False,measure_transition=False)
    assert r.iloc[0].latency_s==pytest.approx(-2*np.log(.6),abs=.001)
    assert r.iloc[0].threshold_signal==column


def test_zero_percent_reference_and_nonzero_fit_origin():
    f=data();f['Time(s)']+=7.
    result,_=kinetics(f,['A | dF_F0'],[dict(label='w',start=7,end=27)],level_method='manual',low=0,high=1,from_percent=0,to_percent=60,latency=False)
    row=result.iloc[0]
    assert row.first_crossing_s==7.
    assert row.last_crossing_s==pytest.approx(7-2*np.log(.4),abs=.001)
    assert row.fit_origin_s==7. and row.tau_s==pytest.approx(2,rel=1e-5)

def test_crossings_never_bridge_missing_or_long_gap():
    assert np.isnan(crossing(np.arange(5.),np.array([0.,0.,np.nan,1.,1.]),.5,'rise'))
    assert np.isnan(crossing(np.array([0.,1.,2.,100.,101.]),np.array([0.,0.,0.,1.,1.]),.5,'rise'))

def test_multiple_windows_and_flat():
    f=data();f['flat']=1
    r,_=kinetics(f,['flat'],[dict(label='a',start=0,end=3),dict(label='b',start=5,end=10)],latency=False)
    assert len(r)==2 and r.tau_s.isna().all()
    with pytest.raises(ValueError):kinetics(f,['flat'],[dict(label='w',start=2,end=1)])

def test_histogram_and_manual_levels():
    y=np.r_[np.zeros(100),np.linspace(0,1,30),np.ones(100)]
    lo,hi=state_levels(y,'histogram');assert lo==0 and hi==1
    assert state_levels(y,'manual',low=-1,high=3)==(-1,3)

def test_signed_falling_latency():
    f=data();f['A | zscore']=-5*f['A | dF_F0'];f['A | dF_F0']=-f['A | dF_F0']
    r,_=kinetics(f,['A | zscore'],[dict(label='w',start=0,end=20)],direction='fall',z_threshold=-2,fit_tau=False)
    assert r.iloc[0].latency_s==pytest.approx(-2*np.log(.6),abs=.001)


def test_multi_file_lag_average_tolerates_rounding_and_keeps_gaps():
    from fiberstudio.research import average_lag_curves
    a=pd.DataFrame({'file':'a','lag_s':np.arange(-2,3)*.1,'r':[0,.5,1,.5,0]})
    b=pd.DataFrame({'file':'b','lag_s':np.arange(-2,3)*(.1+1e-13),'r':[0,.5,1,.5,0]})
    grid,mean,sem,n=average_lag_curves(pd.concat([a,b]));assert (n==2).all();assert mean[2]==pytest.approx(1)
    b.loc[2,'r']=np.nan;_,mean,sem,n=average_lag_curves(pd.concat([a,b]));assert n[2]==1 and np.isnan(sem[2])

def test_each_window_can_choose_its_own_direction():
    t=np.arange(0,21,.1);y=np.where(t<10,t,20-t)
    f=pd.DataFrame({'Time(s)':t,'signal':y})
    result,_=kinetics(f,['signal'],[dict(label='up',start=0,end=10,direction='rise'),dict(label='down',start=10,end=20,direction='fall')],level_method='manual',low=0,high=10,fit_tau=False,latency=False)
    assert result.iloc[0].rise_time_s==pytest.approx(8)
    assert result.iloc[1].fall_time_s==pytest.approx(8)


@pytest.mark.parametrize('direction',['rise','fall'])
@pytest.mark.parametrize('bounds',[(0,100),(100,0)])
def test_full_percent_range_including_100(direction,bounds):
    t=np.arange(11,dtype=float);values=t/10 if direction=='rise' else 1-t/10
    table=pd.DataFrame({'Time(s)':t,'A | dF_F0':values})
    result,_=kinetics(table,['A | dF_F0'],[dict(label='full',start=0,end=10)],direction=direction,level_method='manual',low=0,high=1,from_percent=bounds[0],to_percent=bounds[1],latency=False,fit_tau=False)
    row=result.iloc[0]
    assert row.first_crossing_s==pytest.approx(0) and row.last_crossing_s==pytest.approx(10)
    assert row['rise_time_s' if direction=='rise' else 'fall_time_s']==pytest.approx(10)


def test_equal_percent_references_rejected():
    with pytest.raises(ValueError):kinetics(data(),['A | dF_F0'],[dict(label='w',start=0,end=20)],from_percent=100,to_percent=100)
