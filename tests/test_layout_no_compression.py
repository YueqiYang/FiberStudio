import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle,await_work
from test_aligned_analysis import aligned_result


@pytest.mark.parametrize('lang,font',[('zh',12),('en',12),('zh',16),('en',16)])
def test_file_actions_and_result_rows_never_compress(view,app,lang,font):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData(lang));window.apply_fonts(font,10)
    window.set_project_mode('trials');window.file_panel.set_expanded(True);window.main_splitter.setSizes([270,950]);settle(app)
    strip=window.file_action_strip;strip.sync_height();settle(app)
    for batch in (False,True):
        window.trial_batch.setChecked(batch);settle(app)
        assert window.analysis_select_all.isHidden()!=batch
        for button in strip.findChildren(W.QPushButton):
            if button is window.analysis_select_all and not batch:continue
            assert strip.rect().contains(QtCore.QRect(button.mapTo(strip,QtCore.QPoint()),button.size()))
            assert button.height()>=button.heightForWidth(button.width())
    window.analysis_done(aligned_result(pre));settle(app)
    assert window.result_choices_widget.parentWidget() is window.view_controls
    assert window.result_settings_widget.y()>=window.result_choices_widget.geometry().bottom()
    for controls in (window.result_choices_widget,window.result_settings_widget):
        for i in range(controls.layout().count()):
            widget=controls.layout().itemAt(i).widget()
            if not widget.isHidden():assert controls.rect().contains(widget.geometry()),(lang,font,widget.geometry(),controls.rect())
    assert not errors


def test_aligned_statistics_single_time_basis_and_mean_entry(view,app):
    window,pre,_,errors=view;window.set_project_mode('trials');window.analysis_done(aligned_result(pre));panel=window.aligned_workspace
    window.tabs.setCurrentWidget(panel);stats=panel.statistics
    assert stats.time_mode.isHidden() and stats.codes.isHidden() and stats.event.isHidden()
    stats.source_individual.setChecked(False);stats.source_mean.setChecked(True);settle(app)
    assert panel.records and all(r.get('descriptive_only') for r in panel.records)
    stats.windows.item(0,1).setText('0');stats.windows.item(0,2).setText('2');stats.calculate();await_work(panel,app)
    assert not stats.frame.empty and stats.options()['time_mode']=='absolute' and not errors


def test_kinetic_header_has_no_overlay_blocking_clicks(view,app):
    _,pre,_,_=view;pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(2);k=pre.research.kinetic;settle(app)
    controls=k.controls.parentWidget()
    for widget in (k.record_combo,k.metric):
        point=widget.mapTo(controls,widget.rect().center());target=controls.childAt(point)
        assert target is widget or widget.isAncestorOf(target)
        assert widget.isEnabled()


def test_apply_intervals_caption_fits_painted_button(view,app):
    window,pre,_,_=view;window.language.setCurrentIndex(window.language.findData('en'));window.apply_fonts(16,10)
    pre.side_tabs.setCurrentIndex(2);pre.splitter.setSizes([290,900]);settle(app)
    buttons=[button for button in pre.channel_page.findChildren(W.QPushButton) if 'Apply intervals' in button.text()]
    assert buttons
    for button in buttons:
        for index,area in enumerate(pre.channel_scrolls):
            if area.isAncestorOf(button):pre.channel_tabs.setCurrentIndex(index);area.ensureWidgetVisible(button);settle(app)
        option=W.QStyleOptionButton();button.initStyleOption(option)
        area=button.style().subElementRect(W.QStyle.SE_PushButtonContents,option,button)
        text=button.fontMetrics().boundingRect(QtCore.QRect(0,0,max(1,area.width()),10000),QtCore.Qt.TextWordWrap,button.text())
        assert text.height()<=area.height(),(button.text(),text,area)

@pytest.mark.parametrize('lang,font,width',[('en',12,960),('en',16,960),('zh',16,960)])
def test_aligned_time_basis_caption_not_clipped(view,app,lang,font,width):
    window,pre,_,errors=view
    window.language.setCurrentIndex(window.language.findData(lang));window.apply_fonts(font,10)
    window.set_project_mode('trials');window.analysis_done(aligned_result(pre))
    panel=window.aligned_workspace;window.tabs.setCurrentWidget(panel);panel.research.tabs.setCurrentIndex(0)
    window.resize(width,850);settle(app);stats=panel.statistics
    label=stats.time_basis_label
    needed=label.fontMetrics().boundingRect(QtCore.QRect(0,0,label.contentsRect().width(),10000),QtCore.Qt.TextWordWrap,label.text()).height()
    assert label.height()>=needed,(label.size(),needed,label.text())
    assert stats.options_widget.geometry().top()>label.geometry().bottom()
    for box in (stats.source_individual,stats.source_mean):
        assert stats.sources_widget.rect().contains(box.geometry())
        assert box.height()>=box.heightForWidth(box.width())
    assert not errors

@pytest.mark.parametrize('width,height,font',[(960,650,16),(1280,850,12)])
def test_kinetic_results_never_overlap_status(view,app,width,height,font):
    import pandas as pd
    window,pre,_,errors=view
    window.language.setCurrentIndex(window.language.findData('en'));window.apply_fonts(font,10)
    pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(2);k=pre.research.kinetic
    k.summary=pd.DataFrame([dict(file='Mean_all_134986',signal='CH3-Ratio | processed | zscore',window='Window 1',start_s=0,end_s=100,n=100,analysis='levels')])
    k.render_table();k.status.setText('Kinetic calculation complete; recalculate after parameter edits.')
    window.resize(width,height);settle(app)
    assert k.status.geometry().top()>k.output_splitter.geometry().bottom()
    assert k.status.height()>=k.status.heightForWidth(k.status.width())
    assert not errors
