"""Explicit per-panel figure export using the current edited figure."""
from pathlib import Path
from PyQt5 import QtWidgets as W


def save_figure(parent, figure, tx, name):
    path,kind=W.QFileDialog.getSaveFileName(parent,tx('保存图片','Save figure'),name+'.png',
        'PNG (*.png);;SVG (*.svg);;PDF (*.pdf)')
    if not path:return
    extension='.svg' if kind.startswith('SVG') else '.pdf' if kind.startswith('PDF') else '.png'
    if Path(path).suffix.lower() not in ('.png','.svg','.pdf'):path+=extension
    try:figure.savefig(path,dpi=300,bbox_inches='tight',bbox_extra_artists=[ax.get_legend() for ax in figure.axes if ax.get_legend() is not None])
    except (OSError,ValueError) as error:W.QMessageBox.warning(parent,tx('保存失败','Save failed'),str(error))


def compact_region_toolbar(toolbar):
    """Pin Home/Back/Forward; scroll other actions using separate arrow buttons."""
    from PyQt5 import QtCore,QtGui
    class ActionStrip(W.QWidget):
        def __init__(self):
            super().__init__();self.buttons={};self._actions=toolbar._actions
            row=W.QHBoxLayout(self);row.setContentsMargins(0,0,0,0);row.setSpacing(2)
            self.pinned=W.QWidget();self.fixed_row=W.QHBoxLayout(self.pinned)
            self.fixed_row.setContentsMargins(0,0,0,0);self.fixed_row.setSpacing(2)
            row.addWidget(self.pinned)
            self.left=W.QToolButton();self.left.setArrowType(QtCore.Qt.LeftArrow)
            self.right=W.QToolButton();self.right.setArrowType(QtCore.Qt.RightArrow)
            self.scroll=W.QScrollArea();self.scroll.setFrameShape(W.QFrame.NoFrame)
            self.scroll.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            self.scroll.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            self.scroll.setWidgetResizable(False);self.scroll.setMinimumWidth(20)
            self.content=W.QWidget();self.moving_row=W.QHBoxLayout(self.content)
            self.moving_row.setContentsMargins(0,0,0,0);self.moving_row.setSpacing(2)
            self.scroll.setStyleSheet('QScrollArea { background: transparent; border: none; }')
            self.scroll.viewport().setStyleSheet('background: transparent;')
            self.content.setStyleSheet('background: transparent;')
            self.scroll.setWidget(self.content)
            row.addWidget(self.left);row.addWidget(self.scroll,1);row.addWidget(self.right)
            for arrow in (self.left,self.right):
                arrow.setFixedSize(20,27);arrow.setAutoRepeat(True)
                arrow.setStyleSheet('QToolButton { padding: 0; margin: 0; border: 1px solid transparent; }')
            self.left.clicked.connect(lambda:self.move(-1));self.right.clicked.connect(lambda:self.move(1))
            self.scroll.horizontalScrollBar().valueChanged.connect(self.update_arrows)
            self.scroll.horizontalScrollBar().rangeChanged.connect(self.update_arrows)
            self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed);self.setFixedHeight(34)
        def widgetForAction(self,action):return self.buttons.get(action)
        def move(self,direction):
            bar=self.scroll.horizontalScrollBar();bar.setValue(bar.value()+direction*max(29,self.scroll.viewport().width()//2))
        def update_arrows(self,*_):
            bar=self.scroll.horizontalScrollBar();self.left.setEnabled(bar.value()>bar.minimum());self.right.setEnabled(bar.value()<bar.maximum())
        def sync_height(self):
            self.content.adjustSize();self.pinned.setFixedWidth(self.pinned.sizeHint().width())
            overflow=self.content.sizeHint().width()>max(1,self.width()-self.pinned.width()-6)
            self.left.setVisible(overflow);self.right.setVisible(overflow);self.update_arrows()
        def resizeEvent(self,event):
            super().resizeEvent(event);self.sync_height()
    strip=ActionStrip()
    pinned={toolbar._actions[key] for key in ('home','back','forward')}
    for action in toolbar.actions():
        if action.isSeparator() or isinstance(action,W.QWidgetAction):continue
        if not action.icon().isNull():
            pixmap=action.icon().pixmap(24,24);painter=QtGui.QPainter(pixmap)
            painter.setCompositionMode(QtGui.QPainter.CompositionMode_SourceIn)
            painter.fillRect(pixmap.rect(),QtGui.QColor('#737d83'));painter.end()
            action.setIcon(QtGui.QIcon(pixmap))
        button=W.QToolButton();button.setDefaultAction(action)
        button.setIconSize(QtCore.QSize(17,17));button.setToolButtonStyle(QtCore.Qt.ToolButtonIconOnly)
        button.setStyleSheet('QToolButton { background: transparent; padding: 4px; margin: 0; border: 1px solid transparent; } QToolButton:checked { background: palette(highlight); border-color: #98a3a8; } QToolButton:hover { background: palette(button); }')
        (strip.fixed_row if action in pinned else strip.moving_row).addWidget(button);strip.buttons[action]=button
    button_width=max(b.sizeHint().width() for b in strip.buttons.values())
    strip.setMinimumWidth(strip.pinned.sizeHint().width()+40+8+button_width+2)
    strip.setFixedHeight(max(b.sizeHint().height() for b in strip.buttons.values())+2)
    parent=toolbar.parentWidget();parent.layout().replaceWidget(toolbar,strip)
    toolbar.hide();strip.sync_height()
    return strip


def install_heatmap_export(toolbar,parent,figure,tables,tx,name):
    """One save-icon menu shared by correlation and aligned heatmaps."""
    action=toolbar._actions['save_figure'];button=toolbar.widgetForAction(action)
    menu=W.QMenu(button);button.setMenu(menu);button.setPopupMode(W.QToolButton.InstantPopup)
    def export(kind):
        frames={key:frame for key,frame in tables().items() if frame is not None and not frame.empty}
        if kind=='image':return save_figure(parent,figure,tx,name)
        if not frames:return
        filters='CSV (*.csv)' if kind=='csv' else 'PNG (*.png);;SVG (*.svg);;PDF (*.pdf)'
        path,selected=W.QFileDialog.getSaveFileName(parent,tx('保存热图','Save heatmap'),name+('.csv' if kind=='csv' else '.png'),filters)
        if not path:return
        from .core import safe_name
        target=Path(path)
        try:
            if kind=='both':
                suffix='.svg' if selected.startswith('SVG') else '.pdf' if selected.startswith('PDF') else '.png'
                if target.suffix.lower() not in ('.png','.svg','.pdf'):target=Path(str(target)+suffix)
                figure.savefig(target,dpi=300,bbox_inches='tight',bbox_extra_artists=[ax.get_legend() for ax in figure.axes if ax.get_legend() is not None])
            elif target.suffix.lower()!='.csv':target=Path(str(target)+'.csv')
            for i,(key,frame) in enumerate(frames.items(),1):
                csv_path=target.with_suffix('.csv') if len(frames)==1 else target.with_name(target.stem+f'_{i:02d}_'+safe_name(key)+'.csv')
                frame.to_csv(csv_path,index=True,encoding='utf-8-sig',na_rep='')
        except (OSError,ValueError) as error:W.QMessageBox.warning(parent,tx('保存失败','Save failed'),str(error))
    def populate():
        menu.clear()
        available=any(frame is not None and not frame.empty for frame in tables().values())
        for kind,zh,en in [('image','图片…','Image…'),('csv','CSV…','CSV…'),('both','图片和 CSV（两者）…','Image + CSV (both)…')]:
            entry=menu.addAction(tx(zh,en));entry.setEnabled(kind=='image' or available)
            entry.triggered.connect(lambda checked=False,kind=kind:export(kind))
    menu.aboutToShow.connect(populate);populate()
    if hasattr(toolbar,'sync_height'):
        toolbar.setMinimumWidth(max(toolbar.minimumWidth(),toolbar.pinned.sizeHint().width()+50+button.sizeHint().width()));toolbar.sync_height()
    return menu
