"""Small axis editors, reached by double-clicking labels, ticks or spines."""
import numpy as np
from PyQt5 import QtCore,QtWidgets as W


def axis_target(canvas,event):
    if event.x is None or event.y is None:return None
    renderer=canvas.get_renderer();margin=6*canvas.devicePixelRatioF()
    for ax in reversed(canvas.figure.axes):
        if not ax.get_visible() or not ax.axison:continue
        for direction,axis in (('x',ax.xaxis),('y',ax.yaxis)):
            label=axis.label
            if label.get_visible() and label.get_text() and label.get_window_extent(renderer).contains(event.x,event.y):return ax,direction,'label'
    for ax in reversed(canvas.figure.axes):
        if not ax.get_visible() or not ax.axison:continue
        for direction,axis in (('x',ax.xaxis),('y',ax.yaxis)):
            for tick in axis.get_major_ticks()+axis.get_minor_ticks():
                for label in (tick.label1,tick.label2):
                    if label.get_visible() and label.get_text() and label.get_window_extent(renderer).contains(event.x,event.y):return ax,direction,'range'
            for name in (('bottom','top') if direction=='x' else ('left','right')):
                spine=ax.spines.get(name)
                if spine is None or not spine.get_visible():continue
                box=spine.get_path().transformed(spine.get_transform()).get_extents()
                if box.x0-margin<=event.x<=box.x1+margin and box.y0-margin<=event.y<=box.y1+margin:return ax,direction,'range'
    return None


def edit_axis_at(canvas,toolbar,event):
    target=axis_target(canvas,event)
    if target is None:return False
    ax,direction,kind=target;parent=canvas.window()
    host=parent;zh=getattr(host,'lang','zh')=='zh'
    if kind=='label':
        axis=ax.xaxis if direction=='x' else ax.yaxis
        text,ok=W.QInputDialog.getText(parent,'修改轴标题' if zh else 'Edit axis title','轴标题' if zh else 'Axis title',text=getattr(axis.label,'_fiber_full_label',axis.label.get_text()))
        if ok:
            (ax.set_xlabel if direction=='x' else ax.set_ylabel)(text);canvas.draw_idle()
        return True
    dialog=W.QDialog(parent);dialog.setWindowTitle(('显示范围 · ' if zh else 'Display range · ')+direction.upper())
    form=W.QFormLayout(dialog);limits=ax.get_xlim() if direction=='x' else ax.get_ylim()
    fields=[W.QLineEdit(format(value,'.15g')) for value in limits]
    for caption,field in zip(('起点' if zh else 'Start','终点' if zh else 'End'),fields):form.addRow(caption,field)
    error=W.QLabel();error.setWordWrap(True);error.setStyleSheet('color: #ae5060');form.addRow(error)
    buttons=W.QDialogButtonBox(W.QDialogButtonBox.Ok|W.QDialogButtonBox.Cancel);form.addRow(buttons)
    def accept():
        try:
            values=[float(field.text()) for field in fields]
            if not np.isfinite(values).all() or values[0]==values[1]:raise ValueError()
            scale=ax.get_xscale() if direction=='x' else ax.get_yscale()
            if scale=='log' and min(values)<=0:raise ValueError()
        except ValueError:
            error.setText('请输入不同的有效数值；对数轴必须为正。' if zh else 'Enter distinct finite values; log axes require positive values.');return
        if not toolbar._nav_stack():toolbar.push_current()
        (ax.set_xlim if direction=='x' else ax.set_ylim)(values);toolbar.push_current();canvas.draw_idle();dialog.accept()
    buttons.accepted.connect(accept);buttons.rejected.connect(dialog.reject)
    dialog.exec_();return True
