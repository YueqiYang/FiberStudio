"""Resizable, DPI-aware workspace controls."""
from PyQt5 import QtCore, QtGui, QtWidgets as W
from .plots import heat_colormap


class DraggableChannel(W.QCheckBox):
    mime_type = "application/x-fiberstudio-result-channel"

    def __init__(self, key, text, parent):
        super().__init__(text, parent)
        self.channel_key = key
        self._press_position = None

    def mousePressEvent(self, event):
        self._press_position = event.pos() if event.button() == QtCore.Qt.LeftButton else None
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if (self._press_position is not None and event.buttons() & QtCore.Qt.LeftButton
                and (event.pos() - self._press_position).manhattanLength() >= W.QApplication.startDragDistance()):
            self._press_position = None
            self.setDown(False)
            drag = QtGui.QDrag(self)
            mime = QtCore.QMimeData()
            mime.setData(self.mime_type, self.channel_key.encode("utf-8"))
            drag.setMimeData(mime)
            drag.setPixmap(self.grab())
            drag.exec_(QtCore.Qt.MoveAction)
        else:
            super().mouseMoveEvent(event)


class ChannelChoices(W.QWidget):
    orderChanged = QtCore.pyqtSignal(list)

    def __init__(self):
        super().__init__()
        self.setAcceptDrops(True)

    def channel_widgets(self):
        return [self.layout().itemAt(i).widget() for i in range(self.layout().count())
                if isinstance(self.layout().itemAt(i).widget(), DraggableChannel)]

    def dragEnterEvent(self, event):
        key = bytes(event.mimeData().data(DraggableChannel.mime_type)).decode("utf-8")
        if key in [w.channel_key for w in self.channel_widgets()]:
            event.acceptProposedAction()

    def dragMoveEvent(self, event):
        self.dragEnterEvent(event)

    def dropEvent(self, event):
        key = bytes(event.mimeData().data(DraggableChannel.mime_type)).decode("utf-8")
        widgets = self.channel_widgets()
        dragged = next((w for w in widgets if w.channel_key == key), None)
        if dragged is None:
            return
        others = [w for w in widgets if w is not dragged]
        index = sum(event.pos().x() > w.geometry().center().x() for w in others)
        self.layout().removeWidget(dragged)
        self.layout().insertWidget(index, dragged)
        event.acceptProposedAction()
        self.orderChanged.emit([w.channel_key for w in self.channel_widgets()])


class NoWheelComboBox(W.QComboBox):
    """Selection controls must never change just because the pointer is over them."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.setSizeAdjustPolicy(W.QComboBox.AdjustToMinimumContentsLengthWithIcon)
        self.setMinimumContentsLength(7)
    def wheelEvent(self, event):
        event.ignore()


class PlotTimeUnitControl(W.QWidget):
    """Compact, vertically centered label and unit selector for a plot header."""
    def __init__(self,label):
        super().__init__();self.label=label;self.label.setWordWrap(False)
        self.label.setAlignment(QtCore.Qt.AlignLeft|QtCore.Qt.AlignVCenter)
        self.combo=NoWheelComboBox();self.combo.addItems(['s','ms','min','h','hh:mm:ss'])
        self.combo.setStyleSheet('QComboBox { padding: 0px 4px; min-height: 0px; }')
        row=W.QHBoxLayout(self);row.setContentsMargins(0,0,0,0);row.setSpacing(8)
        row.addWidget(self.label,0,QtCore.Qt.AlignVCenter);row.addWidget(self.combo,0,QtCore.Qt.AlignVCenter)
        self.setSizePolicy(W.QSizePolicy.Maximum,W.QSizePolicy.Fixed);self.sync_size()
    def sync_size(self):
        if not hasattr(self,'combo'):return
        font=QtGui.QFont(self.font())
        if font.pixelSize()>0:font.setPixelSize(font.pixelSize()+1)
        else:font.setPointSizeF(font.pointSizeF()+.5)
        self.label.setFont(font)
        height=max(22,self.label.fontMetrics().height()+6)
        self.combo.setFixedSize(max(65,self.combo.fontMetrics().horizontalAdvance('hh:mm:ss')+24),height)
        self.label.setFixedHeight(height);self.setFixedHeight(height);self.updateGeometry()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (QtCore.QEvent.FontChange,QtCore.QEvent.StyleChange):self.sync_size()


class FlowLayout(W.QLayout):
    """Wrap complete controls, preserving their order and readable heights."""
    def __init__(self,parent=None):
        super().__init__(parent);self.items=[];self.setContentsMargins(0,0,0,0);self.setSpacing(8)
    def addItem(self,item):self.items.append(item);self.invalidate()
    def count(self):return len(self.items)
    def itemAt(self,index):return self.items[index] if 0<=index<len(self.items) else None
    def takeAt(self,index):
        if 0<=index<len(self.items):
            item=self.items.pop(index);self.invalidate();return item
    def insertWidget(self,index,widget):
        self.addChildWidget(widget);self.items.insert(index,W.QWidgetItem(widget));self.invalidate()
    def expandingDirections(self):return QtCore.Qt.Orientations(0)
    def hasHeightForWidth(self):return True
    def heightForWidth(self,width):return self.arrange(QtCore.QRect(0,0,width,0),True)
    def sizeHint(self):return self.minimumSize()
    def minimumSize(self):
        size=QtCore.QSize()
        for item in self.items:size=size.expandedTo(item.minimumSize())
        return size
    def setGeometry(self,rect):super().setGeometry(rect);self.arrange(rect,False)
    def arrange(self,rect,test):
        rows=[];current=[];used=0;gap=self.spacing()
        for item in self.items:
            if item.isEmpty():continue
            size=item.sizeHint();width=min(size.width(),max(1,rect.width()))
            widget=item.widget()
            if widget is not None and widget.hasHeightForWidth():size.setHeight(max(size.height(),widget.heightForWidth(width)))
            if current and used+gap+width>rect.width():rows.append(current);current=[];used=0
            current.append((item,width,size.height()));used+=width+(gap if len(current)>1 else 0)
        if current:rows.append(current)
        y=rect.y()
        for row in rows:
            height=max(h for _,_,h in row);x=rect.x()
            for item,width,h in row:
                if not test:item.setGeometry(QtCore.QRect(x,y+(height-h)//2,width,h))
                x+=width+gap
            y+=height+gap
        return max(0,y-rect.y()-gap) if rows else 0


class WrappingChannelChoices(ChannelChoices):
    def __init__(self):
        super().__init__();FlowLayout(self)
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed)
    def minimumSizeHint(self):return QtCore.QSize(0,28)
    def sync_height(self):
        if getattr(self,'_syncing_height',False):return
        self._syncing_height=True
        try:
            self.layout().activate();height=max(28,self.layout().heightForWidth(max(1,self.width())))
            if self.height()!=height:self.setFixedHeight(height);self.updateGeometry()
        finally:self._syncing_height=False
    def queue_height(self):
        timer=getattr(self,'_height_timer',None)
        if timer is None:
            timer=QtCore.QTimer(self);timer.setSingleShot(True);timer.timeout.connect(self.sync_height);self._height_timer=timer
        if not timer.isActive():timer.start(0)
    def event(self,event):
        result=super().event(event)
        if event.type() in (QtCore.QEvent.LayoutRequest,QtCore.QEvent.FontChange,QtCore.QEvent.StyleChange):self.queue_height()
        return result
    def resizeEvent(self,event):super().resizeEvent(event);self.sync_height()
    def dropEvent(self,event):
        key=bytes(event.mimeData().data(DraggableChannel.mime_type)).decode('utf-8')
        widgets=self.channel_widgets();dragged=next((w for w in widgets if w.channel_key==key),None)
        if dragged is None:return
        others=[w for w in widgets if w is not dragged];pos=event.pos()
        index=sum(pos.y()>w.geometry().bottom() or (w.geometry().top()<=pos.y()<=w.geometry().bottom() and pos.x()>w.geometry().center().x()) for w in others)
        layout=self.layout();layout.removeWidget(dragged)
        offset=sum(not isinstance(layout.itemAt(i).widget(),DraggableChannel) for i in range(layout.count()))
        layout.insertWidget(offset+index,dragged);self.sync_height();event.acceptProposedAction()
        self.orderChanged.emit([w.channel_key for w in self.channel_widgets()])


class StackedControlRows(W.QWidget):
    def __init__(self):
        super().__init__();layout=W.QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(5)
        self.setSizePolicy(W.QSizePolicy.Expanding,W.QSizePolicy.Fixed);self._syncing=False
    def minimumSizeHint(self):return QtCore.QSize(0,28)
    def sync_height(self):
        if self._syncing:return
        self._syncing=True
        try:
            self.layout().activate()
            for child in self.findChildren(WrappingChannelChoices,options=QtCore.Qt.FindDirectChildrenOnly):child.sync_height()
            height=self.layout().sizeHint().height()
            if self.height()!=height:self.setFixedHeight(max(28,height))
        finally:self._syncing=False
    def resizeEvent(self,event):
        super().resizeEvent(event);self.queue_height()
    queue_height=WrappingChannelChoices.queue_height
    def event(self,event):
        result=super().event(event)
        if event.type() in (QtCore.QEvent.LayoutRequest,QtCore.QEvent.FontChange,QtCore.QEvent.StyleChange):self.queue_height()
        return result


class WrappingPushButton(W.QPushButton):
    """Keep long action captions usable when a parameter panel is narrowed."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        policy=self.sizePolicy();policy.setHorizontalPolicy(W.QSizePolicy.Preferred);policy.setVerticalPolicy(W.QSizePolicy.Preferred);policy.setHeightForWidth(True);self.setSizePolicy(policy)

    def heightForWidth(self,width):
        option=W.QStyleOptionButton();self.initStyleOption(option)
        outer=QtCore.QRect(0,0,max(1,width),1000)
        option.rect=outer
        inside=self.style().subElementRect(W.QStyle.SE_PushButtonContents,option,self)
        padding=max(12,outer.width()-inside.width())
        text=self.fontMetrics().boundingRect(QtCore.QRect(0,0,max(1,width-padding),10000),QtCore.Qt.TextWordWrap,self.text())
        return max(super().sizeHint().height(),text.height()+max(12,outer.height()-inside.height()))

    def sizeHint(self):
        size=super().sizeHint();width=size.width()
        return QtCore.QSize(width,self.heightForWidth(width))

    def minimumSizeHint(self):
        return QtCore.QSize(min(100,super().minimumSizeHint().width()),super().minimumSizeHint().height())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        self.sync_text_height()

    def setText(self,text):
        super().setText(text)
        self.sync_text_height()

    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (QtCore.QEvent.FontChange,QtCore.QEvent.StyleChange):self.sync_text_height()

    def sync_text_height(self):
        needed=self.heightForWidth(max(1,self.width()))
        if self.minimumHeight()!=needed:self.setMinimumHeight(needed);self.updateGeometry()

    def paintEvent(self,event):
        painter=W.QStylePainter(self);option=W.QStyleOptionButton();self.initStyleOption(option)
        text=option.text;option.text='';painter.drawControl(W.QStyle.CE_PushButton,option)
        area=self.style().subElementRect(W.QStyle.SE_PushButtonContents,option,self)
        painter.setPen(option.palette.color(QtGui.QPalette.Active if self.isEnabled() else QtGui.QPalette.Disabled,QtGui.QPalette.ButtonText))
        painter.drawText(area,QtCore.Qt.AlignCenter|QtCore.Qt.TextWordWrap,text)


class WrappingLabel(W.QLabel):
    """Reserve the actual wrapped text height when a form narrows or text changes."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        self.setSizePolicy(W.QSizePolicy.Preferred,W.QSizePolicy.Fixed)
    def setWordWrap(self,on):
        super().setWordWrap(on)
        if on:self.sync_text_height()
        else:self.setMinimumHeight(0);self.setMaximumHeight(16777215)
    def setText(self,text):
        super().setText(text);self.sync_text_height()
    def sync_text_height(self):
        if self.wordWrap():
            margins=self.contentsMargins();padding=2*self.margin()
            width=max(1,self.width()-margins.left()-margins.right()-padding)
            # QLabel.heightForWidth is clamped by its previous minimumHeight.
            # Measure text independently so widening the pane can shrink it again.
            needed=self.fontMetrics().boundingRect(QtCore.QRect(0,0,width,100000),QtCore.Qt.TextWordWrap|QtCore.Qt.TextExpandTabs,self.text()).height() if self.text() else 0
            needed+=margins.top()+margins.bottom()+padding
            if self.minimumHeight()!=needed or self.maximumHeight()!=needed:self.setFixedHeight(needed);self.updateGeometry()
    def resizeEvent(self,event):super().resizeEvent(event);self.sync_text_height()
    def changeEvent(self,event):
        super().changeEvent(event)
        if event.type() in (QtCore.QEvent.FontChange,QtCore.QEvent.StyleChange):self.sync_text_height()


class FormulaLabel(WrappingLabel):
    """Use the same fallback wrapping for measuring and drawing long expressions."""
    def __init__(self):
        super().__init__()
        self.setTextFormat(QtCore.Qt.PlainText)
        self.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        self.setWordWrap(True)

    def text_document(self):
        doc=QtGui.QTextDocument()
        doc.setDocumentMargin(0)
        doc.setDefaultFont(self.font())
        option=doc.defaultTextOption()
        option.setWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere)
        doc.setDefaultTextOption(option)
        doc.setPlainText(self.text())
        doc.setTextWidth(max(1,self.contentsRect().width()))
        return doc

    def sync_text_height(self):
        height=int(self.text_document().size().height()+.99)
        if self.minimumHeight()!=height:
            self.setFixedHeight(height)

    def paintEvent(self,event):
        painter=QtGui.QPainter(self)
        painter.translate(self.contentsRect().topLeft())
        context=QtGui.QAbstractTextDocumentLayout.PaintContext()
        context.palette=self.palette()
        context.palette.setColor(QtGui.QPalette.Text,self.palette().windowText().color())
        doc=self.text_document()
        doc.documentLayout().draw(painter,context)


class ResponsiveFormScroll(W.QScrollArea):
    def __init__(self,parent=None):
        super().__init__(parent);self.setWidgetResizable(True);self.setFrameShape(W.QFrame.NoFrame)

    def resizeEvent(self,event):
        super().resizeEvent(event)
        if self.widget() is None:return
        for form in self.widget().findChildren(W.QFormLayout):
            if form.property('wideWrapPolicy') is None:form.setProperty('wideWrapPolicy',int(form.rowWrapPolicy()))
            original=form.property('wideWrapPolicy')
            policy=W.QFormLayout.WrapAllRows if self.viewport().width()<440 else W.QFormLayout.RowWrapPolicy(original)
            if form.rowWrapPolicy()!=policy:form.setRowWrapPolicy(policy)


class ResponsiveTabWidget(W.QTabWidget):
    """Freeze parameter tabs; scroll and reflow each page independently."""
    def __init__(self,parent=None):
        super().__init__(parent)
        self.tabBar().setStyleSheet('QTabBar::tab { padding: 1px 8px; margin-right: 1px; }')

    def addTab(self,page,label):
        area=ResponsiveFormScroll();area.setWidget(page)
        return super().addTab(area,label)

    def ensureWidgetVisible(self,widget,*args):
        for index in range(self.count()):
            area=self.widget(index)
            if area.widget().isAncestorOf(widget):
                self.setCurrentIndex(index);area.ensureWidgetVisible(widget,*args);return

    def minimumSizeHint(self):
        return QtCore.QSize(0,120)


class WrappingCheckBox(W.QCheckBox):
    """A checkbox whose caption can wrap without widening its scroll page."""
    def __init__(self,*args,**kwargs):
        super().__init__(*args,**kwargs)
        policy=self.sizePolicy();policy.setHorizontalPolicy(W.QSizePolicy.Preferred);policy.setVerticalPolicy(W.QSizePolicy.Preferred);policy.setHeightForWidth(True);self.setSizePolicy(policy)

    def heightForWidth(self,width):
        option=W.QStyleOptionButton();self.initStyleOption(option);option.rect=QtCore.QRect(0,0,max(1,width),1000)
        inside=self.style().subElementRect(W.QStyle.SE_CheckBoxContents,option,self)
        text=self.fontMetrics().boundingRect(QtCore.QRect(0,0,max(1,inside.width()),10000),QtCore.Qt.TextWordWrap,self.text())
        return max(super().sizeHint().height(),text.height()+4)

    def sizeHint(self):
        width=super().sizeHint().width();return QtCore.QSize(width,self.heightForWidth(width))

    def minimumSizeHint(self):return QtCore.QSize(min(100,super().minimumSizeHint().width()),super().minimumSizeHint().height())

    def resizeEvent(self,event):
        super().resizeEvent(event)
        needed=self.heightForWidth(max(1,self.width()))
        if self.minimumHeight()!=needed:self.setMinimumHeight(needed);self.updateGeometry()

    def hitButton(self,position):return self.rect().contains(position)

    def paintEvent(self,event):
        painter=W.QStylePainter(self);option=W.QStyleOptionButton();self.initStyleOption(option)
        text=option.text;option.text='';painter.drawControl(W.QStyle.CE_CheckBox,option)
        painter.setPen(option.palette.color(QtGui.QPalette.Active if self.isEnabled() else QtGui.QPalette.Disabled,QtGui.QPalette.WindowText))
        painter.drawText(self.style().subElementRect(W.QStyle.SE_CheckBoxContents,option,self),QtCore.Qt.AlignVCenter|QtCore.Qt.TextWordWrap,text)


class SelectionWheelGuard(QtCore.QObject):
    def eventFilter(self, watched, event):
        if event.type() == QtCore.QEvent.Wheel and isinstance(watched, W.QComboBox):
            event.ignore()
            return True
        return False


class ClickWheelMixin:
    def setup_click_wheel(self):
        self._wheel_armed = False
        self.setFocusPolicy(QtCore.Qt.StrongFocus)
        self.lineEdit().installEventFilter(self)

    def eventFilter(self, watched, event):
        if watched is self.lineEdit():
            if event.type() == QtCore.QEvent.MouseButtonPress:
                self._wheel_armed = True
            elif event.type() == QtCore.QEvent.FocusOut:
                self._wheel_armed = False
        return super().eventFilter(watched, event)

    def mousePressEvent(self, event):
        self._wheel_armed = True
        super().mousePressEvent(event)

    def focusOutEvent(self, event):
        self._wheel_armed = False
        super().focusOutEvent(event)

    def wheelEvent(self, event):
        if self._wheel_armed and self.hasFocus():
            super().wheelEvent(event)
        else:
            event.ignore()


class ClickWheelDoubleSpinBox(ClickWheelMixin, W.QDoubleSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_click_wheel()


class ClickWheelSpinBox(ClickWheelMixin, W.QSpinBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setup_click_wheel()


def palette_gradient(name, width=64, height=14):
    color_map = heat_colormap(name)
    gradient = QtGui.QLinearGradient(0, 0, width, 0)
    for i in range(33):
        rgba = color_map(i / 32)
        gradient.setColorAt(i / 32, QtGui.QColor.fromRgbF(*map(float, rgba)))
    return gradient


class PaletteDelegate(W.QStyledItemDelegate):
    def sizeHint(self, option, index):
        size = super().sizeHint(option, index)
        return QtCore.QSize(max(250, size.width()), max(29, size.height() + 8))

    def paint(self, painter, option, index):
        opt = W.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        opt.icon = QtGui.QIcon()
        opt.features &= ~W.QStyleOptionViewItem.HasDecoration
        opt.decorationSize = QtCore.QSize(0, 0)
        style = opt.widget.style() if opt.widget else W.QApplication.style()
        style.drawControl(W.QStyle.CE_ItemViewItem, opt, painter, opt.widget)
        rectangle = QtCore.QRectF(opt.rect.right() - 112, opt.rect.center().y() - 6, 100, 12)
        painter.save()
        painter.translate(rectangle.topLeft())
        painter.fillRect(QtCore.QRectF(0, 0, 100, 12), palette_gradient(index.data(QtCore.Qt.UserRole), 100, 12))
        painter.setPen(QtGui.QColor("#b3bab9"))
        painter.drawRect(QtCore.QRectF(0, 0, 100, 12))
        painter.restore()


class PaletteCombo(NoWheelComboBox):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumWidth(172)
        self.setIconSize(QtCore.QSize(64, 14))
        self.setItemDelegate(PaletteDelegate(self))
        self.view().setMinimumWidth(270)
        for name in ("slate", "RdBu_r", "viridis", "magma", "coolwarm", "jet", "blue_yellow"):
            pixmap = QtGui.QPixmap(128, 28)
            pixmap.setDevicePixelRatio(2.)
            pixmap.fill(QtCore.Qt.transparent)
            painter = QtGui.QPainter(pixmap)
            painter.fillRect(QtCore.QRectF(0, 0, 64, 14), palette_gradient(name))
            painter.end()
            self.addItem(QtGui.QIcon(pixmap), name, name)

    def translate_labels(self, language):
        self.blockSignals(True)
        for i in range(self.count()):
            name = self.itemData(i)
            label = "blue-yellow" if name == "blue_yellow" else ("Jet" if name == "jet" else name)
            self.setItemText(i, label)
        self.blockSignals(False)


class GripHandle(W.QSplitterHandle):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QtGui.QPainter(self)
        p.setPen(QtCore.Qt.NoPen)
        p.setBrush(QtGui.QColor("#929d9f" if self.underMouse() else "#bcc3c3"))
        center = self.rect().center()
        for offset in (-5, 0, 5):
            if self.orientation() == QtCore.Qt.Horizontal:
                p.drawEllipse(QtCore.QPointF(center.x(), center.y() + offset), 1., 1.)
            else:
                p.drawEllipse(QtCore.QPointF(center.x() + offset, center.y()), 1., 1.)


class WorkspaceSplitter(W.QSplitter):
    def __init__(self, orientation=QtCore.Qt.Horizontal, parent=None):
        super().__init__(orientation, parent)
        self.setHandleWidth(9)
        self.setChildrenCollapsible(False)
        self.setOpaqueResize(True)

    def createHandle(self):
        return GripHandle(self.orientation(), self)

    def enable_sidebar_toggle(self,language=lambda:'zh'):
        if self.orientation()!=QtCore.Qt.Horizontal or self.count()<2:return
        self._sidebar_language=language;self._sidebar_width=max(270,self.sizes()[0]);self.setCollapsible(0,True);self.setHandleWidth(20)
        handle=self.handle(1);layout=W.QVBoxLayout(handle);layout.setContentsMargins(0,0,0,0);layout.addStretch()
        self.sidebar_toggle=W.QToolButton(handle);self.sidebar_toggle.setFixedSize(20,46)
        self.sidebar_toggle.setObjectName('sidebarToggle')
        layout.addWidget(self.sidebar_toggle);layout.addStretch();self.sidebar_toggle.clicked.connect(self.toggle_sidebar)
        self.splitterMoved.connect(self.update_sidebar_toggle);self.update_sidebar_toggle()

    def update_sidebar_toggle(self,*_):
        if not hasattr(self,'sidebar_toggle'):return
        collapsed=self.sizes()[0]==0;zh=self._sidebar_language()=='zh'
        self.sidebar_toggle.setArrowType(QtCore.Qt.RightArrow if collapsed else QtCore.Qt.LeftArrow)
        self.sidebar_toggle.setToolTip(('展开左侧参数栏' if zh else 'Expand parameter sidebar') if collapsed else ('收起左侧参数栏' if zh else 'Collapse parameter sidebar'))

    def toggle_sidebar(self):
        sizes=self.sizes();total=sum(sizes)
        if sizes[0]:self._sidebar_width=sizes[0];self.setSizes([0,total])
        else:
            width=min(self._sidebar_width,max(270,total//2));self.setSizes([width,max(1,total-width)])
        self.update_sidebar_toggle()

    def fractions(self):
        sizes = self.sizes()
        total = max(1, sum(sizes))
        return [x / total for x in sizes]

    def set_fractions(self, fractions):
        if len(fractions) != self.count() or any(not 0 <= x <= 1 for x in fractions) or sum(fractions) <= 0:
            return
        extent = self.width() if self.orientation() == QtCore.Qt.Horizontal else self.height()
        available = max(1, extent - self.handleWidth() * (self.count() - 1))
        total = sum(fractions)
        sizes = [int(x / total * available) for x in fractions]
        sizes[-1] += available - sum(sizes)
        self.setSizes(sizes)
        self.update_sidebar_toggle()


class HorizontalStrip(W.QScrollArea):
    """Keep tool labels on one line; overflow scrolls instead of stealing plot height."""
    def __init__(self, content, parent=None):
        super().__init__(parent)
        self.setWidgetResizable(True)
        self.setFrameShape(W.QFrame.NoFrame)
        self.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
        self.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Fixed)
        self.setMinimumWidth(0)
        self.setWidget(content)
        content.layout().setSizeConstraint(W.QLayout.SetMinimumSize)
        self.sync_height()

    def minimumSizeHint(self):
        return QtCore.QSize(0, 28)

    def sync_height(self):
        content = self.widget()
        if content is None:
            return
        layout = content.layout()
        layout.invalidate()
        layout.activate()
        width = layout.minimumSize().width()
        height = layout.sizeHint().height()
        bar = self.horizontalScrollBar().sizeHint().height() if width > self.viewport().width() else 0
        desired = height + bar + 2
        if self.height() != desired:
            self.setFixedHeight(desired)

    def resizeEvent(self, event):
        super().resizeEvent(event)
        QtCore.QTimer.singleShot(0, self.sync_height)


class CollapsiblePanel(W.QWidget):
    def __init__(self,content,title="",parent=None,scrollable=False):
        super().__init__(parent);self.content=content;self.expanded_size=220
        layout=W.QVBoxLayout(self);layout.setContentsMargins(0,0,0,0);layout.setSpacing(2)
        self.toggle=W.QToolButton();self.toggle.setToolButtonStyle(QtCore.Qt.ToolButtonTextBesideIcon)
        self.toggle.setCheckable(True);self.toggle.setChecked(True);self.toggle.setText(title)
        self.toggle.setSizePolicy(W.QSizePolicy.Ignored,W.QSizePolicy.Fixed)
        layout.addWidget(self.toggle)
        self.content_area=content
        if scrollable:
            content.layout().setSizeConstraint(W.QLayout.SetMinimumSize)
            area=W.QScrollArea();area.setWidgetResizable(True);area.setFrameShape(W.QFrame.NoFrame);area.setWidget(content);area.setMinimumHeight(60)
            self.content_area=area
        layout.addWidget(self.content_area,1)
        self.toggle.toggled.connect(self._change);self._change(True)
    def set_title(self,title):self.toggle.setText(title);self.toggle.setToolTip(title)
    def set_expanded(self,expanded):self.toggle.setChecked(expanded)
    def _change(self,expanded):
        splitter=self.parentWidget()
        sizes=splitter.sizes() if isinstance(splitter,W.QSplitter) else []
        if sizes and not expanded:self.expanded_size=max(130,sizes[0])
        self.toggle.setArrowType(QtCore.Qt.DownArrow if expanded else QtCore.Qt.RightArrow)
        self.content.setVisible(expanded);self.content_area.setVisible(expanded);self.setMaximumHeight(16777215 if expanded else self.toggle.sizeHint().height()+4)
        if sizes:
            total=sum(sizes)
            splitter.setSizes([self.expanded_size,max(100,total-self.expanded_size)] if expanded else [self.toggle.sizeHint().height()+4,total])
