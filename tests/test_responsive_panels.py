import os
from pathlib import Path
import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result


def capture(window,name):
    folder=os.environ.get('FIBER_LAYOUT_ARTIFACT_DIR')
    if folder:
        target=Path(folder);target.mkdir(parents=True,exist_ok=True);window.grab().save(str(target/(name+'.png')))


@pytest.mark.parametrize('lang',['zh','en'])
def test_sidebar_forms_reflow_and_tabs_stay_frozen(view,app,lang):
    window,pre,_,errors=view
    window.language.setCurrentIndex(window.language.findData(lang))
    window.mode.setCurrentIndex(window.mode.findData('files'));window.main_splitter.setSizes([280,950])
    for index in range(3):
        window.side_tabs.setCurrentIndex(index);settle(app)
        area=window.side_tabs.widget(index)
        assert area.horizontalScrollBar().maximum()==0,(lang,index,area.widget().width(),area.viewport().width())
        bar_position=window.side_tabs.tabBar().mapTo(window.side_tabs,QtCore.QPoint())
        area.verticalScrollBar().setValue(area.verticalScrollBar().maximum());settle(app)
        assert window.side_tabs.tabBar().mapTo(window.side_tabs,QtCore.QPoint())==bar_position
        capture(window,f'{lang}-main-sidebar-{index}')
    window.mode.setCurrentIndex(window.mode.findData('pretreat'));pre.splitter.setSizes([320,900])
    for index in range(pre.side_tabs.count()):
        pre.side_tabs.setCurrentIndex(index);settle(app);area=pre.side_tabs.widget(index)
        areas=pre.channel_scrolls if area is pre.channel_page else [area] if isinstance(area,W.QScrollArea) else area.findChildren(W.QScrollArea)
        for scroll_index,area in enumerate(areas):
            if pre.side_tabs.widget(index) is pre.channel_page:pre.channel_tabs.setCurrentIndex(scroll_index);settle(app)
            assert area.horizontalScrollBar().maximum()==0,(lang,index,area.widget().width(),area.viewport().width())
        if index==1:
            for button in (pre.add_event_button,pre.delete_event_button,pre.copy_event_button):
                assert button.height()>=button.heightForWidth(button.width())
        capture(window,f'{lang}-pretreat-sidebar-{index}')
    assert not errors,errors


@pytest.mark.parametrize('lang',['zh','en'])
@pytest.mark.filterwarnings("error:constrained_layout not applied")
def test_aligned_selection_collapses_and_controls_have_room(view,app,lang):
    window,pre,_,errors=view;result=aligned_result(pre)
    window.language.setCurrentIndex(window.language.findData(lang))
    window.mode.setCurrentIndex(window.mode.findData('files'));window.analysis_done(result)
    panel=window.aligned_workspace;window.tabs.setCurrentWidget(panel);settle(app)
    before=panel.research.mapTo(panel.scroll.widget(),QtCore.QPoint()).y()
    panel.selection_panel.set_expanded(False);settle(app)
    assert panel.research.mapTo(panel.scroll.widget(),QtCore.QPoint()).y()<before
    assert not panel.files.isVisible()
    for mode in range(4):
        panel.research.tabs.setCurrentIndex(mode);settle(app)
        if mode==2:
            kinetic=panel.research.kinetic
            assert kinetic.parameter_tabs.count()==4 and kinetic.canvas.height()>=250
            kinetic.splitter.setSizes([280,800]);settle(app)
            for index in range(4):
                kinetic.parameter_tabs.setCurrentIndex(index);settle(app)
                assert kinetic.parameter_tabs.widget(0).widget().isAncestorOf(kinetic.channels)
                assert kinetic.channels.isVisible()==(index==0)
                assert kinetic.windows.isVisible()==(index in (1,2,3))
                area=kinetic.parameter_tabs.widget(index)
                assert area.horizontalScrollBar().maximum()==0,(lang,index,area.widget().width(),area.viewport().width())
                assert kinetic.left_scroll.horizontalScrollBar().maximum()==0
                capture(window,f'{lang}-kinetic-controls-{index}')
        elif mode==3:assert panel.research.canvas.height()>=240
        elif mode==1:assert panel.research.tabs.height()>=240
        capture(window,f'{lang}-aligned-mode-{mode}')
    state=panel.snapshot();panel.restore(state);assert not panel.selection_panel.toggle.isChecked()
    assert not errors,errors


@pytest.mark.parametrize('lang',['zh','en'])
def test_three_heatmaps_stack_with_usable_plot_area(view,app,lang):
    window,pre,_,errors=view;result=aligned_result(pre)
    window.language.setCurrentIndex(window.language.findData(lang))
    window.mode.setCurrentIndex(window.mode.findData('files'))
    window._result_selection=list(result.channels)[:3];window.analysis_done(result)
    window.tabs.setCurrentWidget(window.pages['heat_tab']);settle(app);window.heat_canvas.draw();settle(app)
    axes=[ax for ax in window.heat_fig.axes if hasattr(ax,'_channel_key')]
    assert len(axes)==3
    assert all(ax.bbox.width>window.heat_fig.bbox.width*.5 and ax.bbox.height>65 for ax in axes)
    assert all(axes[i].bbox.y0>axes[i+1].bbox.y1 for i in range(2))
    assert window.heat_plot_scroll.verticalScrollBar().maximum()>0
    capture(window,f'{lang}-three-heatmaps')
    assert not errors,errors


def test_compact_header_uses_transparent_logo_at_native_pixel_ratio(view,app):
    window,_,_,_=view;settle(app)
    assert window.header_strip.height()<55
    title=window.brand_label.mapTo(window,QtCore.QPoint());tag=window.tagline_label.mapTo(window,QtCore.QPoint())
    assert tag.x()>=title.x()+window.brand_label.width() and tag.y()>=title.y()
    pixmap=window.header_logo.pixmap()
    assert pixmap.devicePixelRatioF()==pytest.approx(window.devicePixelRatioF())
    assert pixmap.toImage().pixelColor(0,0).alpha()==0
    assert window.windowIcon().pixmap(32,32).toImage().pixelColor(0,0).alpha()==0


@pytest.mark.parametrize('lang',['zh','en'])
def test_curve_processing_controls_scroll_without_clipping(view,app,lang):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData(lang))
    window.apply_fonts(16,12);pre.tabs.setCurrentWidget(pre.curves);settle(app)
    panel=pre.curves;scroll=panel.scroll
    assert scroll.horizontalScrollBar().maximum()==0
    for widget in (panel.stride_label,panel.bad,panel.apply):
        scroll.verticalScrollBar().setValue(widget.mapTo(scroll.widget(),QtCore.QPoint()).y()-10);settle(app)
        rect=QtCore.QRect(widget.mapTo(scroll.viewport(),QtCore.QPoint()),widget.size())
        assert scroll.viewport().rect().contains(rect),(lang,widget,rect,scroll.viewport().rect())
    assert not panel.stride_label.wordWrap()
    assert panel.bad.height()>=panel.bad.fontMetrics().lineSpacing()*3
    capture(window,f'{lang}-curve-processing')
    assert not errors,errors
