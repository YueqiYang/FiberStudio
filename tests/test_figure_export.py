import os
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import pytest
from PyQt5 import QtWidgets as W
from matplotlib.figure import Figure
from fiberstudio.figure_export import save_figure

@pytest.mark.parametrize('kind,suffix',[('PNG (*.png)','.png'),('SVG (*.svg)','.svg'),('PDF (*.pdf)','.pdf')])
def test_save_figure_formats(tmp_path,monkeypatch,kind,suffix):
    app=W.QApplication.instance() or W.QApplication([])
    target=tmp_path/'plot';monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *args:(str(target),kind))
    figure=Figure();figure.subplots().plot([0,1],[0,1],color='red')
    save_figure(None,figure,lambda zh,en:en,'plot')
    assert target.with_suffix(suffix).stat().st_size>100
