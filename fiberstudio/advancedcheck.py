"""Cross-channel intervals, draggable overlay edits and separate Ratio lifecycle."""
import copy
import numpy as np
from PyQt5 import QtCore,QtGui,QtWidgets as W
from PyQt5.QtTest import QTest


def run_advanced_check(window,pre,destination,settle,await_work):
    window.mode.setCurrentIndex(window.mode.findData('pretreat'));pre.side_tabs.setCurrentIndex(2)
    pre.edit_channel.setCurrentIndex(0);pre.toolbar.home();settle()
    # Apply an interval to all channels using the real target dialog.
    def accept_targets():
        modal=W.QApplication.activeModalWidget()
        if isinstance(modal,W.QDialog):
            modal.findChild(W.QCheckBox).setChecked(True);modal.accept()
    QtCore.QTimer.singleShot(100,accept_targets)
    pre.choose_interval_targets('baseline');assert all(c.baseline.method=='mean' for c in pre.config().channels)
    source=pre.channel();target=pre.config().channels[1]
    assert source.baseline.window==target.baseline.window and source.baseline.value!=target.baseline.value
    assert pre.copy_intervals('fit',source.name,[target.name])
    assert source.fit_regions==pre.config().channels[1].fit_regions
    pre.edit_channel.setCurrentIndex(1)
    m,v,a,b=pre.level_controls['offset'];m.setCurrentIndex(m.findData('mean'));a.setValue(270);b.setValue(290);assert pre.apply_channel()
    origin=pre.channel().name;pre.edit_channel.setCurrentIndex(0)
    menu=W.QMenu();pre.populate_interval_sources(menu,'offset')
    action=next(action for action in menu.actions() if action.text()==origin);action.trigger()
    assert pre.channel().offset.method=='mean' and pre.channel().offset.window==[270,290]
    assert pre.channel().offset.value!=pre.config().channels[1].offset.value
    pre.tabs.setCurrentWidget(pre.preview);pre.toolbar.home();pre.canvas.draw();settle()
    canvas=pre.canvas
    def point(x,fraction=.45):
        ax=pre.figure.axes[0];px=ax.transData.transform((x,0))[0];py=ax.bbox.y0+ax.bbox.height*fraction
        return QtCore.QPoint(round(px/canvas.devicePixelRatioF()),round(canvas.height()-py/canvas.devicePixelRatioF()))
    def drag(p,q):
        QTest.mousePress(canvas,QtCore.Qt.LeftButton,pos=p)
        W.QApplication.sendEvent(canvas,QtGui.QMouseEvent(QtCore.QEvent.MouseMove,QtCore.QPointF(q),QtCore.Qt.NoButton,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier))
        QTest.mouseRelease(canvas,QtCore.Qt.LeftButton,pos=q);settle()
    def activate(key,index=0):
        pre.channel_tabs.setCurrentIndex(1 if key=='fit' else 0);settle()
        pre.canvas.draw();item=next(r for r in pre.interval_editor.regions if r['key']==key and r['index']==index)
        box=item['text'].get_window_extent(canvas.get_renderer());p=QtCore.QPoint(round((box.x0+box.width*.5)/canvas.devicePixelRatioF()),round(canvas.height()-(box.y0+box.height*.5)/canvas.devicePixelRatioF()))
        QTest.mouseClick(canvas,QtCore.Qt.LeftButton,pos=p);settle();assert pre.interval_editor.active==(key,index)
    colors={}
    for page in (0,1):
        pre.channel_tabs.setCurrentIndex(page);settle()
        colors.update({r['key']:r['patch'].get_facecolor() for r in pre.interval_editor.regions})
    assert colors['offset']!=colors['baseline'] and colors['baseline']!=colors['fit']
    # A native click in the sidebar selects its plot region without resetting the view.
    pre.channel_tabs.setCurrentIndex(1);pre.channel_scrolls[1].ensureWidgetVisible(pre.fit_list);settle()
    pre.figure.axes[0].set_xlim(40,100);pre.canvas.draw();settle()
    limits=pre.figure.axes[0].get_xlim();regions=copy.deepcopy(pre.channel().fit_regions)
    item=pre.fit_list.item(1);assert item is not None
    QTest.mouseClick(pre.fit_list.viewport(),QtCore.Qt.LeftButton,pos=pre.fit_list.visualItemRect(item).center());settle()
    assert pre.interval_editor.active==('fit',1) and len(pre.interval_editor.handles)==2
    np.testing.assert_allclose(pre.figure.axes[0].get_xlim(),limits)
    assert pre.channel().fit_regions==regions
    pre.toolbar.home();settle()
    # Legends drag independently, even with a raw interval selection armed.
    pre.arm_selection('fit');settle();canvas.draw()
    legend=pre.figure.axes[0].get_legend();before=legend.get_window_extent(canvas.get_renderer()).frozen()
    a=QtCore.QPoint(round((before.x0+before.width/2)/canvas.devicePixelRatioF()),round(canvas.height()-(before.y0+before.height/2)/canvas.devicePixelRatioF()))
    fit_before=copy.deepcopy(pre.channel().fit_regions);view_before=pre.figure.axes[0].get_xlim()
    drag(a,a+QtCore.QPoint(-70,20))
    after=legend.get_window_extent(canvas.get_renderer())
    assert abs(after.x0-before.x0)>30 and pre.selection_target=='fit'
    assert pre.channel().fit_regions==fit_before and not canvas.widgetlock.locked()
    np.testing.assert_allclose(pre.figure.axes[0].get_xlim(),view_before)
    loc=legend._loc;pre.arm_selection('fit');settle()
    np.testing.assert_allclose(pre.figure.axes[0].get_legend()._loc,loc)
    # Offset and baseline can also be selected by their shaded interiors.
    for region_key in ('baseline','offset'):
        pre.channel_tabs.setCurrentIndex(0);pre.ctrl_level_target.setCurrentIndex(pre.ctrl_level_target.findData(region_key))
        settle()  # Preview redraws are coalesced until the next GUI turn.
        pre.interval_editor.deselect()
        region=next(r for r in pre.interval_editor.regions if r['key']==region_key)
        QTest.mouseClick(canvas,QtCore.Qt.LeftButton,pos=point((region['start']+region['end'])/2,.3));settle()
        assert pre.interval_editor.active==(region_key,0)
        assert region['text'].get_position()[1]>1 and not region['text'].get_clip_on()
    activate('baseline');a,b=pre.channel().baseline.window
    drag(point(a),point(a+3));new_a,new_b=pre.channel().baseline.window
    assert new_a>a+1 and abs(new_b-b)<1e-6
    width=new_b-new_a;drag(point((new_a+new_b)/2),point((new_a+new_b)/2+5))
    np.testing.assert_allclose(np.ptp(pre.channel().baseline.window),width)
    activate('fit');a,b=pre.channel().fit_regions[0]
    drag(point(b),point(b+5));assert pre.channel().fit_regions[0][1]>b+2 and pre.channel().fit_regions[0][0]==a
    old_width=np.ptp(pre.channel().fit_regions[0]);a,b=pre.channel().fit_regions[0]
    drag(point((a+b)/2),point((a+b)/2+2));np.testing.assert_allclose(np.ptp(pre.channel().fit_regions[0]),old_width)
    activate('offset');a,b=pre.channel().offset.window
    drag(point(b),point(b+2));assert pre.channel().offset.window[1]>b+.5
    window.grab().save(str(destination/'editable_intervals.png'))
    original_window=list(pre.channel().offset.window)
    QTest.mouseClick(canvas,QtCore.Qt.LeftButton,pos=point(-5));settle()
    assert pre.interval_editor.active is None and not pre.interval_editor.handles and pre.channel().offset.window==original_window
    # Reset dark levels for a simple, numerically checkable Ratio example.
    for channel in pre.config().channels:channel.offset.method='manual';channel.offset.value=0;channel.model='none'
    pre.select_channel(pre.channels.topLevelItem(0),commit=False);pre.invalidate()
    pre.motion.setCurrentIndex(pre.motion.findData("robust"));pre.motion_exclude.setChecked(False);pre.bleach_exclude.setChecked(False)
    assert not pre.pre.isEnabled() and not pre.post.isEnabled()
    pre.motion_exclude.setChecked(True);assert pre.pre.isEnabled() and pre.post.isEnabled()
    original_question=W.QMessageBox.question;answers=[]
    W.QMessageBox.question=lambda *a,**k:answers.append(True) or W.QMessageBox.Yes
    try:
        pre.motion.setCurrentIndex(pre.motion.findData('ratio'));pre.motion.activated.emit(pre.motion.currentIndex())
    finally:W.QMessageBox.question=original_question
    assert answers and pre.ratio_output.currentData()=='channel'
    pre.ratio_name.setText('PVN-Ratio');assert pre.apply_channel()
    assert not pre.motion_exclude.isEnabled() and not pre.motion_exclude.isChecked()
    pre.bleach_exclude.setChecked(False);assert not pre.pre.isEnabled() and not pre.post.isEnabled()
    pre.bleach_exclude.setChecked(True);assert pre.pre.isEnabled() and pre.post.isEnabled();pre.bleach_exclude.setChecked(False)
    pre.confirm_levels();pre.run_bleach();await_work(pre);pre.run_motion();await_work(pre);pre.run_normalization();await_work(pre)
    record=pre.record();channel=next(c for c in pre.config().channels if c.name=='PVN-Ratio')
    assert channel.derived_from=='PVN 470' and 'PVN-Ratio' in record['frame']
    out=record['base_result'];np.testing.assert_allclose(out['PVN 470 | processed'],out['PVN 470 | bleach'])
    np.testing.assert_allclose(out['PVN-Ratio | processed'],out['PVN 470 | bleach']/out['PVN 410 | bleach'])
    saved=record['frame']['PVN-Ratio'].copy();snapshot=window.session_snapshot()
    window.restore_project(snapshot);settle();await_work(pre)
    record=pre.record();np.testing.assert_allclose(record['frame']['PVN-Ratio'],saved)
    # Upstream calibration edits invalidate the old derived data, then refresh it in step 2.
    pre.edit_channel.setCurrentIndex(0);pre.level_controls['offset'][1].setValue(1);assert pre.apply_channel()
    assert 'PVN-Ratio' not in record['frame'] and record['result'] is None
    pre.confirm_levels();pre.run_bleach();await_work(pre)
    assert 'PVN-Ratio' in pre.record()['frame'] and not np.allclose(pre.record()['frame']['PVN-Ratio'],saved)
    pre.run_motion();await_work(pre);pre.run_normalization();await_work(pre);assert pre.record()['result'] is not None
    pre.edit_channel.setCurrentIndex(pre.edit_channel.findText('PVN-Ratio'));pre.copy_settings();pre.confirm_levels();pre.run_bleach();await_work(pre);pre.run_motion();await_work(pre);pre.run_normalization();await_work(pre)
    assert all(any(c.name=='PVN-Ratio' and c.derived_from for c in r['config'].channels) and 'PVN-Ratio' in r['frame'] for r in pre.records)
    pre.edit_channel.setCurrentIndex(pre.edit_channel.findText('PVN-Ratio'));pre.tabs.setCurrentWidget(pre.preview);settle()
    window.grab().save(str(destination/'separate_ratio.png'))
