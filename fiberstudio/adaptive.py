"""Shared sizing for file panels and data tables."""
from PyQt5 import QtCore as C, QtWidgets as W


class AutoColumns:
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self._manual={}
        self._fitting=False
        self._fit=C.QTimer(self)
        self._fit.setSingleShot(True)
        self._fit.timeout.connect(self._size_columns)
        header=self.horizontalHeader()
        header.setSectionResizeMode(W.QHeaderView.Interactive)
        header.setResizeContentsPrecision(128)
        header.sectionResized.connect(self._remember)
        self._watch_model()

    def _watch_model(self):
        model=self.model()
        if model is not None:
            for signal in (model.dataChanged,model.headerDataChanged,model.modelReset,
                           model.rowsInserted,model.rowsRemoved,model.columnsInserted,model.columnsRemoved):
                signal.connect(self._schedule)
        self._schedule()

    def _schedule(self,*args):
        if not self._fit.isActive():
            self._fit.start(0)

    def _key(self,col):
        return col,str(self.model().headerData(col,C.Qt.Horizontal,C.Qt.DisplayRole))

    def _remember(self,col,old,width):
        if not self._fitting and width and old and self.isVisible() and col<self.model().columnCount():
            self._manual[self._key(col)]=width

    def _size_columns(self):
        if not self.isVisible() or self.model() is None:
            return
        header=self.horizontalHeader()
        self._fitting=True
        try:
            for col in range(self.model().columnCount()):
                if header.isSectionHidden(col):
                    continue
                width=self._manual.get(self._key(col))
                if width is None:
                    width=max(header.sectionSizeHint(col)+8,self.sizeHintForColumn(col)+6)
                header.resizeSection(col,width)
        finally:
            self._fitting=False

    def showEvent(self,event):
        super().showEvent(event)
        self._schedule()

    def changeEvent(self,event):
        super().changeEvent(event)
        if hasattr(self,'_fit') and event.type() in (C.QEvent.FontChange,C.QEvent.StyleChange):
            self._schedule()


class AutoTable(AutoColumns,W.QTableWidget):
    pass


class AutoView(AutoColumns,W.QTableView):
    def setModel(self,model):
        super().setModel(model)
        if hasattr(self,'_fit'):
            self._watch_model()


class FileHeight(C.QObject):
    def __init__(self,panel,items):
        super().__init__(panel)
        self.panel,self.items=panel,items
        self.timer=C.QTimer(self)
        self.timer.setSingleShot(True)
        self.timer.timeout.connect(self.adjust)
        model=items.model()
        for signal in (model.rowsInserted,model.rowsRemoved,model.modelReset,panel.toggle.toggled):
            signal.connect(self.schedule)
        for widget in (panel.parentWidget(),items,panel):
            widget.installEventFilter(self)

    def schedule(self,*args):
        self.timer.start(0)

    def eventFilter(self,obj,event):
        if event.type() in (C.QEvent.Show,C.QEvent.FontChange,C.QEvent.StyleChange) or (
                event.type()==C.QEvent.Resize and obj is self.panel.parentWidget()):
            self.schedule()
        return False

    def adjust(self):
        panel,items=self.panel,self.items
        if not panel.isVisible() or not panel.toggle.isChecked():
            return
        splitter=panel.parentWidget()
        total=sum(splitter.sizes())
        if not total:
            return
        row=max(items.sizeHintForRow(0),items.fontMetrics().height()+4)
        frame=2*items.frameWidth()
        items.setMinimumHeight(frame+(row if items.count() else 0))
        target=frame+sum(max(row,items.sizeHintForRow(i)) for i in range(min(items.count(),10)))
        items.setMaximumHeight(target)
        items.setMinimumHeight(target)
        parent=items.parentWidget()
        while parent is not panel.content:
            parent.layout().invalidate()
            parent.layout().activate()
            parent.updateGeometry()
            parent=parent.parentWidget()
        layout=panel.content.layout()
        layout.invalidate()
        layout.activate()
        width=panel.content_area.viewport().width()
        base=max(layout.minimumSize().height(),layout.totalHeightForWidth(width))
        items.setMinimumHeight(frame+(row if items.count() else 0))
        top=panel.toggle.sizeHint().height()+2+base
        top=min(top,total//2)
        panel.expanded_size=top
        splitter.setSizes([top,total-top])

