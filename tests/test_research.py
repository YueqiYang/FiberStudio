import numpy as np
import pandas as pd
import pytest
from fiberstudio.research import animal_summary,compare_conditions,relationships,transients,adjust_p
from fiberstudio.curves import process_curves

def test_nested_animals_and_pairing():
    rows=[];meta=[]
    for animal in range(4):
        for cond in ['A','B']:
            name=f'{animal}{cond}';meta.append(dict(file=name,animal=str(animal),session=name,condition=cond))
            for trial in range(animal+1):rows.append(dict(file=name,signal='CH1',metric='dff',window='response',mean=animal+(animal+1)*.2*(cond=='B')))
    summary=animal_summary(pd.DataFrame(rows),meta,'mean');r=compare_conditions(summary,'mean','A','B').iloc[0]
    assert r.N_A==4 and r.difference_B_minus_A==pytest.approx(.5)
    assert r.CI95_low<r.difference_B_minus_A<r.CI95_high
    with pytest.raises(ValueError):compare_conditions(summary,'mean','A','B',False)

def test_lag_direction_and_gaps():
    rng=np.random.default_rng(2);a=rng.normal(size=500);b=np.r_[np.nan,np.nan,np.nan,a[:-3]]
    frame=pd.DataFrame({'Time(s)':np.arange(500)*.1,'a':a,'b':b})
    r=relationships(frame,['a','b'],0,49,1);best=r.loc[r.r.abs().idxmax()]
    assert best.lag_s==pytest.approx(.3) and best.r==pytest.approx(1)
    frame.loc[50:60,'a']=np.nan
    r=relationships(frame,['a','b'],0,49,0)
    assert r.iloc[0].valid_pairs<490

def test_peaks_constant_and_masked_output():
    t=np.arange(1000)*.1;y=np.sin(t*.1)*.01+np.exp(-((t-30)/.4)**2)*3+np.exp(-((t-60)/.4)**2)*3
    f=pd.DataFrame({'Time(s)':t,'Events':0,'a | dF_F0':y})
    peaks,summary=transients(f,['a | dF_F0'],0,99,10,2,.5)
    assert len(peaks)==2 and summary.iloc[0]['count']==2
    processed,info=process_curves(f,dict(bad_intervals=[[29,31,'artifact']],smooth=True,window_s=1))
    assert processed.loc[processed['Time(s)'].between(29,31),'a | dF_F0'].isna().all()
    assert info['source_time_gaps']==[[29,31]]

def test_bh():
    assert adjust_p([.01,.04,np.nan]).tolist()[:2]==pytest.approx([.02,.04])

def test_event_types_are_not_pooled():
    rows=pd.DataFrame([dict(file='f',signal='s',metric='dff',window='w',event_label=label,mean=value) for label,value in [('cue',1),('reward',9)]])
    result=animal_summary(rows,[dict(file='f',animal='m',session='s',condition='A')],'mean')
    assert len(result)==2 and sorted(result['mean'])==[1,9]

def test_offset_statistics_and_overlap():
    from fiberstudio.pretreat_stats import calculate_statistics
    t=np.arange(101)*.1;f=pd.DataFrame({'Time(s)':t,'Events':0,'a | dF_F0':t})
    events=[dict(index=0,code=1,time=2.,end_time=4.,duration_s=2.),dict(index=1,code=2,time=5.,end_time=5.,duration_s=0.)]
    windows=[dict(label='w',start=0.,end=2.)]
    result=calculate_statistics(f,windows,events_override=events,alignment='offset',min_duration=1.)
    assert len(result)==1 and result.iloc[0]['mean']==pytest.approx(5.)
    assert calculate_statistics(f,windows,events_override=events,alignment='offset',min_duration=1.,reject_overlap=True).empty

def test_antialias_suppresses_high_frequency():
    t=np.arange(2000)*.01;y=np.sin(2*np.pi*30*t)
    frame=pd.DataFrame({'Time(s)':t,'Events':0,'a | dF_F0':y})
    result,_=process_curves(frame,dict(downsample=True,stride=5,antialias=True,preserve_events=False))
    assert np.std(result['a | dF_F0'].to_numpy()[20:-20])<.01
