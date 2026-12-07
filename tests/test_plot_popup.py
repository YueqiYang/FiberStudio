from PyQt5 import QtCore,QtWidgets as W
from PyQt5.QtTest import QTest
import pytest
from test_multi_preview import view,app,settle


@pytest.fixture(autouse=True)
def popup_errors_fail_instead_of_blocking(monkeypatch):
    def fail(parent,title,message):raise AssertionError(message)
    monkeypatch.setattr(W.QMessageBox,'warning',fail)


def test_single_axis_popup_shared_x_cursor_and_local_style(view,app):
    window,pre,panel,errors=view;settle(app)
    axes=list(panel.figure.axes);first,second=axes[:2];original_color=second.lines[0].get_color();original_y=second.get_ylim()
    cursors=panel.canvas.cursors;cursors.state()['v']['1']={'value':10.};cursors.render();settle(app)
    cursors.state()['h']['2']={'value':.01,'axis':cursors.axis_key(1)};cursors.render();settle(app)
    popup=panel.canvas.plot_popup;dialog=popup.open(first);settle(app)
    assert dialog is not None and len([ax for ax in dialog.figure.axes if ax.axison])==1
    assert not first.get_visible() and second.get_visible()
    assert len(dialog.canvas.cursors.artists)>0
    assert any(item['direction']=='h' and item['ax'] is second for item in cursors.artists)
    dialog.axis.lines[0].set_color('#aa2244');dialog.axis.set_title('Edited trace');dialog.axis.set_xlim(5,20);dialog.axis.set_ylim(-.05,.1)
    dialog.canvas.cursors.state()['v']['1']['value']=17.
    assert first.get_xlim()!=(5,20)
    dialog.showMaximized();settle(app);dialog.close();settle(app)
    assert first.get_visible() and first.get_title()=='Edited trace'
    assert first.lines[0].get_color()=='#aa2244' and second.lines[0].get_color()==original_color
    assert first.get_xlim()==(5,20) and second.get_xlim()==(5,20)
    assert second.get_ylim()==original_y and cursors.state()['v']['1']['value']==17.
    assert len(panel.figure.axes)==len(axes) and not errors


def test_context_click_selects_subplot_and_drag_does_not_open(view,app,monkeypatch):
    _,_,panel,_=view;settle(app);popup=panel.canvas.plot_popup;calls=[]
    monkeypatch.setattr(popup,'show_menu',lambda point:calls.append(popup.selected))
    ax=panel.figure.axes[1];ratio=panel.canvas.devicePixelRatioF()
    point=QtCore.QPoint(round((ax.bbox.x0+ax.bbox.x1)/2/ratio),round(panel.canvas.height()-(ax.bbox.y0+ax.bbox.y1)/2/ratio))
    QTest.mouseClick(panel.canvas,QtCore.Qt.RightButton,pos=point);settle(app)
    assert calls==[ax]
    QTest.mousePress(panel.canvas,QtCore.Qt.RightButton,pos=point);QTest.mouseMove(panel.canvas,point+QtCore.QPoint(30,0));QTest.mouseRelease(panel.canvas,QtCore.Qt.RightButton,pos=point+QtCore.QPoint(30,0));settle(app)
    assert calls==[ax]


def test_heatmap_popup_keeps_palette_and_export(view,app):
    window,pre,_,_=view
    from test_aligned_analysis import aligned_result
    window.mode.setCurrentIndex(window.mode.findData('files'));window.analysis_done(aligned_result(pre));window.tabs.setCurrentWidget(window.pages['heat_tab']);settle(app)
    axis=next(ax for ax in window.heat_fig.axes if ax.images);dialog=window.heat_canvas.plot_popup.open(axis);settle(app)
    assert dialog is not None and dialog.palette is not None
    assert dialog.export_menu and dialog.csv_tables()
    exported=next(iter(dialog.csv_tables().values()));expected=window.heat_csv_tables()[axis._channel_key]
    assert exported.index.equals(expected.index) and exported.columns.equals(expected.columns)
    dialog.auto_color.setChecked(False);dialog.palette.setCurrentIndex(dialog.palette.findData('viridis'));dialog.minimum.setValue(-.2);dialog.maximum.setValue(.5)
    dialog.close();settle(app)
    assert axis.images[0].get_cmap().name=='viridis' and axis.images[0].get_clim()==(-.2,.5)
    assert window.palette.currentData()=='viridis' and not window.auto_color.isChecked()


def test_owner_close_returns_popup(view,app):
    window,_,panel,_=view;popup=panel.canvas.plot_popup;axis=panel.figure.axes[0];dialog=popup.open(axis);settle(app)
    window._restarting=True;window.close();settle(app)
    assert not popup.windows and axis.get_visible()


def test_two_subplot_windows_and_source_refresh(view,app):
    _,_,panel,_=view;popup=panel.canvas.plot_popup;first,second=panel.figure.axes[:2]
    one=popup.open(first);two=popup.open(second);settle(app)
    assert len(popup.windows)==2 and len(one.figure.axes)==1 and len(two.figure.axes)==1
    one.axis.set_xlim(8,24);one.canvas.cursors.state()['v']['1']={'value':13.}
    one.close();settle(app)
    assert two.axis.get_xlim()==(8,24) and two.canvas.cursors.state()['v']['1']['value']==13.
    one=popup.open(first);settle(app)
    panel.refresh(True);settle(app);panel.canvas.draw();settle(app)
    assert one.original in panel.figure.axes and not one.original.get_visible()
    two.close();one.close();settle(app)
    assert not popup.windows and all(ax.get_visible() for ax in panel.figure.axes)


def test_placeholder_context_menu_restores_and_syncs_unit(view,app):
    _,_,panel,_=view;popup=panel.canvas.plot_popup;axis=panel.figure.axes[0];dialog=popup.open(axis);settle(app)
    dialog.unit_combo.setCurrentText('min');dialog.axis.set_xlim(10,30)
    box=dialog.placeholder.bbox;ratio=panel.canvas.devicePixelRatioF()
    point=QtCore.QPoint(round((box.x0+box.x1)/2/ratio),round(panel.canvas.height()-(box.y0+box.y1)/2/ratio))
    popup.selected=popup.pointer(point).inaxes
    assert popup.selected is axis
    menu=W.QMenu();action=popup.add_action(menu)
    assert '恢复' in action.text() or 'Restore' in action.text()
    action.trigger();settle(app)
    assert not popup.windows and axis.get_visible() and axis.get_xlim()==(10,30)
    assert panel.unit.currentText()=='min' and panel.canvas.cursors.unit=='min'
