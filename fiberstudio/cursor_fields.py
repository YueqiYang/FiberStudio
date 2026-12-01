"""One-shot cursor value menus; moving a cursor never mutates ordinary fields."""
from PyQt5 import QtCore,QtGui,QtWidgets as W
from .display import ClickWheelDoubleSpinBox


class CursorValueSpinBox(ClickWheelDoubleSpinBox):
    def __init__(self,provider,kind='any',parent=None):
        super().__init__(parent);self.cursor_provider=provider;self.cursor_kind=kind
        self.corner=W.QToolButton(self);self.corner.setText('▾');self.corner.setFocusPolicy(QtCore.Qt.NoFocus)
        self.corner.setStyleSheet('QToolButton { border:0; background:transparent; padding:0; font-size:9px; color:#68777f; }')
        self.corner.setToolTip('Cursor');self.corner.clicked.connect(self.show_cursor_menu)
        self.setStyleSheet('QAbstractSpinBox { padding-right:16px; }')
    def resizeEvent(self,event):
        super().resizeEvent(event)
        if hasattr(self,'corner'):self.corner.setGeometry(max(0,self.width()-14),max(0,self.height()-13),12,11)
    def show_cursor_menu(self):
        if self.isReadOnly() or not self.isEnabled():return
        menu=W.QMenu(self);self.populate_cursor_menu(menu)
        menu.exec_(self.corner.mapToGlobal(QtCore.QPoint(0,self.corner.height())))
    def populate_cursor_menu(self,menu):
        entries=self.cursor_provider(self.cursor_kind)
        if not entries:menu.addAction('暂无Cursor' if getattr(getattr(self.cursor_provider,'__self__',None),'lang','en')=='zh' else 'No available cursors').setEnabled(False)
        for entry in entries:
            action=menu.addAction(entry['label']);available=self.minimum()<=entry['value']<=self.maximum()
            action.setEnabled(available)
            action.triggered.connect(lambda _,value=entry['value']:self.setValue(value))


class CursorBoundaryDelegate(W.QStyledItemDelegate):
    def __init__(self,panel):super().__init__(panel.windows);self.panel=panel
    def paint(self,painter,option,index):
        super().paint(painter,option,index)
        if index.column() not in (1,2):return
        painter.save();painter.setPen(QtCore.Qt.NoPen);painter.setBrush(QtGui.QColor('#71818a'))
        r=option.rect;painter.drawPolygon(QtGui.QPolygon([QtCore.QPoint(r.right()-10,r.bottom()-7),QtCore.QPoint(r.right()-2,r.bottom()-7),QtCore.QPoint(r.right()-6,r.bottom()-2)]));painter.restore()
    def editorEvent(self,event,model,option,index):
        if index.column() in (1,2) and event.type()==QtCore.QEvent.MouseButtonRelease and event.button()==QtCore.Qt.LeftButton:
            corner=QtCore.QRect(option.rect.right()-15,option.rect.bottom()-15,15,15)
            if corner.contains(event.pos()):
                self.show_menu(index);return True
        return super().editorEvent(event,model,option,index)
    def populate_menu(self,menu,row,column):
        entries=self.panel.boundary_cursor_entries()
        if not entries:menu.addAction(self.panel.tx('暂无纵向时间Cursor','No vertical time cursors')).setEnabled(False)
        for entry in entries:
            child=menu.addMenu(entry['label'])
            child.addAction(self.panel.tx('赋值一次','Assign once'),lambda e=entry:self.panel.assign_cursor_boundary(row,column,e,False))
            child.addAction(self.panel.tx('随Cursor变化','Follow cursor'),lambda e=entry:self.panel.assign_cursor_boundary(row,column,e,True))
        if (row,column) in self.panel.cursor_bindings:
            menu.addSeparator();menu.addAction(self.panel.tx('解除绑定，保留当前值','Unbind, keep current value'),lambda:self.panel.unbind_cursor_boundary(row,column))
    def show_menu(self,index):
        menu=W.QMenu(self.panel.windows);self.populate_menu(menu,index.row(),index.column())
        menu.exec_(self.panel.windows.viewport().mapToGlobal(self.panel.windows.visualRect(index).bottomRight()))
