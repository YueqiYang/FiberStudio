import csv,json
import numpy as np
import pandas as pd
import pytest
from fiberstudio.core import read_table,guess_columns,Source,get_arrays
from fiberstudio.pretreat import default_channels

META='{"Light":{"Led410Enable":true};"Channels":[{"Name":"CH1"}];"Fps":10}'

@pytest.mark.parametrize('folder,animal,session',[
    ('Mouse1 training day-2','Mouse1','training day-2'),('Mouse1--__ session','Mouse1','session'),
    ('Mouse1_session','Mouse1','session'),('Mouse1','Mouse1','')])
def test_rwd_directory_identity_is_optional_and_saved(tmp_path,folder,animal,session):
    p=tmp_path/folder/'recording'/'Fluorescence.csv';p.parent.mkdir(parents=True)
    p.write_text(META+'\nTimeStamp,Events,CH1-470\n0,0,1\n100,1,2\n200,0,3\n',encoding='utf-8')
    assert 'file_identity' not in read_table(p).attrs
    frame=read_table(p,options={'rwd_directory_identity':True})
    assert frame.attrs['file_identity']==dict(animal=animal,session=session)
    assert read_table(p,options=frame.attrs['read_options']).attrs['file_identity']==frame.attrs['file_identity']
HEADER=['TimeStamp','Events','CH1-410','CH1-470','CH2-410','CH2-470']
ROWS=[[0,'',110,39,73,26],[200,'',111,40,74,27],[400,1,112,41,75,28],[799.999,'',113,42,76,29],[999.999,2,114,43,77,30]]

@pytest.mark.parametrize('header',['','nan','   '])
def test_rwd_empty_placeholder_column_removed_but_named_signal_kept(tmp_path,header):
    p=tmp_path/'trailing.csv'
    with p.open('w',encoding='utf-8',newline='') as stream:
        stream.write(META+'\n');writer=csv.writer(stream)
        writer.writerow(HEADER+['CH3-470',header])
        writer.writerows([row+['',''] for row in ROWS])
    frame=read_table(p)
    assert list(frame)==HEADER+['CH3-470']
    assert frame['CH3-470'].isna().all()


@pytest.mark.parametrize('encoding,delimiter',[('utf-8-sig',','),('gb18030','\t'),('utf-16',','),('utf-8',';')])
def test_rwd_preamble_header_units_and_pairing(tmp_path,encoding,delimiter):
    p=tmp_path/'rwd.csv'
    with p.open('w',encoding=encoding,newline='') as f:
        f.write(META+'\n');w=csv.writer(f,delimiter=delimiter);w.writerow(HEADER);w.writerows(ROWS)
    frame=read_table(p);assert list(frame)==HEADER and len(frame)==5
    assert frame.attrs['import_info']['time_unit']=='ms'
    assert frame.attrs['read_options']['header_row']==1
    tc,ec,signals=guess_columns(frame)
    t,e=get_arrays(Source(str(p),frame,tc,ec,signals),'ms')
    np.testing.assert_allclose(t,[0,.2,.4,.799999,.999999]);assert e.tolist()==[0,0,1,0,2]
    channels=default_channels(frame,signals,t)
    assert [(c.name,c.reference,c.motion) for c in channels if '470' in c.name]==[('CH1-470','CH1-410','ratio'),('CH2-470','CH2-410','ratio')]
    pd.testing.assert_frame_equal(frame,read_table(p,options=frame.attrs['read_options']))


def test_rwd_xlsx_and_custom_header_start_rows(tmp_path):
    p=tmp_path/'rwd.xlsx'
    pd.DataFrame([[META]+['']*5,HEADER]+ROWS).to_excel(p,index=False,header=False)
    frame=read_table(p);assert list(frame)==HEADER and frame.Events.tolist()==[0,0,1,0,2]
    p=tmp_path/'custom.txt';p.write_text('instrument note\nother note\nt,signal,marker\nunits,units,units\n0,10,0\n1,20,1\n2,30,0\n',encoding='utf-8')
    options=dict(header_row=2,data_start_row=4,delimiter=',')
    frame=read_table(p,options=options);assert frame.t.tolist()==[0,1,2] and frame.signal.tolist()==[10,20,30]
    assert frame.attrs['read_options']==options


def test_duplicate_or_reversed_rwd_times_are_not_silently_repaired(tmp_path):
    p=tmp_path/'bad.csv';p.write_text(META+'\nTimeStamp,Events,CH1-470\n0,,1\n200,,2\n200,,3\n',encoding='utf-8')
    frame=read_table(p)
    with pytest.raises(ValueError,match='strictly increasing'):get_arrays(Source(str(p),frame,'TimeStamp','Events',['CH1-470']),'ms')


def test_custom_read_settings_survive_analysis_and_pretreatment_manifests(tmp_path):
    from dataclasses import asdict
    from fiberstudio.pretreat import Config,config_from_dict
    p=tmp_path/'custom.csv';p.write_text('notes\nt,sig,evt\nunits,units,units\n0,1,0\n1,2,1\n2,3,0\n',encoding='utf-8')
    options=dict(header_row=1,data_start_row=3,delimiter=',');frame=read_table(p,options=options)
    source=Source(str(p),frame,'t','evt',['sig'],import_options=options)
    entry=json.loads(json.dumps(source.manifest()))
    restored=Source(frame=read_table(entry['path'],options=entry['import_options']),**entry)
    pd.testing.assert_frame_equal(source.frame,restored.frame)
    config=config_from_dict(json.loads(json.dumps(asdict(Config(str(p),'t','evt',import_options=options)))))
    pd.testing.assert_frame_equal(frame,read_table(config.path,options=config.import_options))


def test_rwd_channel_colors_preserve_quoted_semicolons_and_ignore_events(tmp_path):
    from fiberstudio.core import rwd_channel_colors,preview_color
    meta='{"Light":{};"Channels":[{"Name":"CH1";"ChanelColor":"#FFFF8800";"Roi1":"1;2;3;4"};{"Name":"CH2";"ChanelColor":"#FF11AA33"};{"Name":"CH3";"ChanelColor":"#00000000"}];"AllMarking":[{"color":"#FFFF0000"}]}'
    assert rwd_channel_colors(meta)=={'ch1':'#FF8800','ch2':'#11AA33'}
    p=tmp_path/'rwd.csv';p.write_text(meta+'\nTimeStamp,Events,CH1-470,CH2-410\n0,,1,2\n100,1,2,3\n200,,3,4\n',encoding='utf-8')
    frame=read_table(p);assert preview_color(frame,'CH1-470')=='#248d45'
    frame=read_table(p,options=dict(use_rwd_colors=False));assert preview_color(frame,'CH1-470')=='#248d45'


@pytest.mark.parametrize('name,color',[
    ('CH1-400','#1c4bb0'),('CH2-405','#1c4bb0'),('4008 Ch1 410','#1c4bb0'),
    ('CH1-470','#248d45'),('CH1-475','#248d45'),('CH1-488','#248d45'),('CH1-490','#248d45'),
    ('CH1-560','#c6162d'),('CH1-570','#c6162d'),('CH1-640','#8746b5'),('CH1-650','#8746b5'),
    ('CH1-700','#8b1e32'),('CH1-710','#8b1e32'),('4009 Ch1 Ratio','#000000'),
    ('CH1-470 Ratio','#000000'),('CH1-411',None),('4009 Ch1 Signal',None)])
def test_preview_wavelength_colors(name,color):
    from fiberstudio.core import preview_color
    assert preview_color(pd.DataFrame(),name)==color
