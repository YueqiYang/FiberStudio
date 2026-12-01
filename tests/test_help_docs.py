from pathlib import Path
from PyQt5 import QtWidgets as W
import pytest
from fiberstudio.help_ui import readme_path,show_readme
from test_multi_preview import app

@pytest.mark.parametrize('lang,phrase',[('zh','四步预处理'),('en','Four-step pretreatment')])
def test_help_document_full_text_and_local_links(app,lang,phrase):
    parent=W.QWidget();parent.lang=lang;errors=[];parent.message=errors.append
    show_readme(parent);app.processEvents();dialog=parent.findChild(W.QDialog);browser=dialog.findChild(W.QTextBrowser)
    assert phrase in browser.toPlainText() and len(browser.toPlainText())>5000
    assert browser.horizontalScrollBar().maximum()==0
    for name in ('README.md','README.en.md','CHANGELOG.md'):assert (readme_path().parent/name).exists()
    assert not errors
    dialog.close();parent.deleteLater();app.processEvents()

