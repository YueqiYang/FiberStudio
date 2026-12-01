"""Native keyboard, cursor dragging, static/live fields and time display checks."""
import copy
import numpy as np
from PyQt5 import QtCore,QtWidgets as W
from PyQt5.QtTest import QTest


def run_cursor_check(window,pre,destination,settle,await_work):
    window.mode.setCurrentIndex(window.mode.findData('pretreat'));pre.tabs.setCurrentWidget(pre.preview);pre.edit_channel.setCurrentIndex(0)
    pre.preview_unit.setCurrentText('s');pre.toolbar.home();settle()
    canvas=pre.canvas;manager=canvas.cursors;manager.clear();canvas.setFocus();window.activateWindow();W.QApplication.setActiveWindow(window);settle();window.update_cursor_shortcuts()
    def point(x,fraction=.5):
        ax=pre.figure.axes[0];px=ax.transData.transform((x,0))[0];py=ax.bbox.y0+ax.bbox.height*fraction
        return QtCore.QPoint(round(px/canvas.devicePixelRatioF()),round(canvas.height()-py/canvas.devicePixelRatioF()))
    def fetch(number,x,direction='v'):
        QTest.mouseMove(canvas,point(x,.15+.07*number));settle(.03);canvas.setFocus();window.update_cursor_shortcuts()
        QTest.keyClick(canvas,int(QtCore.Qt.Key_0)+number,QtCore.Qt.ControlModifier if direction=='v' else QtCore.Qt.AltModifier);settle(.03)
        assert str(number) in manager.state()[direction],(number,direction,window.cursor_shortcuts[f'Ctrl+{number}' if direction=='v' else f'Alt+{number}'].isEnabled())
    for number in range(10):fetch(number,30+number*15)
    for number in range(1,10):fetch(number,80,'h')
    manager.fetch('h',0);assert len(manager.state()['v'])==len(manager.state()['h'])==10
    manager.clear();fetch(0,40);fetch(1,60);fetch(1,80,'h')
    original_value=manager.state()['v']['0']['value']
    menu=W.QMenu();pre.fit_start.populate_cursor_menu(menu)
    next(action for action in menu.actions() if action.text().startswith('V0 ')).trigger();assigned=pre.fit_start.value()
    # A cursor drag uses the real mouse and must not rewrite one-shot fields.
    def drag_vertical(number,new_x):
        start=manager.state()['v'][str(number)]['value'];p=point(start,.37);q=point(new_x,.37)
        QTest.mousePress(canvas,QtCore.Qt.LeftButton,pos=p)
        from PyQt5 import QtGui
        W.QApplication.sendEvent(canvas,QtGui.QMouseEvent(QtCore.QEvent.MouseMove,QtCore.QPointF(q),QtCore.Qt.NoButton,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier))
        QTest.mouseRelease(canvas,QtCore.Qt.LeftButton,pos=q);settle()
    drag_vertical(0,43);assert manager.state()['v']['0']['value']>original_value and pre.fit_start.value()==assigned
    # View zoom, optimisation, history and clipboard shortcuts.
    before=pre.figure.axes[0].get_xlim();QTest.keyClick(canvas,QtCore.Qt.Key_I,QtCore.Qt.ControlModifier);settle()
    after=pre.figure.axes[0].get_xlim();assert np.ptp(after)<np.ptp(before)
    QTest.keyClick(canvas,QtCore.Qt.Key_Z,QtCore.Qt.ControlModifier);settle();np.testing.assert_allclose(pre.figure.axes[0].get_xlim(),before)
    QTest.keyClick(canvas,QtCore.Qt.Key_Z,QtCore.Qt.ControlModifier|QtCore.Qt.ShiftModifier);settle();np.testing.assert_allclose(pre.figure.axes[0].get_xlim(),after)
    left=after[0];QTest.keyClick(canvas,QtCore.Qt.Key_E,QtCore.Qt.ControlModifier);settle();assert abs(pre.figure.axes[0].get_xlim()[0]-left)<1e-7
    QTest.keyClick(canvas,QtCore.Qt.Key_R,QtCore.Qt.ControlModifier);settle();assert abs(pre.figure.axes[0].get_xlim()[0]-left)<1e-7
    pre.figure.axes[0].set_ylim(-1e4,1e4);QTest.keyClick(canvas,QtCore.Qt.Key_Q,QtCore.Qt.ControlModifier);settle();assert np.ptp(pre.figure.axes[0].get_ylim())<1000
    clipboard=W.QApplication.clipboard();mime=clipboard.mimeData();saved_mime={fmt:bytes(mime.data(fmt)) for fmt in mime.formats()} if mime else {}
    QTest.keyClick(canvas,QtCore.Qt.Key_C,QtCore.Qt.ControlModifier);settle();assert not clipboard.image().isNull()
    restored=QtCore.QMimeData()
    for fmt,data in saved_mime.items():restored.setData(fmt,data)
    clipboard.setMimeData(restored)
    saved_action=window.save_project;calls=[];window.save_project=lambda:calls.append(True)
    try:QTest.keyClick(canvas,QtCore.Qt.Key_S,QtCore.Qt.ControlModifier);settle();assert calls
    finally:window.save_project=saved_action
    pre.toolbar.home();settle()
    # Interval-statistics boundaries can be one-shot values or cursor-following.
    stats=pre.statistics;stats.time_mode.setCurrentIndex(stats.time_mode.findData('absolute'));stats.refresh_channels()
    for name,box in stats.checks.items():box.setChecked(name=='PVN-Ratio')
    stats.dff.setChecked(True);stats.z.setChecked(False)
    entries=manager.entries('v');entry0=next(e for e in entries if e['number']==0);entry1=next(e for e in entries if e['number']==1)
    stats.assign_cursor_boundary(0,1,entry0,True);stats.assign_cursor_boundary(0,2,entry1,False);settle(.5);await_work(pre)
    fixed_end=float(stats.windows.item(0,2).text());drag_vertical(0,46)
    assert abs(float(stats.windows.item(0,1).text())-manager.state()['v']['0']['value'])<1e-6,(stats.windows.item(0,1).text(),manager.state(),stats.cursor_bindings,manager.scope)
    assert float(stats.windows.item(0,2).text())==fixed_end
    settle(.5);await_work(pre);assert len(stats.frame) and (0,1) in stats.cursor_bindings
    stats.time_mode.setCurrentIndex(stats.time_mode.findData('event'));stats.event.setCurrentIndex(stats.event.findData(1));settle()
    origin=stats.cursor_origin(pre.config().path)
    assert abs(float(stats.windows.item(0,1).text())-(manager.state()['v']['0']['value']-origin))<1e-6
    # Restore absolute mode and bind both sides before persisting.
    stats.time_mode.setCurrentIndex(stats.time_mode.findData('absolute'))
    stats.assign_cursor_boundary(0,2,entry1,True);settle(.5);await_work(pre)
    snapshot=window.session_snapshot();assert snapshot['view']['pretreat']['cursors'] and len(snapshot['view']['pretreat']['statistics_settings']['cursor_bindings'])==2
    window.restore_project(snapshot);settle();await_work(pre)
    manager=pre.canvas.cursors;assert len(stats.cursor_bindings)==2 and '0' in manager.state()['v']
    pre.tabs.setCurrentWidget(pre.preview);canvas.setFocus();settle()
    # Double-click edits the axis title; time formats use the explicit unit selector.
    original_dialog=W.QInputDialog.getText;W.QInputDialog.getText=lambda *args,**kwargs:('Custom time',True)
    try:
        canvas.draw();label=pre.figure.axes[-1].xaxis.label.get_window_extent(canvas.get_renderer())
        p=QtCore.QPoint(round((label.x0+label.width*.5)/canvas.devicePixelRatioF()),round(canvas.height()-(label.y0+label.height*.5)/canvas.devicePixelRatioF()))
        QTest.mouseDClick(canvas,QtCore.Qt.LeftButton,pos=p);settle();assert pre.figure.axes[-1].get_xlabel()=='Custom time'
    finally:W.QInputDialog.getText=original_dialog
    pre.preview_unit.setCurrentText("hh:mm:ss");settle()
    pre.toolbar.home();manager.fetch('v',9);manager.set_position('v',9,'02:00');canvas.draw();settle()
    # Right-click Set Position dialog accepts mm:ss.s and prevents right-pan.
    def fill_position():
        dialog=W.QApplication.activeModalWidget()
        if isinstance(dialog,W.QDialog):
            editor=dialog.findChild(W.QComboBox);editor.setEditText('34:55.9');dialog.findChild(W.QDialogButtonBox).button(W.QDialogButtonBox.Ok).click()
    def choose_position():
        popup=W.QApplication.activePopupWidget()
        if isinstance(popup,W.QMenu):
            QtCore.QTimer.singleShot(120,fill_position);popup.actions()[0].trigger();popup.close()
    old_view=pre.figure.axes[0].get_xlim();QtCore.QTimer.singleShot(120,choose_position)
    QTest.mouseClick(canvas,QtCore.Qt.RightButton,pos=point(120,.3));settle()
    assert abs(manager.state()['v']['9']['value']-2095.9)<1e-7;np.testing.assert_allclose(pre.figure.axes[0].get_xlim(),old_view)
    pre.preview_unit.setCurrentText('ms');settle();manager.set_position('v',9,'12345');assert manager.state()['v']['9']['value']==12.345
    manager.remove('v',9);pre.preview_unit.setCurrentText('hh:mm:ss');settle()
    stats.cursor_timer.stop();window.grab().save(str(destination/'cursors_time_view.png'))
    pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(0);settle();window.grab().save(str(destination/'cursor_bound_statistics.png'))
    pre.tabs.setCurrentWidget(pre.preview)
