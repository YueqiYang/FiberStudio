from types import SimpleNamespace
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from PyQt5 import QtWidgets as W
from fiberstudio.axis_editor import axis_target,edit_axis_at
from test_multi_preview import app

def test_axis_double_click_range_title_and_validation(app,monkeypatch):
    figure=Figure();canvas=FigureCanvasQTAgg(figure);toolbar=NavigationToolbar2QT(canvas,None)
    ax,other=figure.subplots(2,1,sharex=True);ax.plot([0,1],[2,3]);other.plot([0,1],[3,4]);ax.set_ylabel('Signal');other.set_xlabel('Time (s)');canvas.resize(800,600);canvas.draw()
    def point(artist):
        box=artist.get_window_extent(canvas.get_renderer());return SimpleNamespace(x=(box.x0+box.x1)/2,y=(box.y0+box.y1)/2)
    label=point(ax.yaxis.label);assert axis_target(canvas,label)==(ax,'y','label')
    monkeypatch.setattr(W.QInputDialog,'getText',lambda *a,**k:('Custom signal',True));assert edit_axis_at(canvas,toolbar,label);assert ax.get_ylabel()=='Custom signal'
    edge=SimpleNamespace(x=(other.bbox.x0+other.bbox.x1)/2,y=other.bbox.y0)
    assert axis_target(canvas,edge)==(other,'x','range')
    def accept(dialog):
        fields=dialog.findChildren(W.QLineEdit);buttons=dialog.findChild(W.QDialogButtonBox)
        for field in fields:field.setText('nan')
        buttons.accepted.emit();assert dialog.result()!=W.QDialog.Accepted
        fields[0].setText('-2.5');fields[1].setText('8.25');buttons.accepted.emit();return dialog.result()
    monkeypatch.setattr(W.QDialog,'exec_',accept);edit_axis_at(canvas,toolbar,edge)
    assert other.get_xlim()==(-2.5,8.25) and ax.get_xlim()==(-2.5,8.25)
    canvas.draw();tick=next(label for label in other.get_xticklabels() if label.get_visible() and label.get_text())
    assert axis_target(canvas,point(tick))==(other,'x','range')
    inside=SimpleNamespace(x=other.bbox.x0+other.bbox.width*.4,y=other.bbox.y0+other.bbox.height*.4)
    assert axis_target(canvas,inside) is None
    canvas.close();toolbar.close()
