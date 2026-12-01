import pytest
from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle

@pytest.mark.parametrize('lang',['zh','en'])
def test_region_time_controls_remain_in_form_after_switch_resize(view,app,lang):
    window,pre,_,errors=view
    window.language.setCurrentIndex(window.language.findData(lang));pre.tabs.setCurrentWidget(pre.research)
    panel=pre.research
    for width in (1280,960,1440):
        window.resize(width,850)
        for tab in (3,2,1,0,3):panel.tabs.setCurrentIndex(tab);settle(app)
        common=panel.common_controls;form=panel.correlation_form
        assert form.indexOf(common)>=0
        metric=panel.correlation_metric
        assert common.parentWidget() is metric.parentWidget()
        assert common.geometry().top()>metric.geometry().bottom()
        assert not common.geometry().intersects(panel.correlation_choices.geometry())
        assert not isinstance(common.parentWidget(),W.QScrollArea)
        for control in (panel.start,panel.end):
            point=control.mapTo(common.parentWidget(),control.rect().center())
            hit=common.parentWidget().childAt(point)
            assert hit is control or control.isAncestorOf(hit)
    assert not errors
