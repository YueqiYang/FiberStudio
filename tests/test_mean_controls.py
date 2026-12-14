from PyQt5 import QtGui,QtWidgets as W
from matplotlib.colors import to_hex
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result


def test_mean_and_sem_colors_survive_redraw_and_save(view,app,monkeypatch):
    window,pre,_,errors=view;window.set_project_mode('trials');window.analysis_done(aligned_result(pre));settle(app)
    ax=window.mean_fig.axes[0];key=ax._channel_key
    line=next(line for line in ax.lines if line.get_gid()=='alignment-mean');line.set_color('#ffaa00')
    band=next(band for band in ax.collections if band.get_gid()=='alignment-sem');band.set_facecolor('#ff0000')
    window.mean_canvas.draw();assert to_hex(ax.get_legend().legend_handles[0].get_color())=='#ffaa00'
    window.individual.setChecked(False);settle(app)
    assert window._result_styles[key]['mean_color']=='#ffaa00' and window._result_styles[key]['sem_color']=='#ff0000'
    window.show_mean.setChecked(False);settle(app)
    assert not any(line.get_gid()=='alignment-mean' and line.get_visible() for line in window.mean_fig.axes[0].lines)
    window.show_mean.setChecked(True);window.show_sem.setChecked(False);settle(app)
    assert not any(band.get_visible() for band in window.mean_fig.axes[0].collections)
    window.show_sem.setChecked(True);settle(app)
    assert not hasattr(window,'sem_color_button')
    from fiberstudio.figure_editor import edit_figure
    from matplotlib.backends.qt_editor import _formlayout
    captured={}
    monkeypatch.setattr(_formlayout,'fedit',lambda data,**kwargs:captured.update(data=data,apply=kwargs['apply']))
    edit_figure(window.mean_fig.axes[0],window.mean_canvas.toolbar)
    data=captured['data']
    curves=next(group for group in data if group[1]=='Curves')[0]
    assert curves[-1][0][1][0]=='Fill color'
    assert curves[-1][0][2][0]=='Opacity (%)'
    values=[]
    def fields(form):return [(value[0] if isinstance(value,list) else value) for label,value in form if label is not None]
    for form,title,_ in data:
        values.append(fields(form) if title=='Axes' else [fields(item[0]) for item in form])
    values[next(i for i,group in enumerate(data) if group[1]=='Curves')][-1][1]='#cc44aa'
    values[next(i for i,group in enumerate(data) if group[1]=='Curves')][-1][2]=50
    captured['apply'](values);window.individual.setChecked(True);settle(app)
    assert to_hex(window.mean_fig.axes[0].collections[0].get_facecolor()[0])=='#cc44aa'
    assert window.view_settings()['mean_styles'][key]['sem_color']=='#cc44aa'
    assert not errors


def test_mean_sem_inherit_channel_colors_and_individuals_stay_grey():
    import numpy as np
    from types import SimpleNamespace
    from fiberstudio.plots import mean_figure
    for name,color in [('CH1-410','#1c4bb0'),('CH1-470','#248d45'),('CH1-Ratio','#000000')]:
        channel=SimpleNamespace(name=name,metric='dff',time=np.arange(3.),matrix=np.array([[1.,2.,3.],[2.,3.,4.]]),mean=np.array([1.5,2.5,3.5]),sem=np.ones(3)*.1,labels=['1','2'])
        figure=mean_figure(channel);ax=figure.axes[0]
        mean=next(line for line in ax.lines if line.get_gid()=='alignment-mean')
        assert to_hex(mean.get_color())==color
        assert to_hex(ax.collections[0].get_facecolor()[0])==color
        assert all(to_hex(line.get_color())=='#a9b3bd' for line in ax.lines[:2])
        custom=mean_figure(channel,mean_color='#ffaa00',sem_color='#ff0000').axes[0]
        assert to_hex(next(line for line in custom.lines if line.get_gid()=='alignment-mean').get_color())=='#ffaa00'
        assert to_hex(custom.collections[0].get_facecolor()[0])=='#ff0000'

def test_sem_editor_separate_opacity_and_live_composite_preview(app):
    import numpy as np
    from types import SimpleNamespace
    from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
    from fiberstudio.plots import mean_figure
    from fiberstudio.figure_editor import edit_figure
    from matplotlib.backends.qt_editor import _formlayout as form
    channel=SimpleNamespace(name='CH1-410',metric='dff',time=np.arange(3.),matrix=np.array([[1.,2.,3.]]),mean=np.array([1.,2.,3.]),sem=np.ones(3)*.1,labels=['1'])
    figure=mean_figure(channel);canvas=FigureCanvasQTAgg(figure);toolbar=NavigationToolbar2QT(canvas,None)
    edit_figure(figure.axes[0],toolbar);dialog=toolbar._fedit_dialog;app.processEvents()
    bandform=next(w for w in dialog.findChildren(form.FormWidget) if [item[0] for item in w.data]==['Label','Fill color','Opacity (%)'])
    color=bandform.widgets[1];opacity=bandform.widgets[2];preview=bandform.findChild(W.QLabel,'bandColorPreview')
    color.lineedit.setText('#0000ff');opacity.setValue(50)
    assert preview.text()=='#8080ff'
    opacity.setValue(0);assert preview.text()=='#ffffff'
    opacity.setValue(100);assert preview.text()=='#0000ff'
    opacity.setValue(25);dialog.apply()
    band=figure.axes[0].collections[0]
    assert to_hex(band.get_facecolor()[0])=='#0000ff' and abs(band.get_facecolor()[0][3]-.25)<1e-10
    dialog.close();toolbar.close();canvas.close()


def test_default_styles_do_not_override_channel_inheritance_in_project(view,app):
    window,pre,_,errors=view;window.set_project_mode('trials');window.analysis_done(aligned_result(pre));settle(app)
    window.capture_result_styles();assert not window._result_styles
    state=window.session_snapshot();keys=list(window.result.channels)
    state['view']['mean_styles']={key:dict(mean_color='#405f80',sem_color='#405f80',mean_alpha=1.,sem_alpha=.13) for key in keys}
    state['view'].pop('mean_styles_version',None)
    window.restore_project(state);settle(app)
    from fiberstudio.core import preview_color
    for ax in window.mean_fig.axes:
        key=ax._channel_key;color=preview_color(None,window.result.channels[key].name) or '#405f80'
        line=next(line for line in ax.lines if line.get_gid()=='alignment-mean')
        assert to_hex(line.get_color())==color
        assert to_hex(ax.collections[0].get_facecolor()[0])==color
    assert not errors
