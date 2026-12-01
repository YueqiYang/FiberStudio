"""Actual Qt wheel/pan events while a raw SpanSelector is armed."""
import numpy as np
from PyQt5 import QtCore,QtGui,QtWidgets as W
from PyQt5.QtTest import QTest


def run_navigation_check(pre,settle):
    pre.tabs.setCurrentWidget(pre.preview);settle()
    canvas=pre.canvas
    def local(px,py):return QtCore.QPoint(round(px/canvas.devicePixelRatioF()),round(canvas.height()-py/canvas.devicePixelRatioF()))
    def wheel(ax,direction):
        px,py=(ax.bbox.x0+ax.bbox.width*.5,ax.bbox.y0-5*canvas.devicePixelRatioF()) if direction=='x' else (ax.bbox.x0-5*canvas.devicePixelRatioF(),ax.bbox.y0+ax.bbox.height*.5)
        point=local(px,py)
        event=QtGui.QWheelEvent(QtCore.QPointF(point),QtCore.QPointF(canvas.mapToGlobal(point)),QtCore.QPoint(),QtCore.QPoint(0,120),QtCore.Qt.NoButton,QtCore.Qt.NoModifier,QtCore.Qt.NoScrollPhase,False)
        W.QApplication.sendEvent(canvas,event);settle()
    axes=pre.figure.axes;original=axes[0].get_xlim();raw_y=axes[0].get_ylim()
    wheel(axes[2],'x')
    zoomed=axes[0].get_xlim();assert np.ptp(zoomed)<np.ptp(original)
    np.testing.assert_allclose(axes[0].get_ylim(),raw_y)
    wheel(axes[0],'y');zoom_y=axes[0].get_ylim();assert np.ptp(zoom_y)<np.ptp(raw_y)
    pre.arm_selection('baseline');settle()
    ax=pre.figure.axes[0];np.testing.assert_allclose(ax.get_xlim(),zoomed);np.testing.assert_allclose(ax.get_ylim(),zoom_y)
    assert pre.selection_target=='baseline'
    before=ax.get_xlim();p=local(ax.bbox.x0+ax.bbox.width*.5,ax.bbox.y0+ax.bbox.height*.5);q=QtCore.QPoint(p.x()+40,p.y())
    QTest.mousePress(canvas,QtCore.Qt.RightButton,pos=p)
    W.QApplication.sendEvent(canvas,QtGui.QMouseEvent(QtCore.QEvent.MouseMove,QtCore.QPointF(q),QtCore.Qt.NoButton,QtCore.Qt.RightButton,QtCore.Qt.NoModifier))
    QTest.mouseRelease(canvas,QtCore.Qt.RightButton,pos=q);settle()
    assert ax.get_xlim()!=before and pre.selection_target=='baseline'
    # Toolbar pan is also available without consuming the selection.
    pre.toolbar.pan();assert canvas.widgetlock.locked() and pre.toolbar._actions["pan"].isChecked();pre.toolbar.pan();assert not pre.toolbar._actions["pan"].isChecked()
    before=ax.get_xlim();wheel(pre.figure.axes[2],'x');assert ax.get_xlim()!=before and pre.selection_target=='baseline'
    pre.toolbar.home();settle();np.testing.assert_allclose(ax.get_xlim(),original)
    pre.selection_target=None;pre.draw();settle()
    pre.arm_selection('offset');assert all(button.isChecked() for button in pre.selection_buttons['offset'])
    pre.arm_selection('offset');assert pre.selection_target is None and all(not button.isChecked() for button in pre.selection_buttons['offset'])
    pre.toolbar.zoom();assert pre.toolbar._actions['zoom'].isChecked()
    settle();pre.host.grab().save(str(pre.host.preference_path.parent.parent/'zoom_mode_active.png'))
    pre.toolbar.zoom();assert not pre.toolbar._actions['zoom'].isChecked()
