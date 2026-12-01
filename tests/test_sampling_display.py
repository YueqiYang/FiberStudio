import numpy as np
from fiberstudio.sampling import sampling_info,sampling_text
from test_multi_preview import view,app


def test_sampling_estimate_units_jitter_and_gaps():
    assert np.isclose(sampling_info([0,200,400,600,799.999,999.999],'ms')['hz'],5)
    assert not sampling_info([0,200,400,600,799.999,999.999],'ms')['irregular']
    assert sampling_info([0,.1,.2,1.2])['gaps']==1
    assert sampling_info([0,.1,.25,.35])['irregular']
    assert not sampling_info([0,0,.1])['valid']
    assert not sampling_info([0,np.nan,.1])['valid']
    assert 'irregular' in sampling_text([0,.1,.25,.35],lang='en')


def test_import_and_curve_sampling_labels(view,tmp_path):
    _,pre,_,_=view
    from fiberstudio.import_preview import ImportPreview
    path=tmp_path/'rate.csv';path.write_text('Time,Events,CH1-470\n0,0,1\n200,0,2\n400,0,3\n600,0,4\n')
    dialog=ImportPreview(pre,str(path),lang='en');dialog.unit.setCurrentText('ms')
    assert '5 Hz' in dialog.sampling_label.text()
    dialog.unit.setCurrentText('s');assert '0.005 Hz' in dialog.sampling_label.text();dialog.close()
    pre.curves.refresh_sampling();assert '5 Hz' in pre.curves.sampling_label.text()
    pre.record()['result']=pre.record()['result'].iloc[::2].copy()
    pre.curves.refresh_sampling();assert '2.5 Hz' in pre.curves.sampling_label.text()
