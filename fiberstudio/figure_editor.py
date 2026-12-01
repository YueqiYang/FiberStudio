"""Add fill-band colors to Matplotlib's existing Figure options / Curves editor."""
import copy
from types import MethodType
from matplotlib.colors import to_hex,to_rgba
from matplotlib.collections import PolyCollection
from PyQt5 import QtWidgets as W


def edit_figure(axes,parent=None):
    from matplotlib.backends.qt_editor import figureoptions
    original_edit=figureoptions.figure_edit
    bands=[item for item in axes.collections if isinstance(item,PolyCollection) and len(item.get_facecolor())]
    if not bands:return original_edit(axes,parent)
    form=figureoptions._formlayout;original_fedit=form.fedit
    def fedit(data,*args,**kwargs):
        group=next((i for i,item in enumerate(data) if item[1]=='Curves'),None)
        had_curves=group is not None
        if not had_curves:group=1;data.insert(group,([], 'Curves',''))
        count=len(data[group][0]);apply=kwargs['apply']
        for index,band in enumerate(bands):
            label=band.get_label()
            if label.startswith('_'):label=f'Filled band {index+1}'
            rgba=to_rgba(band.get_facecolor()[0],band.get_alpha())
            data[group][0].append(([('Label',label),('Fill color',to_hex(rgba)),('Opacity (%)',round(rgba[3]*100))],label,''))
        def apply_with_bands(values):
            values=copy.deepcopy(values);entries=values[group]
            updates=[(band,entry[0],to_rgba(to_hex(entry[1]),max(0,min(100,entry[2]))/100)) for band,entry in zip(bands,entries[count:])]
            for band,label,color in updates:band.set_label(label);band.set_alpha(None);band.set_facecolor(color)
            if had_curves:values[group]=entries[:count]
            else:values.pop(group)
            apply(values)
        kwargs['apply']=apply_with_bands
        result=original_fedit(data,*args,**kwargs)
        owner=kwargs.get('parent')
        dialog=getattr(owner,'_fedit_dialog',None)
        if dialog is not None:
            for widget in dialog.findChildren(form.FormWidget):
                labels=[item[0] for item in widget.data]
                if labels!=['Label','Fill color','Opacity (%)']:continue
                color=widget.widgets[1];opacity=widget.widgets[2];opacity.setRange(0,100)
                preview=W.QLabel();preview.setObjectName('bandColorPreview');preview.setMinimumHeight(30)
                widget.formlayout.addRow('Preview on plot background',preview)
                def refresh(*_,color=color,opacity=opacity,preview=preview):
                    try:
                        rgb=to_rgba(color.text())[:3];alpha=opacity.value()/100
                        background=axes.get_facecolor()[:3]
                        composite=to_hex(tuple(alpha*c+(1-alpha)*b for c,b in zip(rgb,background)))
                        preview.setText(composite);preview.setStyleSheet(f'background-color: {composite}; color: '+('#000000' if sum(to_rgba(composite)[:3])>1.5 else '#ffffff')+'; border: 1px solid #a0a0a0; padding: 4px;')
                    except ValueError:preview.setText('Invalid color')
                color.lineedit.textChanged.connect(refresh);opacity.valueChanged.connect(refresh);refresh()
        return result
    # figure_edit builds the nonmodal form synchronously; restore the factory immediately.
    form.fedit=fedit
    try:return original_edit(axes,parent)
    finally:form.fedit=original_fedit


def install_band_editor(toolbar):
    if getattr(toolbar,'_fiber_band_editor',False):return
    def edit(self):
        axes=self.canvas.figure.get_axes()
        if not axes:return
        if len(axes)==1:axis=axes[0]
        else:
            labels=[ax.get_title(loc='left') or ax.get_title() or ax.get_ylabel() or f'Axes {i+1}' for i,ax in enumerate(axes)]
            labels=[f'{i+1}. {label}' for i,label in enumerate(labels)]
            label,ok=W.QInputDialog.getItem(self.canvas.window(),'Figure options','Select axes:',labels,0,False)
            if not ok:return
            axis=axes[labels.index(label)]
        return edit_figure(axis,self)
    toolbar.edit_parameters=MethodType(edit,toolbar)
    action=getattr(toolbar,'_actions',{}).get('edit_parameters')
    if action is not None:
        action.triggered.disconnect();action.triggered.connect(toolbar.edit_parameters)
    toolbar._fiber_band_editor=True
