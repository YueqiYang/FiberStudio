from dataclasses import asdict
import numpy as np
import pandas as pd
import pytest

from fiberstudio.pretreat import (Config,Channel,Level,default_channels,wave_region,arrays,
    level_value,fit_curve,process,normalize,config_from_dict,export_results,window_mask)


def fixture():
    t=np.arange(0,180,.1)
    events=np.zeros(len(t));events[(t>=90)&(t<91)]=1
    motion=3*np.sin(t/2)
    response=np.where((t>=90)&(t<100),20.,0.)
    frame=pd.DataFrame(dict(Time=t,Events=events))
    frame['PVN 470']=200+2*motion+response
    frame['PVN 410']=100+motion
    config=Config('test.csv','Time','Events',channels=[
        Channel('PVN 470','pvn',baseline=Level(value=200),model='none'),
        Channel('PVN 410','pvn',baseline=Level(value=100),model='none')],f0_window=[0,20])
    return frame,config


def test_region_pairing_uses_wavelength_tokens_and_unique_region_reference():
    frame,config=fixture()
    frame['CA1 488']=100.;frame['CA1 405']=50.;frame['4109 Ch2 560']=70.
    channels=default_channels(frame,[c for c in frame if c not in ('Time','Events')],frame.Time.to_numpy())
    c={c.name:c for c in channels}
    assert c['PVN 470'].reference=='PVN 410' and c['PVN 470'].motion=='ratio'
    assert c['CA1 488'].reference=='CA1 405'
    assert c['4109 Ch2 560'].motion=='none'
    assert wave_region('4009 Ch1 470')[1]==wave_region('4008 Ch1 410')[1]
    assert wave_region('4109 Ch2 560')[0]=='560'


def test_ambiguous_region_does_not_guess_reference():
    frame,_=fixture();frame['PVN 405']=50.
    c=default_channels(frame,['PVN 470','PVN 410','PVN 405'],frame.Time.to_numpy())[0]
    assert c.motion=='none' and not c.reference


def test_offset_and_baseline_interval_means_are_raw_and_half_open():
    t=np.arange(6.);raw=np.array([10.,20.,30.,40.,50.,60.])
    assert level_value(Level('mean',999,[1,3]),t,raw)==(25.,2)
    assert level_value(Level('manual',12),t,raw)==(12.,None)
    with pytest.raises(ValueError):level_value(Level('mean',0,[1,1.1]),t,raw)


@pytest.mark.parametrize('form',['additive','multiplicative'])
def test_bleaching_forms_preserve_expected_transients(form):
    t=np.arange(0,120,.1);baseline=100+40*np.exp(-t/20)
    response=np.where((t>=50)&(t<55),.1,0.)
    raw=10+baseline*(1+response) if form=='multiplicative' else 10+baseline+10*response
    frame=pd.DataFrame(dict(Time=t,Signal=raw,Events=np.zeros(len(t))))
    c=Channel('Signal','region',offset=Level(value=10),baseline=Level(value=110),model='single',form=form,fixed_constant=True,fit_regions=[[0,45],[60,120]])
    config=Config('a.csv','Time','Events',channels=[c],normalize=False)
    result,details=process(frame,config)
    expected=100*(1+response) if form=='multiplicative' else 100+10*response
    np.testing.assert_allclose(result['Signal | processed'],expected,atol=.002)
    assert details['channels']['Signal']['offset']==10
    np.testing.assert_equal(frame.Signal,raw)


def test_ratio_after_independent_offset_removal_and_fractional_normalization():
    frame,config=fixture()
    frame['PVN 470']+=50;frame['PVN 410']+=10
    config.channels[0].offset.value=50;config.channels[0].baseline.value=250
    config.channels[1].offset.value=10;config.channels[1].baseline.value=110
    config.channels[0].motion='ratio';config.channels[0].reference='PVN 410'
    out,details=process(frame,config)
    key='PVN 470 / PVN 410 | Ratio'
    expected=(frame['PVN 470']-50)/(frame['PVN 410']-10)
    np.testing.assert_allclose(out[key+' | processed'],expected)
    f0=np.mean(expected[frame.Time<20])
    np.testing.assert_allclose(out[key+' | dR_R0'],(expected-f0)/f0,atol=1e-12)


@pytest.mark.parametrize('mode',['robust','difference'])
def test_motion_default_excludes_full_event_window_and_preserves_response(mode):
    frame,config=fixture();c=config.channels[0];c.motion=mode;c.reference='PVN 410';config.normalize=False
    out,details=process(frame,config)
    info=details['channels'][c.name]['motion']
    keep=(frame.Time<85)|(frame.Time>=150)
    assert info['samples']==int(keep.sum())
    expected=200+np.where((frame.Time>=90)&(frame.Time<100),20.,0.)
    np.testing.assert_allclose(out[next(k for k in out if k.startswith('PVN 470') and k.endswith(' | processed'))],expected,atol=1e-4)


def test_motion_cannot_reference_another_brain_region():
    frame,config=fixture();config.channels[0].motion='ratio';config.channels[0].reference='PVN 410';config.channels[1].region='ca1'
    with pytest.raises(ValueError,match='same brain region'):process(frame,config)


def test_zscore_divides_dff_by_baseline_dff_sample_sd():
    t=np.arange(6.);signal=np.array([10.,12.,14.,20.,30.,40.])
    dff,z,details=normalize(signal,t,[0,3],True)
    expected=(signal-12)/12
    np.testing.assert_allclose(dff,expected)
    np.testing.assert_allclose(z,expected/np.std(expected[:3],ddof=1))
    assert details['samples']==3


def test_flat_reference_does_not_block_other_channels_zscore():
    frame,config=fixture();frame['PVN 410']=100;config.zscore=True
    out,details=process(frame,config)
    assert 'PVN 470 | zscore' in out and 'PVN 410 | zscore' not in out
    assert details['warnings']


@pytest.mark.parametrize('model',['linear','single','double','pls'])
def test_all_bleaching_models_return_full_length_and_honor_selected_regions(model):
    t=np.arange(0,100,.2);y=100+20*np.exp(-t/25)
    y[(t>=40)&(t<50)]+=30
    c=Channel('a',model=model,baseline=Level(value=100),smoothing_s=15)
    keep=(t<35)|(t>=60)
    curve,details=fit_curve(t,y,100,c,keep)
    assert len(curve)==len(y) and np.isfinite(curve).all()
    assert details['samples']==int(keep.sum())
    if model in ('single','double'):np.testing.assert_allclose(curve,100+20*np.exp(-t/25),atol=.01)


def test_missing_values_remain_gaps_and_export_units_do_not_change_signal(tmp_path):
    frame,config=fixture();frame.loc[50:55,'PVN 470']=np.nan
    out,details=process(frame,config)
    assert out['PVN 470 | processed'].iloc[50:56].isna().all()
    export_results([('a.csv',out,details)],tmp_path/'out',unit='min',stages=False)
    saved=pd.read_csv(next((tmp_path/'out').glob('*.csv')))
    np.testing.assert_allclose(saved['Time(min)'],frame.Time/60)
    assert not any(c.endswith(' | raw') for c in saved)
    assert list(saved.Events)==list(frame.Events)


def test_configuration_roundtrip_keeps_mean_windows_and_per_channel_fit_intervals():
    _,config=fixture();config.channels[0].offset=Level('mean',15,[1,3]);config.channels[0].fit_regions=[[1,10],[100,150]]
    restored=config_from_dict(asdict(config))
    assert asdict(restored)==asdict(config)


def test_baseline_and_offset_order_and_invalid_time_are_rejected():
    frame,config=fixture();config.channels[0].offset.value=250
    with pytest.raises(ValueError,match='must exceed'):process(frame,config)
    frame.loc[1,'Time']=0
    with pytest.raises(ValueError,match='strictly increasing'):arrays(frame,config)


def test_zero_duration_event_exclusion_is_valid():
    frame,config=fixture();config.exclude_before=config.exclude_after=0
    process(frame,config)
