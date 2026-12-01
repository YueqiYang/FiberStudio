import numpy as np
import pandas as pd
import pytest
from fiberstudio.core import read_table,Source,get_arrays,detect_events,guess_columns
from fiberstudio.rwd_events import decode_events,event_values
from fiberstudio.pretreat import Config,Channel,Level,process,export_results
from fiberstudio.curves import process_curves
from fiberstudio.pretreat_stats import calculate_statistics

META='{"Light":{};"Channels":[{"Name":"CH1"}];"AllMarking":[{"name":"event1"};{"name":"male"};{"name":"Event3"}]}'

def test_screenshot_same_cell_and_separate_endpoints():
    values=pd.Series(['event1*1*0;event1*1*1','male*1*0','male*1*1','Event3*1*0;Event3*1*1'])
    events=decode_events(values,META);onsets=detect_events(np.array([2260.4,2626.2,2626.4,9451.]),events)
    assert [(e['label'],e['time'],e['code']) for e in onsets]==[('event1',2260.4,1),('male',2626.2,2),('Event3',9451.,3)]


def test_repeated_adjacent_same_label_and_simultaneous_distinct_labels():
    raw=pd.Series(['male*1*0;male*1*1','male*1*0;male*1*1','event1*1*0;male*1*0','event1*1*1;male*1*1'])
    events=detect_events(np.arange(4.),decode_events(raw,META))
    assert [(e['row'],e['label']) for e in events]==[(0,'male'),(1,'male'),(2,'event1'),(2,'male')]


def test_continued_start_or_end_tokens_and_numeric_compatibility():
    raw=pd.Series(['male*1*0','male*1*0','male*1*1','male*1*1','','male*1*0','male*1*1'])
    assert [e['row'] for e in detect_events(np.arange(7.),decode_events(raw,META))]==[0,5]
    np.testing.assert_array_equal(decode_events(pd.Series([None,0,1,1,0]),META),[0,0,1,1,0])
    with pytest.raises(ValueError,match='Unrecognized RWD event'):decode_events(pd.Series(['male*1*2']),META)


@pytest.mark.parametrize('suffix',['csv','xlsx'])
def test_text_events_survive_reading_processing_decimation_export_and_statistics(tmp_path,suffix):
    rows=[[i*200,'',100+i*.1] for i in range(60)]
    rows[10][1]='male*1*0';rows[13][1]='male*1*1'
    rows[30][1]='event1*1*0;event1*1*1;male*1*0';rows[35][1]='male*1*1'
    path=tmp_path/('rwd.'+suffix)
    if suffix=='csv':
        with path.open('w',encoding='utf-8',newline='') as f:
            f.write(META+'\n');pd.DataFrame(rows,columns=['TimeStamp','Events','CH1-470']).to_csv(f,index=False)
    else:pd.DataFrame([[META,'',''],['TimeStamp','Events','CH1-470']]+rows).to_excel(path,index=False,header=False)
    frame=read_table(path);assert frame.Events.iloc[10]=='male*1*0'
    tc,ec,signals=guess_columns(frame);assert signals==['CH1-470']
    t,e=get_arrays(Source(str(path),frame,tc,ec,signals),'ms');onsets=detect_events(t,e)
    assert [(x['row'],x['label']) for x in onsets]==[(10,'male'),(30,'event1'),(30,'male')]
    cfg=Config(str(path),tc,ec,unit='ms',channels=[Channel('CH1-470',model='none',baseline=Level(value=100))],f0_window=[0,1])
    table,details=process(frame,cfg)
    out,_=process_curves(table,dict(downsample=True,stride=7))
    assert out.loc[out['Events_RWD'].str.contains('male'), 'Time(s)'].tolist()==[2.,2.6,6.,7.]
    stats=calculate_statistics(out,[dict(label='response',start=0,end=1)],events_override=onsets)
    assert stats.event_label.tolist()==['male','event1','male']
    folder=tmp_path/'out';export_results([(str(path),out,details)],folder,stages=False)
    saved=read_table(next(folder.glob('*.csv')))
    recovered=detect_events(saved['Time(s)'].to_numpy(float),event_values(saved,'Events'))
    assert [(x['time'],x['label']) for x in recovered]==[(2.,'male'),(6.,'event1'),(6.,'male')]
    assert 'Events_RWD' not in guess_columns(saved)[2]


def test_text_events_align_as_separate_trials_with_label_metadata():
    from fiberstudio.core import analyze,Settings
    t=np.arange(0,10,.2);raw=['']*len(t)
    raw[10]='male*1*0';raw[12]='male*1*1';raw[30]='male*1*0;male*1*1;event1*1*0;event1*1*1'
    frame=pd.DataFrame({'TimeStamp':t*1000,'Events':raw,'CH1-470':100+t})
    frame.attrs['import_info']=dict(format='RWD',parameters_raw=META)
    result=analyze([Source('rwd.csv',frame,'TimeStamp','Events',['CH1-470'])],Settings(time_unit='ms',window_start=-.4,window_end=.4,baseline_start=-.8,baseline_end=-.2,step=.2))
    channel=next(iter(result.channels.values()))
    assert channel.matrix.shape[0]==3
    assert [e['event_label'] for e in channel.metadata]==['male','male','event1']
