import copy
import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app
from fiberstudio.core import analyze,Settings,Source,read_table
from fiberstudio.aligned_analysis import aligned_records


@pytest.mark.parametrize('mode',['trials','files'])
def test_handoff_preserves_independent_animal_session_condition(view,tmp_path,mode):
    window,pre,_,errors=view
    pre.records[0]['config'].path=str(tmp_path/'mouse1'/'Fluorescence.csv')
    pre.records[0]['result'].loc[100,'Events']=1
    other=copy.deepcopy(pre.records[0]);other['config'].path=str(tmp_path/'mouse2'/'Fluorescence.csv');pre.records.append(other)
    item=W.QListWidgetItem('Fluorescence.csv');item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item)
    rp=pre.research;rp.refresh()
    expected=[('M01','session-one','control'),('M02','session-two','treated')]
    for row,values in enumerate(expected):
        for column,value in enumerate(values,1):rp.meta.item(row,column).setText(value)
    pre.export_options.handoff(mode)
    assert not errors,errors
    selected=expected[:1] if mode=='trials' else expected
    assert [(s.animal,s.frame.attrs['file_identity']['session'],s.frame.attrs['file_identity']['condition']) for s in window.sources]==selected
    assert all(animal in window.files_combo.itemText(i) and session in window.files_combo.itemText(i) for i,(animal,session,_) in enumerate(selected))
    restored=[Source(frame=read_table(s.path,options=s.import_options),**s.manifest()) for s in window.sources]
    result=analyze(restored,Settings(mode=mode,input_kind='dff',time_unit='s',window_start=-2,window_end=4,step=.2))
    _,metadata=aligned_records(result)
    assert {(m['animal'],m['session'],m['condition']) for m in metadata}==set(selected)


@pytest.mark.parametrize('mode',['trials','files'])
def test_handoff_ignores_event_csv_but_preserves_manual_event(view,mode):
    from fiberstudio.event_editor import event_edit_context,update_events
    from fiberstudio.core import get_arrays,detect_events
    window,pre,_,errors=view
    _,events,excluded=event_edit_context(pre)
    events.append(dict(time=7.12345,end_time=7.54321,duration_s=.41976,code=77,label='Manual event',created=True,event_id='manual'))
    update_events(pre,events,excluded)
    pre.export_options.handoff(mode)
    assert not errors and len(window.sources)==1
    source=window.sources[0];assert source.path.endswith('_pretreat.csv')
    companions=list(__import__('pathlib').Path(source.path).parent.glob('*_events.csv'));assert companions
    window.import_paths(companions,interactive=False)
    assert len(window.sources)==1 and not errors
    time,values=get_arrays(source);restored=detect_events(time,values)
    assert any(e['code']==77 and e['time']==7.12345 and e['label']=='Manual event' for e in restored)
