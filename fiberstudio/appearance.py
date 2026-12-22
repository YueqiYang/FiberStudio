"""Application appearance, independent of project and exported figure colors."""
import re
import sys
from contextlib import contextmanager
from PyQt5 import QtCore, QtGui, QtWidgets as W
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as BaseCanvas
from matplotlib.colors import to_rgb

MODES=('light','dark','system')


def system_dark():
    if sys.platform=='win32':
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER,r'Software\Microsoft\Windows\CurrentVersion\Themes\Personalize') as key:
                return winreg.QueryValueEx(key,'AppsUseLightTheme')[0]==0
        except OSError:
            pass
    return W.QApplication.palette().window().color().lightness()<128


def dark_style(style):
    groups={
        '#191c20':'fafaf9',
        '#22262b':'ffffff f7f8f5',
        '#272c32':'f3f4f3 f3f4f1 f0f2ef',
        '#202429':'f1f2f0 f5f6f3',
        '#363d44':'dddfdd e5e7e5 e3e5e2 e1e4df e5e7e3 e3e5e0',
        '#30353b':'eff0ed',
        '#505962':'d5d9d3 c7ccc8 d6deda',
        '#343b42':'e8ebe9',
        '#edf0f3':'252927 22272c',
        '#b4bdc6':'707670 626a65 8a8b89',
        '#929ba5':'858b86 a6aaa9',
        '#203f39':'e6eeea e8f3ef e5eee8 e9ede9 e2e9e2',
        '#70dfbe':'275d4a 237a67 8caa9b',
        '#3b504b':'a4b7ae',
    }
    colors={k:v for v,keys in groups.items() for k in keys.split()}
    style=re.sub('#([0-9a-f]{6})',lambda m:colors.get(m[1],m[0]),style)
    return style.replace('background: white','background: #191c20')+"""
    QPushButton#primary { background:#58cdb0; border-color:#58cdb0; color:#102822; }
    QPushButton#primary:hover { background:#78e2c4; }
    QPushButton#primary:disabled { background:#30453f; color:#9cafa9; }
    QTableView, QTreeView, QListView, QTextEdit, QPlainTextEdit { background:#1d2126; alternate-background-color:#22272d; gridline-color:#30363d; selection-background-color:#285449; selection-color:#e3fff6; }
    QTableCornerButton::section { background:#22262b; border:0; }
    QMenu {background:#252a30; border:1px solid #414850; padding:4px;}
    QMenu::item:selected {background:#285449; color:#f3fffa;}
    QMenu::separator {background:#444a52; height:1px;}
    QToolTip {background:#343d46; color:#f1f5f7;}
    QCheckBox::indicator:unchecked, QAbstractItemView::indicator:unchecked {border:1px solid #74818e; border-radius:3px; background:#242a30; width:12px; height:12px;}
    QSpinBox {background:#272c32; color:#edf0f3; border:1px solid #424a54; padding:4px;}
    QLineEdit:disabled, QSpinBox:disabled, QDoubleSpinBox:disabled, QComboBox:disabled, QLabel:disabled, QCheckBox:disabled, QToolButton:disabled {color:#929ba5;}
    """


def palette():
    p=QtGui.QPalette(W.QApplication.palette())
    for role,color in dict(Window='#191c20',WindowText='#edf0f3',Base='#22262b',
            AlternateBase='#272c32',Text='#edf0f3',Button='#292e34',ButtonText='#edf0f3',
            Highlight='#285449',HighlightedText='#edfff9',Link='#70dfbe',Light='#49515b',
            Mid='#424a53',Dark='#111418',Shadow='#101215').items():
        p.setColor(getattr(QtGui.QPalette,role),QtGui.QColor(color))
    for role in (p.Text,p.ButtonText,p.WindowText):
        p.setColor(p.Disabled,role,QtGui.QColor('#929ba5'))
    return p


def sync_icons(window,dark):
    for button in window.findChildren(W.QToolButton):
        action=button.defaultAction()
        if action is None or action.icon().isNull():continue
        if not hasattr(action,'_source_icon'):
            action._source_icon=action.icon()
        icon=action._source_icon
        if dark:
            pix=icon.pixmap(48,48)
            painter=QtGui.QPainter(pix)
            painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
            painter.fillRect(pix.rect(),QtGui.QColor('#d8e1e8'))
            painter.end()
            icon=QtGui.QIcon(pix)
        action.setIcon(icon)


def contrast(color):
    try:r,g,b=to_rgb(color)
    except (ValueError,TypeError):return color
    if isinstance(color,str) and color=='none':return color
    light=.2126*r+.7152*g+.0722*b
    if light>=.53:return color
    if max(r,g,b)-min(r,g,b)<.07:return '#d8e1e9'
    amount=(.57-light)/(1-light)
    return tuple(c+(1-c)*amount for c in (r,g,b))


@contextmanager
def screen_colors(figure):
    undo=[]
    def change(artist,prop,new):
        old=getattr(artist,'get_'+prop)()
        setter=getattr(artist,'set_'+prop)
        undo.append((setter,old))
        setter(new)
    def text(t):
        if t.get_visible():change(t,'color',contrast(t.get_color()))
    try:
        change(figure,'facecolor','#191c20')
        for t in figure.texts:text(t)
        for ax in figure.axes:
            change(ax,'facecolor','#191c20')
            for spine in ax.spines.values():change(spine,'edgecolor','#57616c')
            for axis in (ax.xaxis,ax.yaxis):
                text(axis.label);text(axis.offsetText)
                for tick in axis.get_major_ticks()+axis.get_minor_ticks():
                    for label in (tick.label1,tick.label2):
                        if label.get_visible():change(label,'color','#afbac5')
                    for line in (tick.tick1line,tick.tick2line):
                        change(line,'markeredgecolor','#8995a2')
                    if tick.gridline.get_visible():change(tick.gridline,'color','#39404a')
            for t in (ax.title,ax._left_title,ax._right_title):text(t)
            for t in ax.texts:
                if not ax.images and not t.get_bbox_patch():text(t)
            from matplotlib.collections import PolyCollection
            for band in ax.collections:
                if isinstance(band,PolyCollection) and band.get_array() is None and len(band.get_facecolors())==1:
                    rgba=band.get_facecolors()[0]
                    change(band,'facecolor',(*to_rgb(contrast(rgba)),rgba[3]))
            legend=ax.get_legend()
            lines=list(ax.lines)
            if legend:
                change(legend.get_frame(),'facecolor','#242a31')
                change(legend.get_frame(),'edgecolor','#49525d')
                for t in legend.get_texts():text(t)
                lines+=legend.get_lines()
            for line in lines:
                change(line,'color',contrast(line.get_color()))
        yield
    finally:
        for setter,old in reversed(undo):setter(old)


class FigureCanvasQTAgg(BaseCanvas):
    def showEvent(self,event):
        super().showEvent(event)
        if getattr(self,'_last_dark',False)!=bool(W.QApplication.instance().property('fiberDark')):
            self.draw_idle()

    def draw(self):
        from .line_widths import sync_widths
        sync_widths(self.figure)
        self._last_dark=bool(W.QApplication.instance().property('fiberDark'))
        if not self.is_saving() and W.QApplication.instance().property('fiberDark'):
            with screen_colors(self.figure):
                return super().draw()
        return super().draw()

