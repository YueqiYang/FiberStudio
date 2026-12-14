import copy
import pytest
import numpy as np
import pandas as pd
from PyQt5 import QtWidgets as W,QtCore
from matplotlib.backend_bases import MouseEvent
from fiberstudio.kinetics import kinetics
from test_multi_preview import view,app,settle,await_work


@pytest.mark.parametrize('scope',['current_selected','checked_selected','checked_all'])
def test_apply_menu_scopes(view,app,scope):
    _,pre,_,errors=view;k=pre.research.kinetic
    record=copy.deepcopy(pre.records[0]);record['config'].path+='-second'
    pre.records.append(record);item=W.QListWidgetItem('second');item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item)
    k.refresh();k.all.setChecked(False);k.channels.item(0).setCheckState(QtCore.Qt.Checked)
    k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('latency'))
    selected=k.preview.itemText(0);other=k.channels.item(1).text()
    k.windows.item(0,1).setText('7');k.windows.item(0,2).setText('17')
    actions=k.apply_windows_menu.actions()
    assert [a.text() for a in actions]==['当前文件所选通道','勾选文件所选通道','勾选文件全部通道']
    # Current-file action must work even if the current file is unchecked.
    pre.files.item(0).setCheckState(QtCore.Qt.Unchecked)
    next(a for a in actions if a.data()==scope).trigger()
    second=record['config'].path;first=pre.records[0]['config'].path
    assert k.analysis_windows(second,selected)['latency'][0]['start']==(0 if scope=='current_selected' else 7)
    assert k.analysis_windows(second,other)['latency'][0]['start']==(7 if scope=='checked_all' else 0)
    assert k.analysis_windows(first,other)['latency'][0]['start']==0
    assert k.analysis_windows(second,selected)['exponential'][0]['start']==0
    assert not errors


def test_apply_windows_to_checked_files_and_all_their_channels(view,app):
    _,pre,_,errors=view;k=pre.research.kinetic
    original=pre.records[0]
    for number in (2,3):
        record=copy.deepcopy(original);record['config'].path+=str(number)
        if number==2:
            record['result']=record['result'].rename(columns=lambda c:c.replace('CH1-470','Other'))
            for channel in record['config'].channels:
                if channel.name=='CH1-470':channel.name='Other'
        pre.records.append(record)
        item=W.QListWidgetItem(str(number));item.setCheckState(QtCore.Qt.Checked if number==2 else QtCore.Qt.Unchecked);pre.files.addItem(item)
    k.refresh();k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('latency'))
    k.windows.item(0,1).setText('4');k.windows.item(0,2).setText('14')
    k.copy_windows_to_selected('checked_all')
    assert k.analysis_windows(pre.records[1]['config'].path,'Other')['latency'][0]['start']==4
    assert k.analysis_windows(pre.records[1]['config'].path,'Other')['levels'][0]['start']==0
    assert pre.records[2]['config'].path not in k.channel_windows
    k.transition.setChecked(False);k.tau.setChecked(False);k.threshold.setValue(.001)
    k.calculate();await_work(pre,app)
    assert not errors
    rows=k.summary[k.summary.file==pre.records[1]['config'].path]
    assert not rows.empty and (rows.start_s==4).all()
    assert any('Other' in signal for signal in rows.signal)
    assert set(k.summary.file)=={r['config'].path for r in pre.records[:2]}


def test_channel_specific_core_windows_and_optional_transition():
    t=np.linspace(0,40,401);frame=pd.DataFrame({'Time(s)':t,'A | dF_F0':1-np.exp(-t/3),'B | dF_F0':2-np.exp(-t/5)})
    windows=[dict(label='w',start=0,end=30)]
    summary,fits=kinetics(frame,['A | dF_F0','B | dF_F0'],windows,channel_windows={'B | dF_F0':[dict(label='late',start=5,end=35)]},measure_transition=False,latency=False)
    assert list(summary.start_s)==[0,5] and list(summary.end_s)==[30,35]
    assert summary.t50_s.isna().all() and summary.rise_time_s.isna().all()
    assert np.isfinite(summary.tau_s).all() and not fits.empty


def test_ui_channel_windows_drag_and_restore(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(2);k=pre.research.kinetic;settle(app)
    first=k.preview.itemText(0);second=k.preview.itemText(1)
    k.preview.setCurrentText(first);k.windows.item(0,1).setText('2');k.windows.item(0,2).setText('22')
    k.preview.setCurrentText(second);assert float(k.windows.item(0,1).text())==0
    k.windows.item(0,1).setText('5');k.windows.item(0,2).setText('35')
    k.preview.setCurrentText(first);assert float(k.windows.item(0,1).text())==2
    settle(app);k.canvas.draw();r=k.window_editor.region;ax=r['ax'];mid=np.mean(ax.get_ylim())
    x,y=ax.transData.transform((2,mid));x2,y2=ax.transData.transform((4,mid))
    editor=k.window_editor;editor.press(MouseEvent('button_press_event',k.canvas,x,y,button=1));assert editor.drag
    editor.motion(MouseEvent('motion_notify_event',k.canvas,x2,y2,button=1));editor.release(MouseEvent('button_release_event',k.canvas,x2,y2,button=1))
    assert abs(float(k.windows.item(0,1).text())-4)<.1
    state=k.snapshot();k.restore(state);k.preview.setCurrentText(second)
    assert float(k.windows.item(0,1).text())==5
    k.transition.setChecked(False);k.latency.setChecked(False);k.calculate();await_work(pre,app)
    assert k.summary.t50_s.isna().all() and not errors


def test_three_analysis_windows_reuse_then_diverge_and_hide_fields(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(2);k=pre.research.kinetic;settle(app)
    assert [k.parameter_tabs.tabText(i) for i in range(4)]==['通道','Latency','高低状态水平','指数拟合']
    k.windows.item(0,1).setText('2');k.windows.item(0,2).setText('22')
    k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('latency'))
    assert [float(k.windows.item(0,i).text()) for i in (1,2)]==[2,22]
    k.windows.item(0,1).setText('5');k.windows.item(0,2).setText('15')
    k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('exponential'))
    assert [float(k.windows.item(0,i).text()) for i in (1,2)]==[2,22]
    k.windows.item(0,1).setText('10');k.windows.item(0,2).setText('30')
    k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('levels'))
    assert [float(k.windows.item(0,i).text()) for i in (1,2)]==[2,22]
    assert k.bins.isHidden() and k.low.isHidden() and not k.edge.isHidden()
    k.level.setCurrentIndex(k.level.findData('histogram'));assert not k.bins.isHidden() and k.edge.isHidden() and k.low.isHidden()
    k.level.setCurrentIndex(k.level.findData('manual'));assert k.bins.isHidden() and not k.low.isHidden() and not k.high.isHidden()
    k.calculate();await_work(pre,app)
    rows=k.summary[k.summary.signal==k.columns[k.preview.currentText()]]
    assert set(zip(rows.analysis,rows.start_s,rows.end_s))=={('latency',5,15),('levels',2,22),('exponential',10,30)}
    assert 't50_s' in k.display_summary() and 'tau_s' not in k.display_summary()
    k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('exponential'))
    assert 'tau_s' in k.display_summary() and 't50_s' not in k.display_summary()
    visible=k.display_summary();assert set(visible[visible.signal==k.columns[k.preview.currentText()]].start_s)=={10}
    k.parameter_tabs.setCurrentIndex(1)
    assert k.active_analysis=='latency' and 'latency_s' in k.display_summary() and 'tau_s' not in k.display_summary()
    visible=k.display_summary();assert set(visible[visible.signal==k.columns[k.preview.currentText()]].start_s)=={5}
    k.copy_results();assert 'Latency' in W.QApplication.clipboard().text()
    state=k.snapshot();k.restore(state);k.preview_analysis.setCurrentIndex(k.preview_analysis.findData('latency'))
    assert [float(k.windows.item(0,i).text()) for i in (1,2)]==[5,15]
    assert not errors
