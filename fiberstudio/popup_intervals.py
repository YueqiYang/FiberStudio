"""Reuse preprocessing interval gestures against a popup's originating channel."""
from types import SimpleNamespace
from PyQt5 import QtCore,QtWidgets as W
from .interval_editor import IntervalEditor


class PopupIntervals:
    def __init__(self,dialog,source):
        self.dialog=dialog;self.pre=source.workspace;self.origin=self.pre.record();self.name=self.pre.preview_channel.currentText()
        self.canvas=dialog.canvas;self.toolbar=dialog.toolbar;self.selection_target=None;self.selector=None;self._preview_axis_indices=[0]
        self.target=W.QComboBox();self.target.addItem('Offset','offset');self.target.addItem('Fitting Baseline','baseline');self.target.addItem(self.pre.tx('漂白拟合区间','Bleaching fit intervals'),'fit')
        kind='fit' if self.pre.channel_tabs.currentIndex()==1 else self.pre.ctrl_level_target.currentData()
        self.target.setCurrentIndex(self.target.findData(kind));dialog.toolbar.addWidget(self.target)
        self.ctrl_level_target=self.target
        self.side_tabs=SimpleNamespace(currentIndex=lambda:2,setCurrentIndex=self.pre.side_tabs.setCurrentIndex)
        self.channel_tabs=SimpleNamespace(currentIndex=lambda:1 if self.target.currentData()=='fit' else 0,setCurrentIndex=self.set_page)
        self.editor=IntervalEditor(self,sidebar_gestures=False)
        self.target.currentIndexChanged.connect(self.target_changed)
        self.signature=None;self.refresh()

    def __getattr__(self,name):return getattr(self.pre,name)
    def busy(self):
        if self.pre.busy():return True
        index=next((i for i,record in enumerate(self.pre.records) if record is self.origin),None)
        if index is None:return True
        if self.pre.current!=index:self.pre.files.setCurrentRow(index)
        self.pre.preview_channel.setCurrentText(self.name);self.pre.edit_channel.setCurrentText(self.name)
        return self.pre.channel() is None

    def set_page(self,index):
        if index==1:self.target.setCurrentIndex(self.target.findData('fit'))
        elif self.target.currentData()=='fit':self.target.setCurrentIndex(self.target.findData('offset'))

    def target_changed(self,*_):
        if self.busy():return
        kind=self.target.currentData();self.pre.side_tabs.setCurrentIndex(2);self.pre.channel_tabs.setCurrentIndex(1 if kind=='fit' else 0)
        if kind!='fit':self.pre.ctrl_level_target.setCurrentIndex(self.pre.ctrl_level_target.findData(kind))
        self.refresh()

    def refresh(self):
        channel=next((item for item in self.origin['config'].channels if item.name==self.name),None)
        if channel is None or self.editor.drag is not None:return
        rows=[];kind=self.target.currentData()
        if kind=='fit' and self.pre.preview_visibility['fit'].isChecked():
            rows=[('fit',i,a,b,str(i+1),.54) for i,(a,b) in enumerate(channel.fit_regions)]
        elif kind!='fit':
            for key,label in (('offset','Offset'),('baseline','Fitting Baseline')):
                spec=getattr(channel,key)
                if spec.method=='mean' and self.pre.preview_visibility[key].isChecked():rows.append((key,0,*spec.window,label,1.035))
        signature=(kind,tuple(rows))
        if signature==self.signature:return
        self.signature=signature;axis=self.dialog.axis;limits=(axis.get_xlim(),axis.get_ylim())
        for item in self.editor.regions:
            callback=item.pop('visibility_callback',None)
            if callback is not None:item['patch'].axes.callbacks.disconnect(callback)
            for artist in (item['patch'],item['text']):
                if artist.axes is not None:artist.remove()
        for handle in self.editor.handles:
            if handle.axes is not None:handle.remove()
        self.editor.clear((id(self.origin),self.name));self.editor.ax=axis
        # Remove copied overlays too: the interactive editor owns these artists now.
        for artist in list(axis.patches)+list(axis.texts)+list(axis.lines):
            if str(artist.get_gid()).startswith('processing-interval'):artist.remove()
        for key,index,a,b,label,y in rows:self.editor.add(axis,key,index,a,b,label,y)
        if self.pre.record() is self.origin and self.pre.channel() and self.pre.channel().name==self.name and self.editor.active and self.editor.active[0]=='fit' and self.editor.active[1]<self.pre.fit_list.count():
            self.pre.fit_list.setCurrentRow(self.editor.active[1])
        axis.set_xlim(limits[0]);axis.set_ylim(limits[1]);self.canvas.draw_idle()

    def edit_plot_interval(self,*args):
        if self.busy():return
        self.pre.edit_plot_interval(*args);self.refresh()
    def selected_span(self,*args,**kwargs):
        if self.busy():return
        self.pre.selected_span(*args,**kwargs);self.refresh()
    def remove_fit_region(self):
        if self.busy():return
        self.pre.remove_fit_region();self.refresh()


def install_popup_intervals(dialog):
    source=getattr(dialog.controller.canvas,'interval_editor',None)
    if source is None:return
    pre=source.workspace;indices=getattr(pre,'_preview_axis_indices',[])
    if 0 not in indices or pre.figure.axes[indices.index(0)] is not dialog.original:return
    dialog.interval_workspace=PopupIntervals(dialog,source)
