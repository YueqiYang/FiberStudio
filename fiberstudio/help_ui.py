"""Local About and Markdown manual windows."""
from pathlib import Path
import sys
import re
from PyQt5 import QtCore,QtGui,QtWidgets as W
from . import __version__,__updated__


def show_about(parent):
    zh=parent.lang=='zh'
    text=('Fiber Studio 是本地光纤记录数据处理与分析软件。\n支持分通道预处理、运动矫正／Ratio、ΔF/F0 与 Z-score、曲线加工、事件对齐与平均、热图、区间统计、动力学、条件比较和通道互相关分析。\n\n'
          if zh else 'Fiber Studio is a local fiber-photometry processing and analysis application.\nIt includes channel pretreatment, motion correction / Ratio, ΔF/F0 and Z-score, curve processing, event alignment and averaging, heatmaps, interval statistics, kinetics, condition comparisons and channel cross-correlation.\n\n')
    text+=('创建人：' if zh else 'Created by: ')+'Yueqi Yang & Codex\n'
    text+=('当前版本：' if zh else 'Current version: ')+__version__+'\n'
    text+=('更新日期：' if zh else 'Updated: ')+__updated__
    W.QMessageBox.information(parent,'软件介绍' if zh else 'About Fiber Studio',text)


def readme_path(lang='zh'):
    return Path(getattr(sys,'_MEIPASS',Path(__file__).resolve().parents[1]))/('README.en.md' if lang=='en' else 'README.md')


def show_readme(parent,lang=None):
    lang=lang or parent.lang
    path=readme_path(lang)
    try:text=path.read_text(encoding='utf-8')
    except OSError as exc:parent.message(str(exc));return
    dialog=W.QDialog(parent);dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    dialog.setWindowTitle('使用说明 · README.md' if lang=='zh' else 'User guide · README.en.md');dialog.resize(920,740)
    layout=W.QVBoxLayout(dialog);browser=W.QTextBrowser();browser.setOpenExternalLinks(True)
    browser.setOpenLinks(False)
    def follow_link(url):
        if not url.path() and url.fragment():browser.scrollToAnchor(url.fragment());return
        name=Path(url.path()).name
        if name in ('README.md','README.en.md'):show_readme(parent,'en' if name=='README.en.md' else 'zh');return
        target=browser.document().baseUrl().resolved(url)
        QtGui.QDesktopServices.openUrl(target)
    browser.anchorClicked.connect(follow_link)
    browser.setSearchPaths([str(path.parent)])
    browser.document().setBaseUrl(QtCore.QUrl.fromLocalFile(str(path.parent)+'/'))
    browser.document().setDocumentMargin(22)
    browser.document().setDefaultStyleSheet('h1 { color: #263e57; margin-top: 16px; margin-bottom: 12px; } h2 { color: #263e57; margin-top: 26px; margin-bottom: 12px; } h3 { margin-top: 20px; margin-bottom: 10px; } p { margin-top: 8px; margin-bottom: 12px; } th { background: #e9eeed; padding: 8px; } td { padding: 8px; } a { color: #376383; }')
    # Qt 5's Markdown reader mishandles a leading HTML image paragraph.
    # Keep the GitHub cover in the file, but start the in-app guide at its heading.
    text=re.sub(r'^<p align="center">.*?</p>\s*','',text,flags=re.S)
    browser.setMarkdown(text)
    def format_tables(frame):
        for child in frame.childFrames():
            if isinstance(child,QtGui.QTextTable):
                fmt=child.format();fmt.setCellPadding(7);fmt.setCellSpacing(0);fmt.setBorder(1)
                fmt.setBorderBrush(QtGui.QColor('#d9e0df'));fmt.setWidth(QtGui.QTextLength(QtGui.QTextLength.PercentageLength,98))
                fmt.setColumnWidthConstraints([QtGui.QTextLength(QtGui.QTextLength.PercentageLength,100/child.columns()) for _ in range(child.columns())]);child.setFormat(fmt)
                for col in range(child.columns()):
                    cell=child.cellAt(0,col);style=cell.format();style.setBackground(QtGui.QColor('#eef2f0'));cell.setFormat(style)
            format_tables(child)
    format_tables(browser.document().rootFrame())
    layout.addWidget(browser)
    row=W.QHBoxLayout();row.addStretch()
    open_file=W.QPushButton('打开 Markdown 文件' if lang=='zh' else 'Open Markdown file')
    open_file.clicked.connect(lambda:QtGui.QDesktopServices.openUrl(QtCore.QUrl.fromLocalFile(str(path))))
    row.addWidget(open_file);close=W.QPushButton('关闭' if lang=='zh' else 'Close');close.clicked.connect(dialog.close);row.addWidget(close);layout.addLayout(row)
    dialog.show()


def release_notes_text(path=None,lang="zh"):
    """Published releases only; use the bundled changelog as the single source."""
    from .updating import version_tuple
    path=Path(path) if path else readme_path().parent/('CHANGELOG.en.md' if lang=='en' else 'CHANGELOG.md')
    text=path.read_text(encoding='utf-8');releases=[]
    for match in re.finditer(r'^## (\d+\.\d+\.\d+) · (\d{4}-\d{2}-\d{2})\s*\n(.*?)(?=^## |\Z)',text,re.M|re.S):
        version,date,body=match.groups()
        if version_tuple('0.6.11')<=version_tuple(version)<=version_tuple(__version__):releases.append((date,version,body.strip()))
    releases.sort(key=lambda item:(item[0],version_tuple(item[1])),reverse=True)
    return '\n\n'.join(f'## {version} · {date}\n\n{body}' for date,version,body in releases)


def show_release_notes(parent):
    zh=parent.lang=='zh'
    try:text=release_notes_text(lang=parent.lang)
    except OSError as exc:parent.message(str(exc));return
    dialog=W.QDialog(parent);dialog.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    dialog.setObjectName('releaseNotesDialog');dialog.setWindowTitle('版本说明' if zh else 'Release notes');dialog.resize(820,650)
    layout=W.QVBoxLayout(dialog)
    heading=W.QLabel(('当前版本：' if zh else 'Current version: ')+__version__);layout.addWidget(heading)
    browser=W.QTextBrowser();browser.setObjectName('releaseNotesText');browser.document().setDocumentMargin(20)
    browser.document().setDefaultStyleSheet('h2 { color: #263e57; margin-top: 24px; margin-bottom: 12px; } li { margin-bottom: 8px; }')
    browser.setMarkdown(text);layout.addWidget(browser,1)
    close=W.QPushButton('关闭' if zh else 'Close');close.clicked.connect(dialog.close)
    row=W.QHBoxLayout();row.addStretch();row.addWidget(close);layout.addLayout(row)
    dialog.show()


def populate_help(parent,menu):
    menu.clear();zh=parent.lang=='zh'
    menu.addAction('版本说明' if zh else 'Release notes',lambda:show_release_notes(parent))
    menu.addAction('软件介绍' if zh else 'About Fiber Studio',lambda:show_about(parent))
    menu.addAction('使用说明（README.md）' if zh else 'User guide (README.md)',lambda:show_readme(parent))
