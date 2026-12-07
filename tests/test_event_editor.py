import copy
import pytest
import numpy as np
import pandas as pd
from PyQt5 import QtWidgets as W,QtCore
from fiberstudio.event_editor import EventDialog,event_edit_context,update_events,add_event,delete_event,current_events
from test_multi_preview import view,app,settle


def test_event_dialog_defaults_time_math_reuse_and_validation(app):
    tx=lambda zh,en:en
    d=EventDialog(None,[dict(code=7,label='Input_DIO-4')],2.5,.1,[('1',2.5),('2',4.)],(0,10,10.1),tx)
    assert d.fields['onset'].text()=='2.5' and d.fields['duration'].text()=='0.1'
    d.name.setCurrentText('Input_DIO-4');d.choose_name([dict(code=7,label='Input_DIO-4')]);assert d.code.currentText()=='7'
    d.fields['offset'].setText('4');d.edited('offset');assert float(d.fields['duration'].text())==1.5
    d.fields['duration'].setText('2');d.edited('duration');assert float(d.fields['onset'].text())==2.
    d.fields['onset'].setText('1');d.edited('onset');assert float(d.fields['offset'].text())==3.
    d.sources['offset'].setCurrentIndex(2);assert float(d.fields['offset'].text())==4.
    assert float(d.fields['duration'].text())==3.
    d.name.setCurrentText('');d.accept();assert d.value is None
    d.name.setCurrentText('Created');d.accept();assert d.value['created'] and d.value['code']==7
    assert d.value['time']==1. and d.value['end_time']==4.
    d.close()


def test_project_local_event_add_delete_restore_and_export(view,app,tmp_path,monkeypatch):
    w,pre,_,errors=view;record=pre.record();original=record['frame'].copy(deep=True);original_attrs=copy.deepcopy(record['frame'].attrs)
    time,before,excluded=event_edit_context(pre)
    event=dict(time=12.345,end_time=13.579,duration_s=1.234,code=77,label='Custom complete name',created=True,event_id='new')
    update_events(pre,before+[event],excluded|{'new'});settle(app)
    _,events=current_events(pre);found=next(e for e in events if e['code']==77)
    assert found['time']==12.345 and found['end_time']==13.579
    assert not pre.delete_event_button.isEnabled() and pre.event_table.columnCount()==8
    row=next(i for i,e in enumerate(events) if e['code']==77)
    assert pre.event_table.item(row,7).text() in ('新建事件','New event')
    pd.testing.assert_frame_equal(record['frame'],original,check_flags=False)
    # Exact records and manual provenance survive a portable project snapshot.
    state=w.session_snapshot();w.restore_project(state);settle(app)
    _,events=current_events(pre);assert any(e.get('created') and e['time']==12.345 for e in events)
    from fiberstudio.pretreat import export_results
    record=pre.record();result=record['result'];assert result is not None
    folder=tmp_path/'export'
    export_results([(record['config'].path,result,record['details'])],folder,save_records=True,metrics=['dff'],channels=None)
    from fiberstudio.core import read_table,get_arrays,detect_events,Source
    csv=next(folder.glob('*_pretreat.csv'));loaded=read_table(csv)
    assert list(folder.glob('*_events.csv'))
    time_col=next(c for c in loaded if c.startswith('Time('));source=Source(str(csv),loaded,time_col,'Events',[c for c in loaded if c.endswith('dF_F0')])
    t,e=get_arrays(source);restored=detect_events(t,e)
    assert any(e['code']==77 and e['time']==12.345 and e.get('created') for e in restored)
    pre.event_table.selectRow(next(i for i,e in enumerate(events) if e['code']==77));settle(app);assert pre.delete_event_button.isEnabled()
    delete_event(pre);assert not any(e['code']==77 for e in current_events(pre)[1])
    assert not pre.delete_event_button.isEnabled() and not errors


@pytest.mark.parametrize('preview',['multi','channel'])
def test_cursor_add_event_prefills_exact_cursor_and_sampling_interval(view,monkeypatch,preview):
    _,pre,_,errors=view;seen=[]
    def accept(dialog):
        seen.append({k:float(v.text()) for k,v in dialog.fields.items()})
        dialog.name.setCurrentText('New at cursor');dialog.accept();return W.QDialog.Accepted
    monkeypatch.setattr(EventDialog,'exec_',accept)
    manager=pre.multi_preview.canvas.cursors if preview=='multi' else pre.canvas.cursors
    manager.add_event_callback(7.12345)
    assert seen[0]['onset']==7.12345
    time,_=current_events(pre);assert np.isclose(seen[0]['duration'],np.median(np.diff(time)))
    assert any(e['label']=='New at cursor' for e in current_events(pre)[1]) and not errors


@pytest.mark.parametrize('preview',['multi','channel'])
def test_cursor_context_menu_add_event_uses_seconds(view,app,monkeypatch,preview):
    from types import SimpleNamespace
    _,pre,multi,errors=view
    pre.tabs.setCurrentWidget(multi if preview=='multi' else pre.preview)
    if preview=='multi':multi.refresh(True);canvas=multi.canvas
    else:pre.draw();canvas=pre.canvas
    settle(app)
    manager=canvas.cursors;manager.fetch('v',1);manager.set_position('v',1,'7.5');canvas.draw()
    seen=[];manager.add_event_callback=seen.append
    def choose(menu,*_):
        action=next(action for action in menu.actions() if action.text() in ('新增事件…','Add event…'))
        action.trigger();return action
    monkeypatch.setattr(W.QMenu,'exec_',choose)
    ax=canvas.figure.axes[0];x,y=ax.transData.transform((7.5,0));event=SimpleNamespace(button=3,inaxes=ax,x=x,y=(ax.bbox.y0+ax.bbox.y1)/2)
    manager.press(event);assert seen==[7.5] and not errors


def test_edited_events_survive_reprocessing_and_decimation(view):
    from fiberstudio.pretreat import process,arrays
    from fiberstudio.curves import process_curves
    from fiberstudio.core import detect_events
    _,pre,_,errors=view;time,events,excluded=event_edit_context(pre)
    event=dict(time=7.12345,end_time=7.54321,duration_s=.41976,code=41,label='Not on sample grid',created=True,event_id='exact')
    update_events(pre,events+[event],excluded|{'exact'})
    table,details=process(pre.record()['frame'],pre.config())
    assert any(e['code']==41 and e['time']==7.12345 for e in details['rwd_events'])
    output,_=process_curves(table,dict(downsample=True,stride=9))
    from fiberstudio.rwd_events import event_values
    restored=detect_events(output['Time(s)'].to_numpy(),event_values(output,'Events'))
    assert any(e['code']==41 and e['time']==7.12345 and e['end_time']==7.54321 for e in restored)
    assert not errors
