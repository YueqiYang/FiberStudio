import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.backend_bases import MouseEvent,NavigationToolbar2
from fiberstudio.plot_navigation import PlotNavigation


def setup():
    fig=Figure(figsize=(8,6));canvas=FigureCanvasAgg(fig);axes=fig.subplots(2,1,sharex=True)
    for ax in axes:ax.plot([0,100],[1,10])
    canvas.draw();nav=PlotNavigation(canvas,NavigationToolbar2(canvas));nav.attach(axes,{},['raw','final'])
    return fig,canvas,axes,nav


def wheel(canvas,ax,direction):
    x,y=(ax.bbox.x0+ax.bbox.width*.4,ax.bbox.y0-8) if direction=='x' else (ax.bbox.x0-8,ax.bbox.y0+ax.bbox.height*.4)
    return MouseEvent('scroll_event',canvas,x,y,button='up',step=1)


def test_axis_wheel_only_changes_requested_direction_and_shared_time():
    fig,canvas,axes,nav=setup();x=axes[0].get_xlim();y=axes[0].get_ylim()
    nav.scroll(wheel(canvas,axes[1],'x'))
    assert np.ptp(axes[0].get_xlim())<np.ptp(x);np.testing.assert_allclose(axes[0].get_ylim(),y)
    np.testing.assert_allclose(axes[0].get_xlim(),axes[1].get_xlim())
    x=axes[0].get_xlim();nav.scroll(wheel(canvas,axes[0],'y'))
    assert np.ptp(axes[0].get_ylim())<np.ptp(y);np.testing.assert_allclose(axes[0].get_xlim(),x)
    nav.toolbar.home();np.testing.assert_allclose(axes[0].get_ylim(),y)


def test_axis_wheel_supports_log_inverted_and_ignores_outside():
    _,canvas,axes,nav=setup();ax=axes[0];ax.set_yscale('log');ax.set_ylim(100,1);canvas.draw()
    nav.scroll(wheel(canvas,ax,'y'));assert ax.get_ylim()[0]>ax.get_ylim()[1] and ax.get_ylim()[1]>0
    before=ax.get_xlim();nav.scroll(MouseEvent('scroll_event',canvas,1,1,button='up',step=1));assert ax.get_xlim()==before


def test_channel_name_is_not_y_zoom_but_tick_labels_are():
    _,canvas,axes,nav=setup();ax=axes[0]
    ax.set_ylabel('CH1-410\nFinal signal',rotation=0,labelpad=65)
    canvas.draw();renderer=canvas.get_renderer()
    box=ax.yaxis.label.get_window_extent(renderer);before=ax.get_ylim()
    event=MouseEvent('scroll_event',canvas,*box.get_points().mean(axis=0),button='up',step=1)
    assert nav.hit(event)==(None,None)
    nav.scroll(event);assert ax.get_ylim()==before
    label=next(t for t in ax.get_yticklabels() if ax.bbox.y0<t.get_window_extent(renderer).y0<ax.bbox.y1)
    box=label.get_window_extent(renderer)
    nav.scroll(MouseEvent('scroll_event',canvas,*box.get_points().mean(axis=0),button='up',step=1))
    assert np.ptp(ax.get_ylim())<np.ptp(before)


def test_view_is_preserved_when_arming_redrawing_but_resets_for_new_file():
    fig,canvas,axes,nav=setup();nav.key=('file1','channel1')
    axes[0].set_xlim(20,40);axes[0].set_ylim(2,3)
    views=nav.prepare(('file1','channel1'));fig.clear();new=fig.subplots(2,1,sharex=True)
    for ax in new:ax.plot([0,100],[1,10])
    nav.attach(new,views,['raw','different final metric']);np.testing.assert_allclose(new[0].get_xlim(),[20,40]);np.testing.assert_allclose(new[0].get_ylim(),[2,3])
    assert nav.prepare(('file2','channel1'))=={}


def test_right_drag_pans_without_consuming_left_selection():
    _,canvas,axes,nav=setup();ax=axes[0];x,y=ax.bbox.x0+50,ax.bbox.y0+50
    before=ax.get_xlim()
    nav.press(MouseEvent('button_press_event',canvas,x,y,button=1));assert nav.pan is None
    nav.press(MouseEvent('button_press_event',canvas,x,y,button=3))
    nav.motion(MouseEvent('motion_notify_event',canvas,x+30,y,button=3));nav.release(MouseEvent('button_release_event',canvas,x+30,y,button=3))
    assert nav.pan is None and ax.get_xlim()!=before
