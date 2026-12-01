import numpy as np
from PyQt5 import QtCore,QtWidgets as W
from PyQt5.QtTest import QTest
from test_multi_preview import view,app,settle


def test_region_plots_have_focused_back_forward_zoom_and_copy(view,app):
    w,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);settle(app)
    p.result_tabs.setCurrentWidget(p.preview_page)
    for target in p.region_shortcut_targets:
        # Create representative axes even before correlations are calculated.
        figure=target.canvas.figure;figure.clear();ax=figure.add_subplot(111);ax.plot([0,10],[0,1]);target.canvas.draw();settle(app)
        point=QtCore.QPoint(round(target.canvas.width()*.6),round(target.canvas.height()*.5))
        QTest.mouseClick(target.canvas,QtCore.Qt.LeftButton,pos=point);settle(app)
        assert w.active_cursor_manager() is target and w.cursor_shortcuts['Ctrl+Z'].isEnabled()
        assert not w.cursor_shortcuts['Ctrl+1'].isEnabled()
        before=ax.get_xlim();target.toolbar.push_current();ax.set_xlim(2,4);target.toolbar.push_current();target.canvas.draw()
        QTest.keyClick(target.canvas,QtCore.Qt.Key_Z,QtCore.Qt.ControlModifier);settle(app);np.testing.assert_allclose(ax.get_xlim(),before)
        QTest.keyClick(target.canvas,QtCore.Qt.Key_Z,QtCore.Qt.ControlModifier|QtCore.Qt.ShiftModifier);settle(app);np.testing.assert_allclose(ax.get_xlim(),[2,4])
        QTest.keyClick(target.canvas,QtCore.Qt.Key_E,QtCore.Qt.ControlModifier);settle(app);assert np.ptp(ax.get_xlim())>2
        QTest.keyClick(target.canvas,QtCore.Qt.Key_C,QtCore.Qt.ControlModifier);settle(app);assert not W.QApplication.clipboard().pixmap().isNull()
    p.start.setFocus();settle(app);assert not w.cursor_shortcuts['Ctrl+Z'].isEnabled()
    assert not errors

def test_aligned_region_plots_route_shortcuts_to_focused_plot(view,app):
    from test_aligned_analysis import aligned_result
    w,pre,_,errors=view;w.set_project_mode('trials');w.analysis_done(aligned_result(pre));w.tabs.setCurrentWidget(w.aligned_workspace)
    p=w.aligned_workspace.research;p.tabs.setCurrentIndex(3);settle(app)
    target=p.region_shortcut_targets[0];target.canvas.setFocus();settle(app)
    assert w.active_cursor_manager() is target and w.cursor_shortcuts['Ctrl+Z'].isEnabled()
    p.overview.plot_checks[0].setChecked(False);settle(app)
    assert w.active_cursor_manager() is not target
    assert not errors
