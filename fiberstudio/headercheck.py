"""Header geometry, narrow form labels, and explicit channel switching."""
from PyQt5 import QtCore,QtWidgets as W


def run_header_check(window,pre,destination,settle):
    old_language=window.lang;old_ui=window.ui_font_size;old_plot=window.plot_font_size
    old_side=pre.side_tabs.currentIndex();old_split=pre.splitter.sizes()
    for language in ('zh','en'):
        window.language.setCurrentIndex(window.language.findData(language));window.apply_fonts(16,old_plot)
        pre.side_tabs.setCurrentIndex(2);pre.channel_tabs.setCurrentIndex(2);pre.splitter.setSizes([300,max(600,pre.width()-300)]);settle()
        title=window.brand_label.mapTo(window,QtCore.QPoint());tag=window.tagline_label.mapTo(window,QtCore.QPoint());logo=window.header_logo.mapTo(window,QtCore.QPoint())
        assert tag.x()>=title.x()+window.brand_label.width() and tag.y()>=title.y()
        assert logo.x()+window.header_logo.width()<=title.x() and 22<=window.header_logo.height()<=48
        assert window.header_logo_source.toImage().hasAlphaChannel()
        assert window.header_logo_source.toImage().pixelColor(0,0).alpha()==0
        for label in (pre.reference_label,pre.weight_label,pre.weight_hint,pre.channel_form.layout().labelForField(pre.region)):
            if label.isHidden():continue
            needed=label.heightForWidth(label.width())
            assert label.height()>=needed,(language,label.text(),label.size(),needed)
        area=pre.channel_scrolls[2];area.ensureWidgetVisible(pre.weight_hint if not pre.weight_hint.isHidden() else pre.reference_label,20,20);settle()
        assert area.horizontalScrollBar().maximum()==0,(language,area.horizontalScrollBar().maximum(),pre.channel_form.minimumSizeHint())
        window.grab().save(str(destination/('header_form_'+language+'.png')))
    window.language.setCurrentIndex(window.language.findData(old_language));window.apply_fonts(old_ui,old_plot)
    pre.splitter.setSizes(old_split);pre.side_tabs.setCurrentIndex(old_side);settle()
    if pre.edit_channel.count()>1:
        pre.edit_channel.setCurrentIndex(1);assert pre.channel().name==pre.edit_channel.currentText()
        assert pre.preview_channel.currentText()==pre.channel().name
        pre.preview_channel.setCurrentIndex(0);assert pre.channel_index==0
        pre.arm_selection('offset');assert pre.preview_channel.currentText()==pre.channel().name
        pre.preview_channel.setCurrentIndex(1);assert pre.channel_index==1 and pre.selection_target is None
        pre.edit_channel.setCurrentIndex(0);assert pre.selection_target is None and pre.channel_index==0
        assert pre.preview_channel.currentText()==pre.channel().name
