from PyQt5 import QtCore,QtWidgets as W
import pytest
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result
from fiberstudio.display import WrappingLabel

@pytest.mark.parametrize('lang,font',[('en',12),('zh',12),('en',16),('zh',16)])
def test_plot_time_controls_top_right_and_centered(view,app,lang,font):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData(lang));window.apply_fonts(font,10)
    window.set_project_mode('files');window.analysis_done(aligned_result(pre));settle(app)
    for key in ('raw_tab','mean_tab','heat_tab'):
        window.tabs.setCurrentWidget(window.pages[key]);settle(app);control=window.plot_time_controls[key]
        assert control.isVisible()
        assert abs(control.label.geometry().center().y()-control.combo.geometry().center().y())<=1
        assert abs(control.label.height()-control.combo.height())<=2
        assert control.combo.width()<120
        assert not window.result_settings_widget.isAncestorOf(control)
        right=control.mapTo(window.pages[key],control.rect().topRight()).x()
        assert abs(right-window.pages[key].width())<16
    window.plot_time_controls['heat_tab'].combo.setCurrentText('min');assert window.display_unit.currentText()==window.raw_display_unit.currentText()=='min'
    assert not errors


def test_aligned_source_controls_vertical_centers(view,app):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData('en'));window.set_project_mode('files');window.analysis_done(aligned_result(pre))
    aligned=window.aligned_workspace;window.tabs.setCurrentWidget(aligned);settle(app)
    info=aligned.info;row=info.parentWidget();checks=[aligned.individual,aligned.mean]
    for box in checks:
        if abs(box.y()-info.y())<max(box.height(),info.height()):assert abs(box.geometry().center().y()-info.geometry().center().y())<=1
    assert not errors


def test_label_can_return_to_unwrapped_after_empty_initialization(app):
    label=WrappingLabel();label.setWordWrap(True);label.setWordWrap(False);label.setText('Keep one in every N points');label.show();settle(app)
    assert label.height()>=label.fontMetrics().height();label.close();label.deleteLater()
