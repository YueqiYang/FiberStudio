import time
import numpy as np
from PyQt5 import QtCore,QtGui,QtWidgets as W
from test_multi_preview import view,app,settle


def test_three_panel_overview_parameter_order_and_pair_identity(view,app,tmp_path):
    _,pre,_,errors=view;pre.record()['config'].channels[1].region='ch2'
    pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);p.start.setValue(2);p.end.setValue(25);p.lag.setValue(2);settle(app)
    assert p.channel_area.isHidden() and not p.correlation_choices.isHidden()
    assert p.correlation_form.getWidgetPosition(p.common_controls)[0]==3
    assert p.correlation_layout.indexOf(p.correlation_run)>p.correlation_layout.indexOf(p.correlation_form)
    assert p.result_area.parentWidget() is p.analysis_pages[3]
    left=p.overview.overlay_figure.axes[0]
    assert len(left.lines)==3 and len({line.get_color() for line in left.lines})==3
    assert left.get_xlim()==(2,25)
    p.regions();deadline=time.monotonic()+15
    while p.worker and p.worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    settle(app);assert not errors
    matrix=p.overview.matrix_figure.axes[0].images[0].get_array()
    assert matrix.shape==(3,3);np.testing.assert_allclose(matrix,matrix.T)
    assert 'A:' in p.pair_identity.text() and 'B:' in p.pair_identity.text()
    p.tabs.setCurrentIndex(1);settle(app)
    assert p.result_area.parentWidget() is p.panel_splitter
    p.tabs.setCurrentIndex(3);settle(app)
    assert p.result_area.parentWidget() is p.analysis_pages[3] and not p._correlation_stale
    p.overview.overlay_canvas.grab().save(str(tmp_path/'overlay.png'))
    p.start.setValue(4);settle(app)
    assert p.overview.overlay_figure.axes[0].get_xlim()==(4,25) and p._correlation_stale
    assert not p.overview.matrix_figure.axes[0].images


def test_axis_wheel_consumes_zoom_without_scrolling_page(view,app):
    _,pre,_,_=view;pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);settle(app)
    canvas=p.overview.overlay_canvas;canvas.draw();ax=canvas.figure.axes[0];old=ax.get_xlim()
    ratio=canvas.devicePixelRatioF();x=(ax.bbox.x0+ax.bbox.width*.4)/ratio;y=canvas.height()-(ax.bbox.y0-5)/ratio
    pos=QtCore.QPointF(x,y);event=QtGui.QWheelEvent(pos,pos,QtCore.QPoint(),QtCore.QPoint(0,120),QtCore.Qt.NoButton,QtCore.Qt.NoModifier,QtCore.Qt.ScrollUpdate,False)
    scrollbar=p.workspace_scroll.verticalScrollBar();scrollbar.setValue(scrollbar.maximum()//2);before=scrollbar.value()
    W.QApplication.sendEvent(canvas,event);settle(app)
    assert event.isAccepted() and np.ptp(ax.get_xlim())<np.ptp(old)
    assert scrollbar.value()==before

def test_region_native_save_icons_and_table_only_actions(view,app):
    from PyQt5 import QtCore,QtWidgets as W
    window,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);panel=pre.research
    panel.tabs.setCurrentIndex(3);settle(app)
    for toolbar in (panel.overview.overlay_toolbar,panel.overview.matrix_toolbar,panel.lag_toolbar_strip):
        button=toolbar.widgetForAction(toolbar._actions['save_figure'])
        assert button is not None and button.isVisible()
        toolbar.scroll.horizontalScrollBar().setValue(toolbar.scroll.horizontalScrollBar().maximum());settle(app)
        assert toolbar.scroll.viewport().rect().contains(QtCore.QRect(button.mapTo(toolbar.scroll.viewport(),QtCore.QPoint()),button.size()))
    csv=next(b for b in panel.table_page.findChildren(W.QPushButton) if 'CSV' in b.text())
    panel.result_tabs.setCurrentWidget(panel.preview_page);settle(app);assert not csv.isVisible()
    panel.result_tabs.setCurrentWidget(panel.table_page);settle(app);assert csv.isVisible()
    assert not errors


def test_region_toolbar_pinned_buttons_and_nonoverlapping_scroll_arrows(view,app):
    window,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);panel=pre.research;panel.tabs.setCurrentIndex(3);settle(app)
    for strip in (panel.overview.overlay_toolbar,panel.overview.matrix_toolbar,panel.lag_toolbar_strip):
        for width in (strip.minimumWidth(),260,400):
            strip.setFixedWidth(width);settle(app);strip.sync_height();settle(app)
            original={key:strip.widgetForAction(strip._actions[key]).mapTo(strip,QtCore.QPoint()) for key in ('home','back','forward')}
            height=strip.height()
            for arrow in (strip.left,strip.right):
                if arrow.isVisible():
                    assert strip.rect().contains(arrow.geometry())
                    assert not arrow.geometry().intersects(strip.scroll.geometry())
                    assert not arrow.geometry().intersects(strip.pinned.geometry())
            strip.scroll.horizontalScrollBar().setValue(strip.scroll.horizontalScrollBar().maximum());settle(app)
            for key,point in original.items():assert strip.widgetForAction(strip._actions[key]).mapTo(strip,QtCore.QPoint())==point
            save=strip.widgetForAction(strip._actions['save_figure'])
            rectangle=QtCore.QRect(save.mapTo(strip.scroll.viewport(),QtCore.QPoint()),save.size())
            assert strip.scroll.viewport().rect().contains(rectangle)
            strip.scroll.horizontalScrollBar().setValue(0);settle(app)
            assert strip.height()==height
            assert all(b.iconSize()==QtCore.QSize(17,17) for b in strip.buttons.values())
    assert not errors

def test_plot_visibility_expands_remaining_panels_and_restores(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);settle(app)
    o=p.overview
    assert all(c.isChecked() for c in o.plot_checks)
    row=o.display_header.layout()
    assert abs(row.itemAt(0).widget().width()-row.itemAt(1).widget().width())<=2
    o.plot_checks[1].setChecked(False);o.plot_checks[2].setChecked(False);settle(app)
    assert not o.plot_panels[0].isHidden() and all(x.isHidden() for x in o.plot_panels[1:])
    assert o.splitter.sizes()[0]>=o.splitter.width()-12
    state=o.snapshot();o.restore({});settle(app)
    assert all(c.isChecked() for c in o.plot_checks)
    o.restore(state);settle(app);assert [c.isChecked() for c in o.plot_checks]==[True,False,False]
    o.plot_checks[0].setChecked(False);settle(app);assert all(x.isHidden() for x in o.plot_panels)
    o.plot_checks[2].setChecked(True);settle(app);assert o.splitter.sizes()[2]>=o.splitter.width()-12
    assert not errors


def test_region_preview_has_no_nested_scroll_and_can_shrink(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);settle(app)
    for canvas in (p.canvas,p.overview.overlay_canvas,p.overview.matrix_canvas):
        parent=canvas.parentWidget()
        while parent is not p.output_container:
            assert parent is not None and not isinstance(parent,W.QScrollArea)
            parent=parent.parentWidget()
    assert p.output_container.parentWidget() is p.content_splitter
    for canvas in (p.canvas,p.overview.overlay_canvas,p.overview.matrix_canvas):assert canvas.minimumHeight()==180
    p.tabs.setCurrentIndex(1);settle(app);assert p.canvas.minimumHeight()==240
    p.tabs.setCurrentIndex(3);settle(app);assert p.canvas.minimumHeight()==180
    assert not errors
