import numpy as np
import pytest
from PyQt5 import QtCore,QtGui,QtWidgets as W
from PyQt5.QtTest import QTest
from test_multi_preview import view,app,settle


def prepare(pre,app,index):
    pre.file_panel.set_expanded(False);pre.side_tabs.setCurrentIndex(2);pre.channel_tabs.setCurrentIndex(1 if index==2 else 0)
    if index in (0,1):pre.ctrl_level_target.setCurrentIndex(index)
    pre.tabs.setCurrentWidget(pre.preview);pre.draw();settle(app);pre.canvas.draw()


def point(pre,x):
    ax=pre.figure.axes[0];px,py=ax.transData.transform((x,sum(ax.get_ylim())/2));r=pre.canvas.devicePixelRatioF()
    return QtCore.QPoint(round(px/r),round(pre.canvas.height()-py/r))


@pytest.mark.parametrize('index,target',[(0,'offset'),(1,'baseline'),(2,'fit')])
def test_ctrl_drag_adds_without_arming_and_keeps_view(view,app,index,target):
    _,pre,_,errors=view;prepare(pre,app,index)
    if target=='fit':pre.channel().fit_regions=[[5.,8.],[12.,15.]];pre.fill_fit_list();pre.draw();settle(app)
    before=list(map(list,pre.channel().fit_regions));ax=pre.figure.axes[0];xlim=ax.get_xlim();ylim=ax.get_ylim()
    values=(17,18) if target=='fit' else (13,14)
    start,end=point(pre,values[0]),point(pre,values[1])
    assert pre.side_tabs.currentIndex()==2
    assert pre.channel_tabs.currentIndex()==(1 if index==2 else 0)
    assert 0 in pre._preview_axis_indices
    QTest.mousePress(pre.canvas,QtCore.Qt.LeftButton,QtCore.Qt.ControlModifier,start)
    assert pre.interval_editor.gestures.drag is not None
    assert pre.interval_editor.gestures.drag['target']==target
    W.QApplication.sendEvent(pre.canvas,QtGui.QMouseEvent(QtCore.QEvent.MouseMove,QtCore.QPointF(end),QtCore.Qt.NoButton,QtCore.Qt.LeftButton,QtCore.Qt.ControlModifier))
    QTest.mouseRelease(pre.canvas,QtCore.Qt.LeftButton,QtCore.Qt.ControlModifier,end);settle(app)
    if target=='fit':
        assert pre.channel().fit_regions[:2]==before and len(pre.channel().fit_regions)==3
        assert pre.fit_list.currentRow()==2
        assert pre.fit_list.item(2).text().startswith('3.')
    else:
        spec=getattr(pre.channel(),target);assert spec.method=='mean'
        np.testing.assert_allclose(spec.window,[13,14],atol=.15)
    np.testing.assert_allclose(pre.figure.axes[0].get_xlim(),xlim)
    np.testing.assert_allclose(pre.figure.axes[0].get_ylim(),ylim)
    assert pre.selection_target is None and not errors


def test_plot_selects_numbered_list_and_delete_is_scoped(view,app):
    _,pre,_,errors=view;prepare(pre,app,2)
    pre.channel().fit_regions=[[5.,8.],[12.,15.]];pre.fill_fit_list();pre.draw();settle(app);pre.canvas.draw()
    item=next(r for r in pre.interval_editor.regions if r['key']=='fit' and r['index']==1)
    box=item['text'].get_window_extent(pre.canvas.get_renderer());px,py=box.get_points().mean(axis=0);r=pre.canvas.devicePixelRatioF()
    QTest.mouseClick(pre.canvas,QtCore.Qt.LeftButton,pos=QtCore.QPoint(round(px/r),round(pre.canvas.height()-py/r)));settle(app)
    assert pre.fit_list.currentRow()==1 and pre.interval_editor.active==('fit',1)
    assert pre.fit_list.item(1).text().startswith('2.')
    pre.region.setFocus();QTest.keyClick(pre.region,QtCore.Qt.Key_Delete)
    assert len(pre.channel().fit_regions)==2
    pre.canvas.setFocus();QTest.keyClick(pre.canvas,QtCore.Qt.Key_Delete);settle(app)
    assert pre.channel().fit_regions==[[5.,8.]] and pre.fit_list.item(0).text().startswith('1.')
    pre.fit_list.setCurrentRow(0);pre.fit_list.setFocus();QTest.keyClick(pre.fit_list,QtCore.Qt.Key_Delete);settle(app)
    assert pre.channel().fit_regions==[] and not errors


@pytest.mark.parametrize('choice,expected',[
    ('replace',[[5.,8.],[13.,21.]]),('merge',[[5.,8.],[12.,24.]]),
    (None,[[5.,8.],[12.,15.],[20.,24.]])])
def test_fit_overlap_replace_merge_cancel(view,app,monkeypatch,choice,expected):
    _,pre,_,errors=view;prepare(pre,app,2)
    pre.channel().fit_regions=[[5.,8.],[12.,15.],[20.,24.]];pre.fill_fit_list()
    calls=[]
    monkeypatch.setattr(pre,'choose_interval_overlap',lambda:(calls.append(True),choice)[1])
    pre.selected_span(13.,21.,target='fit')
    assert pre.channel().fit_regions==expected and len(calls)==1 and not errors


@pytest.mark.parametrize('target',['offset','baseline'])
@pytest.mark.parametrize('choice,expected',[('replace',[12.,16.]),('merge',[10.,16.]),(None,[10.,14.])])
def test_mean_interval_overlap_is_confirmed(view,app,monkeypatch,target,choice,expected):
    from fiberstudio.pretreat import Level
    _,pre,_,errors=view;prepare(pre,app,0 if target=='offset' else 1)
    setattr(pre.channel(),target,Level('mean',100.,[10.,14.]))
    calls=[];monkeypatch.setattr(pre,'choose_interval_overlap',lambda:(calls.append(True),choice)[1])
    pre.selected_span(12.,16.,target=target)
    assert getattr(pre.channel(),target).window==expected and len(calls)==1 and not errors


def test_overlap_dialog_has_replace_merge_and_cancel(view,app,monkeypatch):
    _,pre,_,_=view
    def execute(dialog):
        buttons=dialog.findChild(W.QDialogButtonBox)
        assert len(buttons.buttons())==3
        assert any(button.isDefault() and buttons.buttonRole(button)==W.QDialogButtonBox.RejectRole for button in buttons.buttons())
        return 0
    monkeypatch.setattr(W.QDialog,'exec_',execute)
    assert pre.choose_interval_overlap() is None
