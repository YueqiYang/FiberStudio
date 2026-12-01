import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
from PyQt5 import QtCore,QtWidgets as W,QtGui
from fiberstudio.display import WrappingLabel
from test_multi_preview import app,view,settle
import pytest

@pytest.mark.parametrize('font',[10,16])
def test_wrapped_label_height_shrinks_after_widening(app,font):
    label=WrappingLabel();label.setFont(QtGui.QFont('Microsoft YaHei',font));label.setWordWrap(True)
    label.setText('Brain region / acquisition channel');label.resize(70,30);label.show();settle(app)
    narrow=label.minimumHeight();label.resize(380,label.height());settle(app)
    needed=label.fontMetrics().boundingRect(QtCore.QRect(0,0,380,100000),QtCore.Qt.TextWordWrap,label.text()).height()
    assert label.minimumHeight()<=needed+2 and label.minimumHeight()<narrow
    label.close();label.deleteLater()

@pytest.mark.parametrize('lang',['en','zh'])
def test_pretreatment_labels_are_compact_after_splitter_resize(view,app,lang):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData(lang));pre.side_tabs.setCurrentIndex(2)
    for width in (280,460,320,460):
        pre.splitter.setSizes([width,1280-width]);settle(app)
        for label in pre.channel_form.findChildren(WrappingLabel):
            if not label.isVisible() or not label.text():continue
            expected=label.fontMetrics().boundingRect(QtCore.QRect(0,0,max(1,label.width()),100000),QtCore.Qt.TextWordWrap,label.text()).height()
            assert label.minimumHeight()<=expected+4,(label.text(),label.minimumHeight(),expected)
            assert label.height()<=expected+20,(label.text(),label.height(),expected)
    assert not errors

@pytest.mark.parametrize('lang,font',[('en',12),('zh',12),('en',16),('zh',16)])
def test_all_pretreatment_sidepages_compact_after_width_changes(view,app,lang,font):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData(lang));window.apply_fonts(font,10)
    pre.file_panel.set_expanded(False)
    for width in (280,460,340):
        pre.splitter.setSizes([width,1280-width]);settle(app)
        for index in range(pre.side_tabs.count()):
            pre.side_tabs.setCurrentIndex(index);settle(app)
            page=pre.side_tabs.widget(index)
            if isinstance(page,W.QScrollArea):page=page.widget()
            for label in page.findChildren(WrappingLabel):
                if not label.isVisible() or not label.text():continue
                expected=label.fontMetrics().boundingRect(QtCore.QRect(0,0,max(1,label.width()),100000),QtCore.Qt.TextWordWrap,label.text()).height()
                assert label.minimumHeight()<=expected+4,(index,label.text(),label.minimumHeight(),expected)
                assert label.height()<=expected+24,(index,label.text(),label.height(),expected)
    assert not errors
