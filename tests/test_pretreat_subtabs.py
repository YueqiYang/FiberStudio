import copy
import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle


@pytest.mark.parametrize('lang,font,width',[('zh',12,420),('en',12,310),('zh',16,310),('en',16,420)])
def test_shared_channel_fields_and_fixed_tab_and_action_rows(view,app,lang,font,width):
    w,pre,_,errors=view
    w.language.setCurrentIndex(w.language.findData(lang));w.apply_fonts(font,10)
    w.resize(1400,950);pre.file_panel.set_expanded(False);pre.side_tabs.setCurrentIndex(2)
    pre.splitter.setSizes([width,1400-width]);settle(app)
    original=pre.channel().name;pre.region.setText('shared region')
    for i in range(3):
        pre.channel_tabs.setCurrentIndex(i);settle(app)
        area=pre.channel_scrolls[i];page=pre.channel_stack.currentWidget()
        assert area.isVisible() and area.height()>50
        assert pre.channel().name==original and pre.region.text()=='shared region'
        anchors=[widget.mapTo(pre.channel_page,QtCore.QPoint()) for widget in (pre.channel_tabs,pre.edit_channel,pre.region)]
        area.verticalScrollBar().setValue(area.verticalScrollBar().maximum());settle(app)
        assert anchors==[widget.mapTo(pre.channel_page,QtCore.QPoint()) for widget in (pre.channel_tabs,pre.edit_channel,pre.region)]
        buttons=[page.layout().itemAt(j).widget() for j in (1,2)]
        assert area.geometry().bottom()<buttons[0].y()
        for button in buttons:
            assert page.rect().contains(button.geometry())
            assert button.height()>=button.heightForWidth(button.width())
        assert area.horizontalScrollBar().maximum()==0
    assert pre.levels_button.parentWidget() is pre.channel_stack.widget(0)
    assert pre.run_button.parentWidget() is pre.channel_stack.widget(1)
    assert pre.motion_button.parentWidget() is pre.channel_stack.widget(2)
    assert pre.normalize_button.parentWidget() is pre.side_tabs.widget(3)
    assert pre.export_button.parentWidget() is pre.side_tabs.widget(4)
    assert not errors


def test_all_processing_cancel_buttons_remain_enabled_during_work(view,app,monkeypatch):
    _,pre,_,errors=view
    from fiberstudio.pretreat_ui import PretreatWorker
    monkeypatch.setattr(PretreatWorker,'start',lambda self:None)
    r=pre.record();pre.start_worker([(pre.current,r['base_result'],copy.deepcopy(r['config']),r['details'])])
    try:
        assert pre.side_tabs.isEnabled() and pre.channel_tabs.isEnabled()
        assert all(button.isEnabled() for button in pre.cancel_buttons)
        assert not pre.offset_levels_button.isEnabled() and not pre.normalize_button.isEnabled()
        assert not pre.channel_form.isEnabled()
    finally:pre.finished([],[])
    assert all(not button.isEnabled() for button in pre.cancel_buttons)
    assert pre.offset_levels_button.isEnabled()
    assert not errors
