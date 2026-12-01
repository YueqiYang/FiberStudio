from PyQt5 import QtWidgets as W
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result

def test_heatmap_disabled_fields_reflect_actual_clims(view,app):
    w,pre,_,errors=view;w.set_project_mode('trials');w.analysis_done(aligned_result(pre));settle(app)
    assert w.auto_color.isChecked() and not w.color_min.isEnabled() and not w.color_max.isEnabled()
    limits=[image.get_clim() for ax in w.heat_fig.axes for image in ax.images]
    assert abs(w.color_min.value()-min(a for a,b in limits))<.0001
    assert abs(w.color_max.value()-max(b for a,b in limits))<.0001
    w.auto_color.setChecked(False);settle(app);assert w.color_min.isEnabled() and w.color_max.isEnabled()
    assert not errors

def test_auto_limits_update_blocks_signals(app):
    from matplotlib.figure import Figure
    from fiberstudio.color_limits import show_auto_limits
    fig=Figure();image=fig.subplots().imshow([[1,2],[3,4]],vmin=-1,vmax=1)
    low=W.QDoubleSpinBox();low.setRange(-100,100);high=W.QDoubleSpinBox();high.setRange(-100,100)
    calls=[];low.valueChanged.connect(calls.append);high.valueChanged.connect(calls.append)
    show_auto_limits(low,high,[image]);assert (low.value(),high.value())==(-1,1) and not calls
