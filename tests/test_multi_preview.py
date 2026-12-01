import os,copy,time
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
import pandas as pd
import pytest
from PyQt5 import QtCore,QtGui,QtWidgets as W
from PyQt5.QtTest import QTest
from fiberstudio.app import Window
from fiberstudio.pretreat import Config,Channel,Level,process,config_from_dict
from fiberstudio.curves import process_curves
from fiberstudio.display import DraggableChannel


@pytest.fixture(scope='module')
def app():
    application=W.QApplication.instance() or W.QApplication([])
    if os.path.isfile(r'C:\Windows\Fonts\msyh.ttc'):QtGui.QFontDatabase.addApplicationFont(r'C:\Windows\Fonts\msyh.ttc')
    yield application


def settle(app):
    for _ in range(4):app.processEvents();time.sleep(.01)


def await_work(pre,app):
    end=time.monotonic()+15
    while pre.busy() and time.monotonic()<end:app.processEvents();time.sleep(.01)
    settle(app);assert not pre.busy()


@pytest.fixture
def view(app,tmp_path,monkeypatch):
    monkeypatch.setenv('FIBERSTUDIO_PROFILE_DIR',str(tmp_path/'profile'))
    window=Window();errors=[];window.message=errors.append;window.resize(1280,850);window.show()
    window.mode.setCurrentIndex(window.mode.findData('pretreat'));pre=window.pretreat_workspace
    t=np.arange(0,60,.2)
    frame=pd.DataFrame({'Time':t,'Events':np.zeros(len(t),int),'CH1-410':100+.2*np.sin(t),'CH1-470':200+.5*np.sin(t)+3*np.exp(-((t-25)/3)**2)})
    path=tmp_path/'record.csv';frame.to_csv(path,index=False)
    config=Config(str(path),'Time','Events',channels=[Channel('CH1-410','ch1',model='none',baseline=Level(value=100)),Channel('CH1-470','ch1',model='none',baseline=Level(value=200),motion='ratio',reference='CH1-410',ratio_output='channel')],f0_window=[0,10],zscore=True)
    base,details=process(frame,config);config=config_from_dict(details['config'])
    result,curve=process_curves(base,config.curve);details['curve_processing']=curve
    for channel in config.channels:
        if channel.derived_from:frame[channel.name]=base[channel.name+' | raw']
        channel.levels_confirmed=True
    bleach=base[[c for c in base if c in ('Time(s)','Events') or c.endswith((' | raw',' | offset',' | fit',' | bleach'))]].copy()
    pre.records=[dict(frame=frame,config=config,result=result,base_result=base,details=details,statistics=None,bleach_result=bleach,bleach_details=copy.deepcopy(details),status='')]
    item=W.QListWidgetItem(path.name);item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item);pre.files.setCurrentRow(0)
    panel=pre.multi_preview;pre.tabs.setCurrentWidget(panel);settle(app);panel.canvas.draw();settle(app)
    yield window,pre,panel,errors
    pre.statistics.cursor_timer.stop()
    if pre.busy():pre.cancel_work();await_work(pre,app)
    window._restarting=True;window.close();window.deleteLater();settle(app)


def plotted(panel):return [ax._channel_key for ax in panel.figure.axes if hasattr(ax,'_channel_key')]


def test_wheel_on_channel_name_scrolls_view_without_zoom(view,app):
    _,pre,panel,_=view
    panel.scroll.setFixedHeight(220);settle(app);panel.canvas.draw()
    bar=panel.scroll.verticalScrollBar();assert bar.maximum()>0
    bar.setValue(0);settle(app)
    ax=panel.figure.axes[0];box=ax.yaxis.label.get_window_extent(panel.canvas.get_renderer())
    x,y=box.get_points().mean(axis=0);ratio=panel.canvas.devicePixelRatioF()
    point=QtCore.QPoint(int(x/ratio),int(panel.canvas.height()-y/ratio))
    before=[a.get_ylim() for a in panel.figure.axes]
    event=QtGui.QWheelEvent(QtCore.QPointF(point),QtCore.QPointF(panel.canvas.mapToGlobal(point)),QtCore.QPoint(),QtCore.QPoint(0,-120),QtCore.Qt.NoButton,QtCore.Qt.NoModifier,QtCore.Qt.NoScrollPhase,False)
    W.QApplication.sendEvent(panel.canvas,event);settle(app)
    assert bar.value()>0
    assert [a.get_ylim() for a in panel.figure.axes]==before


def test_preview_selection_commits_and_switches_editor(view,app):
    window,pre,_,errors=view
    pre.tabs.setCurrentWidget(pre.preview)
    first=pre.channel().name
    target=next(c.name for c in pre.config().channels if c.name!=first)
    pre.region.setText('edited region')
    pre.preview_checks[target].click();settle(app)
    assert pre.channel().name==pre.edit_channel.currentText()==pre.preview_channel.currentText()==target
    assert next(c for c in pre.config().channels if c.name==first).region=='edited region'
    pre.region.setText('')
    pre.preview_channel.setCurrentText(first);settle(app)
    assert pre.channel().name==pre.edit_channel.currentText()==pre.preview_channel.currentText()==target
    assert len(errors)==1


def test_tab_order_default_selection_and_processed_values(view):
    window,pre,panel,errors=view
    assert pre.tabs.indexOf(panel)==pre.tabs.indexOf(pre.preview)+1==pre.tabs.indexOf(pre.curves)-1
    assert pre.tabs.tabText(pre.tabs.indexOf(pre.preview))=='分通道预处理'
    assert plotted(panel)==list(panel.checks) and all(box.isChecked() for box in panel.checks.values())
    assert len(panel.figure.axes)==3
    assert all(panel.figure.axes[i].get_position().y0>panel.figure.axes[i+1].get_position().y0 for i in range(2))
    for ax in panel.figure.axes:
        column=panel.columns[ax._channel_key]['dff']
        np.testing.assert_allclose(ax.lines[0].get_ydata(),pre.record()['result'][column])
        assert ax._channel_key in ax.get_ylabel()
    assert window.active_cursor_manager() is panel.canvas.cursors and not errors


def test_only_calculated_metrics_are_available(view,app):
    _,pre,panel,_=view
    assert [panel.metric.itemData(i) for i in range(panel.metric.count())]==['dff','z']
    panel.metric.setCurrentIndex(panel.metric.findData('z'));settle(app)
    for ax in panel.figure.axes:np.testing.assert_allclose(ax.lines[0].get_ydata(),pre.record()['result'][panel.columns[ax._channel_key]['z']])
    pre.record()['result']=pre.record()['result'].drop(columns=[c for c in pre.record()['result'] if c.endswith((' | dF_F0',' | dR_R0'))])
    pre.draw();settle(app)
    assert panel.metric.count()==1 and panel.metric.currentData()=='z' and not panel.metric.isEnabled()
    pre.record()['result']=pre.record()['result'].drop(columns=[c for c in pre.record()['result'] if c.endswith(' | zscore')])
    pre.draw();settle(app)
    assert panel.metric.count()==1 and panel.metric.currentData()=='processed'


def test_display_selection_does_not_change_processing_or_results(view,app):
    _,pre,panel,_=view;table=pre.record()['result'];enabled=[c.enabled for c in pre.config().channels]
    name=panel.order[0];box=panel.checks[name]
    QTest.mouseClick(box,QtCore.Qt.LeftButton,pos=QtCore.QPoint(7,box.height()//2));settle(app)
    assert name not in plotted(panel) and not panel.checks[name].isChecked()
    assert pre.record()['result'] is table and [c.enabled for c in pre.config().channels]==enabled
    pre.record()['result']=None;pre.draw();settle(app)
    assert not plotted(panel) and not panel.columns


def test_native_choice_drop_reorders_panels_without_unchecking(view,app):
    _,_,panel,_=view;last=panel.order[-1];mime=QtCore.QMimeData();mime.setData(DraggableChannel.mime_type,last.encode())
    point=QtCore.QPoint(0,panel.choices.height()//2)
    enter=QtGui.QDragEnterEvent(point,QtCore.Qt.MoveAction,mime,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier)
    W.QApplication.sendEvent(panel.choices,enter);assert enter.isAccepted()
    drop=QtGui.QDropEvent(QtCore.QPointF(point),QtCore.Qt.MoveAction,mime,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier)
    W.QApplication.sendEvent(panel.choices,drop);settle(app)
    assert drop.isAccepted() and panel.order[0]==last and plotted(panel)[0]==last
    assert all(box.isChecked() for box in panel.checks.values())


def test_y_axis_name_mouse_drag_reorders_panels_and_preserves_view(view,app):
    _,_,panel,_=view;canvas=panel.canvas
    panel.figure.axes[0].set_xlim(10,40);canvas.draw();settle(app)
    source=panel.figure.axes[-1];name=source._channel_key;box=source.yaxis.label.get_window_extent(canvas.get_renderer())
    def local(x,y):return QtCore.QPoint(round(x/canvas.devicePixelRatioF()),round(canvas.height()-y/canvas.devicePixelRatioF()))
    first=local(box.x0+box.width/2,box.y0+box.height/2)
    target=panel.figure.axes[0];last=local(target.bbox.x0-15,target.bbox.y0+target.bbox.height*.8)
    QTest.mousePress(canvas,QtCore.Qt.LeftButton,pos=first)
    W.QApplication.sendEvent(canvas,QtGui.QMouseEvent(QtCore.QEvent.MouseMove,QtCore.QPointF(last),QtCore.Qt.NoButton,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier))
    QTest.mouseRelease(canvas,QtCore.Qt.LeftButton,pos=last);settle(app)
    assert panel.order[0]==name and plotted(panel)[0]==name
    np.testing.assert_allclose(panel.figure.axes[0].get_xlim(),[10,40])
    assert not canvas.widgetlock.locked() and list(panel.checks)==panel.order


def test_curve_processing_opens_multi_preview_with_processed_data(view,app):
    _,pre,panel,errors=view;original=pre.record()['result'].copy()
    pre.tabs.setCurrentWidget(pre.curves);pre.curves.enabled.setChecked(True);pre.curves.window.setValue(1.4)
    pre.curves.downsample.setChecked(True);pre.curves.stride.setValue(3);pre.curves.apply_checked();await_work(pre,app)
    assert not errors and pre.tabs.currentWidget() is panel
    assert len(pre.record()['result'])<len(original)
    for ax in panel.figure.axes:
        name=panel.columns[ax._channel_key]['dff'];line=ax.lines[0]
        np.testing.assert_allclose(line.get_xdata(),pre.record()['result']['Time(s)'])
        np.testing.assert_allclose(line.get_ydata(),pre.record()['result'][name])


def test_multi_preview_project_roundtrip(view,app):
    window,pre,panel,errors=view;order=list(reversed(panel.order));panel.reorder(order);panel.checks[order[1]].setChecked(False)
    panel.metric.setCurrentIndex(panel.metric.findData('z'));panel.unit.setCurrentText('min')
    panel.canvas.cursors.fetch('v',0);panel.canvas.cursors.set_position('v',0,'.25')
    snapshot=window.session_snapshot();window.restore_project(snapshot);await_work(pre,app)
    pre.tabs.setCurrentWidget(panel);settle(app)
    assert not errors and panel.order==order and not panel.checks[order[1]].isChecked()
    assert panel.metric.currentData()=='z' and panel.unit.currentText()=='min'
    assert panel.canvas.cursors.state()['v']['0']['value']==15


def test_multi_cursor_can_follow_a_statistics_boundary(view,app):
    window,pre,panel,_=view;manager=panel.canvas.cursors;manager.fetch('v',0);manager.set_position('v',0,'5')
    assert window.cursor_entries('v')[0]['scope']==manager.scope
    stats=pre.statistics;stats.time_mode.setCurrentIndex(stats.time_mode.findData('absolute'))
    stats.assign_cursor_boundary(0,1,manager.entries('v')[0],True)
    manager.set_position('v',0,'7')
    assert float(stats.windows.item(0,1).text())==7
    stats.cursor_timer.stop();pre.tabs.setCurrentWidget(stats)
    assert window.cursor_entries('v')[0]['scope']==manager.scope
