import time
import numpy as np
import pandas as pd
from PyQt5 import QtWidgets as W,QtCore
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result


def test_matrix_palette_below_plot_and_save_menu(view,app,tmp_path,monkeypatch):
    w,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);p.regions();deadline=time.monotonic()+15
    while p.worker.isRunning() and time.monotonic()<deadline:app.processEvents();time.sleep(.01)
    settle(app);overview=p.overview
    assert overview.color_controls.y()>=overview.matrix_canvas.geometry().bottom()
    assert overview.palette.count()==w.palette.count() and overview.palette.iconSize()==w.palette.iconSize()
    overview.auto_color.setChecked(False);overview.color_min.setValue(-.5);overview.color_max.setValue(.8);settle(app)
    assert overview.matrix_figure.axes[0].images[0].get_clim()==(-.5,.8)
    menu=overview.matrix_export_menu;menu.aboutToShow.emit();assert len(menu.actions())==3
    button=overview.matrix_toolbar.widgetForAction(overview.matrix_toolbar._actions['save_figure'])
    assert button.menu() is menu and button.popupMode()==W.QToolButton.InstantPopup
    for mode,index in [('csv',1),('image',0),('both',2)]:
        folder=tmp_path/mode;folder.mkdir();target=folder/('matrix.csv' if mode=='csv' else 'matrix.png')
        monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,path=target,**k:(str(path),'CSV (*.csv)' if mode=='csv' else 'PNG (*.png)'))
        menu.actions()[index].trigger()
        assert (folder/'matrix.png').exists()==(mode!='csv')
        assert (folder/'matrix.csv').exists()==(mode!='image')
        if mode!='image':
            exported=pd.read_csv(folder/'matrix.csv',index_col=0)
            np.testing.assert_allclose(exported,overview.matrix_frame,equal_nan=True)
            assert list(exported.columns)==list(overview.matrix_frame.columns)
    assert not errors,errors


def test_aligned_heatmap_save_menu_selected_channels_and_units(view,app,tmp_path,monkeypatch):
    w,pre,_,errors=view;w.set_project_mode('trials');w.analysis_done(aligned_result(pre));w.tabs.setCurrentWidget(w.pages['heat_tab']);w.export_unit.setCurrentText('min');settle(app)
    keys=list(w.result_checks);w.result_checks[keys[-1]].setChecked(False);settle(app)
    tables=w.heat_csv_tables();assert len(tables)==len(keys)-1
    first_key=next(iter(tables));np.testing.assert_allclose(tables[first_key].columns,w.result.channels[first_key].time/60)
    menu=w.heat_export_menu;menu.aboutToShow.emit();assert len(menu.actions())==3
    target=tmp_path/'heat.png';monkeypatch.setattr(W.QFileDialog,'getSaveFileName',lambda *a,**k:(str(target),'PNG (*.png)'))
    menu.actions()[2].trigger();assert target.is_file()
    files=list(tmp_path.glob('heat*.csv'));assert len(files)==len(tables)
    first=pd.read_csv(sorted(files)[0],index_col=0);np.testing.assert_allclose(first,tables[first_key],equal_nan=True)
    assert not errors,errors
