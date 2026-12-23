import copy
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app

def test_analysis_navigation_and_metadata_restore(view):
    window,pre,_,errors=view;rp=pre.research
    assert [pre.tabs.tabText(i) for i in range(pre.tabs.count())]==['数据预览','分通道预处理','多通道预览','曲线加工','分析与统计','质量检查','瞬变检测','频谱分析','视频与信号','行为联合分析','处理记录']
    assert [rp.tabs.tabText(i) for i in range(rp.tabs.count())]==['区间统计','条件比较','动力学分析','多脑区关系']
    assert rp.tabs.widget(0) is pre.statistics
    assert rp.meta.parentWidget() is rp.metadata_page
    rp.refresh();rp.meta.item(0,1).setText('animal-7');rp.meta.item(0,3).setText('treated')
    snapshot=rp.snapshot();rp.meta.item(0,1).setText('wrong');rp.restore(snapshot)
    assert rp.metadata()[0]['animal']=='animal-7' and rp.metadata()[0]['condition']=='treated'
    before=pre.record()['result'];rp.meta.item(0,2).setText('day-2');assert pre.record()['result'] is before
    pre.statistics.time_mode.setCurrentIndex(pre.statistics.time_mode.findData('absolute'))
    pre.arm_selection('statistics');pre.selected_span(10,20)
    assert pre.tabs.currentWidget() is rp and rp.tabs.currentIndex()==0
    assert rp.channels.isHidden() and rp.common_controls.isHidden()
    rp.tabs.setCurrentIndex(1);assert rp.channels.isHidden()
    rp.tabs.setCurrentIndex(3);assert not rp.correlation_choices.isHidden() and rp.channels.isHidden()
    assert not errors

def test_events_show_offsets_without_analysis_button(view,app):
    _,pre,_,errors=view
    from fiberstudio.rwd_events import RwdEvents
    import fiberstudio.pretreat_ui as ui
    import numpy as np
    from unittest.mock import patch
    t=np.array([0.,1.,2.,3.]);events=RwdEvents([0,1,0,0],[dict(row=1,end_row=3,code=1,label='male',instance='1')])
    with patch.object(ui,'arrays',return_value=(t,events)):pre.refresh_event_table()
    assert pre.event_table.columnCount()==8 and pre.event_table.rowCount()==1
    assert pre.event_table.horizontalHeaderItem(7).text()=='备注'
    assert pre.event_table.item(0,5).text()=='3.000000' and pre.event_table.item(0,6).text()=='2.000000'
    pre.copy_event_table();assert '2.000000' in W.QApplication.clipboard().text()
    assert pre.statistics.min_duration.parentWidget() is pre.batch_settings
    assert pre.statistics.reject_overlap.parentWidget() is pre.batch_settings
    assert not errors


def test_language_roundtrip_and_resizable_analysis(view,app):
    window,pre,_,errors=view;rp=pre.research
    pre.tabs.setCurrentWidget(rp);rp.tabs.setCurrentIndex(1)
    for lang in ['en','zh','en']:
        window.language.setCurrentIndex(window.language.findData(lang));app.processEvents()
        assert pre.file_panel.toggle.text().startswith('Experiment / files' if lang=='en' else '实验与文件')
        assert window.file_panel.toggle.text().startswith('Experiment / files' if lang=='en' else '实验与文件')
        assert pre.reference.itemText(0)==('None' if lang=='en' else '无')
        assert pre.event_col.itemText(0)==('None' if lang=='en' else '无')
        assert pre.statistics.alignment.itemText(0)==('Onset' if lang=='en' else '开始点')
        assert rp.measure.currentData()=='mean'
        assert rp.measure.currentText()==('Mean' if lang=='en' else '均值')
    assert rp.tabs.maximumHeight()>220
    before=rp.panel_splitter.sizes();rp.panel_splitter.setSizes([200,600]);app.processEvents()
    assert rp.panel_splitter.sizes()!=before
    assert rp.result.currentText()=='No results yet; calculate first' and not rp.result.isEnabled()
    assert not errors
