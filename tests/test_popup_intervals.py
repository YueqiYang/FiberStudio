import numpy as np
import copy
from PyQt5 import QtCore,QtGui,QtWidgets as W
from PyQt5.QtTest import QTest
from test_multi_preview import view,app,settle
from fiberstudio.pretreat import Level
from test_plot_popup import popup_errors_fail_instead_of_blocking


def point(dialog,x,fraction=.4):
    axis=dialog.axis;ratio=dialog.canvas.devicePixelRatioF()
    px=axis.transData.transform((x,0))[0];py=axis.bbox.y0+axis.bbox.height*fraction
    return QtCore.QPoint(round(px/ratio),round(dialog.canvas.height()-py/ratio))


def drag(dialog,start,end,ctrl=False):
    canvas=dialog.canvas;modifiers=QtCore.Qt.ControlModifier if ctrl else QtCore.Qt.NoModifier
    a,b=point(dialog,start),point(dialog,end)
    QTest.mousePress(canvas,QtCore.Qt.LeftButton,modifiers,pos=a)
    event=QtGui.QMouseEvent(QtCore.QEvent.MouseMove,QtCore.QPointF(b),QtCore.Qt.NoButton,QtCore.Qt.LeftButton,modifiers)
    QtCore.QCoreApplication.sendEvent(canvas,event)
    QTest.mouseRelease(canvas,QtCore.Qt.LeftButton,modifiers,pos=b)


def test_popup_fit_intervals_drag_add_delete_and_keep_view(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.preview);pre.side_tabs.setCurrentIndex(2);pre.channel_tabs.setCurrentIndex(1)
    channel=pre.channel();channel.fit_regions=[[5.,10.]];pre.draw();settle(app)
    dialog=pre.canvas.plot_popup.open(pre.figure.axes[0]);settle(app)
    try:
        workspace=dialog.interval_workspace;editor=workspace.editor
        assert workspace.name==channel.name and editor.select('fit',0)
        dialog.axis.set_xlim(0,40);dialog.canvas.draw();limits=(dialog.axis.get_xlim(),dialog.axis.get_ylim())
        drag(dialog,5,7);settle(app)
        np.testing.assert_allclose(channel.fit_regions[0],[7,10],atol=.12)
        assert pre.fit_list.currentRow()==0
        assert editor.select('fit',0);drag(dialog,8.5,10.5);settle(app)
        np.testing.assert_allclose(channel.fit_regions[0],[9,12],atol=.15)
        drag(dialog,20,24,ctrl=True);settle(app)
        assert len(channel.fit_regions)==2 and pre.fit_list.count()==2
        np.testing.assert_allclose(channel.fit_regions[1],[20,24],atol=.12)
        assert editor.select('fit',1);QTest.keyClick(dialog.canvas,QtCore.Qt.Key_Delete);settle(app)
        assert len(channel.fit_regions)==1 and pre.fit_list.count()==1
        assert dialog.axis.get_xlim()==limits[0] and dialog.axis.get_ylim()==limits[1]
        assert not errors
    finally:dialog.close();settle(app)


def test_popup_baseline_drag_updates_original_and_keeps_event_labels(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.preview);pre.side_tabs.setCurrentIndex(2);pre.channel_tabs.setCurrentIndex(0)
    channel=pre.channel();channel.baseline=Level('mean',100,[1.,3.]);pre.record()['frame'].loc[40,'Events']=1;pre.show_events.setChecked(True);pre.draw();settle(app)
    axis=pre.figure.axes[0];labels=[text.get_text() for text in axis.texts if text.get_gid()=='event-label'];assert labels
    dialog=pre.canvas.plot_popup.open(axis);settle(app)
    try:
        editor=dialog.interval_workspace.editor;assert editor.select('baseline',0)
        dialog.axis.set_xlim(0,40);dialog.canvas.draw();drag(dialog,3,5);settle(app)
        np.testing.assert_allclose(channel.baseline.window,[1,5],atol=.12)
        assert np.isfinite(channel.baseline.value) and not channel.levels_confirmed
        assert not errors
    finally:dialog.close();settle(app)
    assert [text.get_text() for text in dialog.controller.canvas.figure.axes[0].texts if text.get_gid()=='event-label']==labels


def test_popup_interval_edits_return_to_origin_file_and_channel(view,app,tmp_path):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.preview);pre.side_tabs.setCurrentIndex(2);pre.channel_tabs.setCurrentIndex(1)
    origin=pre.record();origin['config'].channels[0].fit_regions=[[5.,10.]]
    other=copy.deepcopy(origin);other['config'].path=str(tmp_path/'other.csv');other['config'].channels[0].fit_regions=[[35.,40.]]
    pre.records.append(other);item=W.QListWidgetItem('other.csv');item.setCheckState(QtCore.Qt.Checked);pre.files.addItem(item);pre.draw();settle(app)
    dialog=pre.canvas.plot_popup.open(pre.figure.axes[0]);settle(app)
    try:
        pre.files.setCurrentRow(1);pre.edit_channel.setCurrentIndex(1);settle(app)
        editor=dialog.interval_workspace.editor;assert editor.select('fit',0)
        dialog.axis.set_xlim(0,40);dialog.canvas.draw();drag(dialog,5,7);settle(app)
        np.testing.assert_allclose(origin['config'].channels[0].fit_regions[0],[7,10],atol=.12)
        assert other['config'].channels[0].fit_regions==[[35.,40.]]
        assert pre.record() is origin and pre.channel().name==dialog.interval_workspace.name and not errors
    finally:dialog.close();settle(app)
