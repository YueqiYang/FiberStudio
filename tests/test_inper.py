import numpy as np
import pandas as pd
import pytest
from PyQt5 import QtCore,QtWidgets as W
from fiberstudio.core import read_table,guess_columns,Source,get_arrays,detect_events
from fiberstudio.inper import duration_seconds
from fiberstudio.import_preview import ImportPreview,choose_import
from fiberstudio.pretreat import default_channels
from test_multi_preview import app,settle

@pytest.fixture
def recording(tmp_path):
    frame=pd.DataFrame({'Time':[f'0:00:00:{i/10:010.7f}' for i in range(8)],'ROI-1_sig_410':np.arange(8)+10.,'ROI-1_sig_470':np.arange(8)+20.,'Marker_Manual-1-A':[0,1,1,0,0,1,0,0],'Input_DIO-1':[0,1,1,0,1,0,0,0],'Input_DIO-2':0})
    p=tmp_path/'inper.csv';frame.to_csv(p,index=False);return p

def test_duration_days_and_precision():
    values=duration_seconds(pd.Series(['0:00:00:00.1000020','1:02:03:04.1234567']))
    np.testing.assert_allclose(values,[.100002,93784.1234567],rtol=0,atol=1e-10)
    with pytest.raises(ValueError):duration_seconds(pd.Series(['0:25:00:00']))

def test_independent_markers_and_pairing(recording):
    f=read_table(recording);tc,ec,signals=guess_columns(f)
    assert signals==['ROI-1_sig_410','ROI-1_sig_470'] and ec=='Events'
    t,e=get_arrays(Source(str(recording),f,tc,ec,signals));events=detect_events(t,e)
    assert [(v['row'],v['label']) for v in events]==[(1,'Marker_Manual-1-A'),(1,'Input_DIO-1'),(4,'Input_DIO-1'),(5,'Marker_Manual-1-A')]
    assert events[0]['duration_s']==pytest.approx(.2)
    channels=default_channels(f,signals,t)
    signal=next(c for c in channels if c.name.endswith('470'));assert signal.reference=='ROI-1_sig_410'
    loaded=read_table(recording,options=f.attrs['read_options']);pd.testing.assert_frame_equal(loaded,f)

def test_preset_dialog_and_batch(app,recording):
    dialog=ImportPreview(None,str(recording),lang='en');dialog.show();dialog.inper_button.click();settle(app)
    selection=dialog.selection();assert selection['options']['preset']=='inper' and selection['unit']=='s'
    assert selection['event']=='Events' and len(selection['signals'])==2
    assert not dialog.unit.isEnabled()
    dialog.confirm();assert dialog.result()==W.QDialog.Accepted,dialog.error.text()
    result=choose_import(None,str(recording),None,'en',False,selection)
    assert result[1]['signals']==selection['signals']
    dialog.close()

def test_nonbinary_marker_rejected(recording):
    f=pd.read_csv(recording);f.loc[0,'Input_DIO-1']=2;f.to_csv(recording,index=False)
    with pytest.raises(ValueError,match='Input_DIO-1'):read_table(recording,options={'preset':'inper'})


def test_preview_with_no_markers_yet(recording):
    frame=pd.read_csv(recording)
    for name in ('Marker_Manual-1-A','Input_DIO-1','Input_DIO-2'):frame[name]=0
    frame.to_csv(recording,index=False)
    f=read_table(recording,options={'preset':'inper'},nrows=3)
    tc,ec,signals=guess_columns(f);t,e=get_arrays(Source(str(recording),f,tc,ec,signals))
    assert detect_events(t,e)==[] and len(signals)==2
