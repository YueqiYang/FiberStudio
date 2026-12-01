from PyQt5 import QtWidgets as W
from fiberstudio.help_ui import release_notes_text,show_release_notes,populate_help
from test_multi_preview import app
import pytest

def test_release_history_order_and_published_scope():
    text=release_notes_text()
    assert text.index('## 0.6.13')<text.index('## 0.6.12')<text.index('## 0.6.11')
    assert '0.6.10' not in text and 'Unreleased' not in text
    assert 'RWD' in text and 'Ctrl' in text

@pytest.mark.parametrize('lang',['zh','en'])
def test_release_notes_menu_dialog(app,lang):
    parent=W.QWidget();parent.lang=lang;errors=[];parent.message=errors.append
    menu=W.QMenu(parent);populate_help(parent,menu)
    menu.actions()[0].trigger();app.processEvents()
    dialog=parent.findChild(W.QDialog,'releaseNotesDialog');assert dialog
    browser=dialog.findChild(W.QTextBrowser,'releaseNotesText')
    assert ('Embed single-file' if lang=='en' else '项目内嵌') in browser.toPlainText()
    assert '0.6.11' in browser.toPlainText() and browser.horizontalScrollBar().maximum()==0
    dialog.resize(450,400);app.processEvents();assert browser.horizontalScrollBar().maximum()==0
    assert not errors
    dialog.close();parent.deleteLater();app.processEvents()


def test_english_release_versions_and_entries_match_chinese():
    import re
    zh=release_notes_text();en=release_notes_text(lang='en')
    assert re.findall(r'^## .*',zh,re.M)==re.findall(r'^## .*',en,re.M)
    assert len(re.findall(r'^- ',zh,re.M))==len(re.findall(r'^- ',en,re.M))
    assert not re.search(r'[\u4e00-\u9fff]',en)
