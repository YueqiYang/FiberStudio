import os,json
os.environ.setdefault('QT_QPA_PLATFORM','offscreen')
import numpy as np
import pytest
from PyQt5 import QtCore,QtWidgets as W
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg,NavigationToolbar2QT
from matplotlib.backend_bases import MouseEvent
from fiberstudio.plot_cursors import CursorManager,visible_y_bounds
from fiberstudio.cursor_fields import CursorValueSpinBox
from fiberstudio.time_display import format_time,TimeLocator,apply_time_display

@pytest.fixture(scope='module')
def app():
    application=W.QApplication.instance() or W.QApplication([])
    yield application

@pytest.fixture
def view(app):
    figure=Figure(figsize=(7,5));canvas=FigureCanvasQTAgg(figure);axes=figure.subplots(2,1,sharex=True)
    for ax in axes:ax.plot(np.arange(101.),np.arange(101.));ax.set_xlabel('Time (s)')
    toolbar=NavigationToolbar2QT(canvas,None);manager=CursorManager(canvas,toolbar)
    manager.set_context('test',axis_keys=['raw:A','final:A']);canvas.draw();app.processEvents()
    yield canvas,axes,manager
    manager.release_drag();manager.clear_artists();app.processEvents();figure.clear();toolbar.close();canvas.close();toolbar.deleteLater();canvas.deleteLater()
    W.QApplication.sendPostedEvents(None,QtCore.QEvent.DeferredDelete);app.processEvents()


def test_fetch_cursor_limits_and_horizontal_target(view):
    canvas,axes,manager=view
    for n in range(10):assert manager.fetch('v',n) and manager.fetch('h',n)
    assert len(manager.state()['v'])==len(manager.state()['h'])==10
    assert not manager.fetch('v',10)
    assert all(r['axis']=='raw:A' for r in manager.state()['h'].values())
    manager.set_context('other',axis_keys=['raw:A'],time_view=False);assert not manager.fetch('v',0)


def test_mouse_fetch_and_canonical_seconds_across_display_units(view):
    canvas,axes,manager=view;manager.set_context('test',60,'min',['raw:A','final:A'])
    x,y=axes[0].transData.transform((25,20));event=MouseEvent('motion_notify_event',canvas,x,y);manager.motion(event)
    expected=axes[0].transData.inverted().transform((event.x,event.y))[0]*60
    manager.fetch('v',2);assert manager.state()['v']['2']['value']==pytest.approx(expected)
    before=axes[0].get_xlim();manager.set_context('test',1,'hh:mm:ss',['raw:A','final:A']);manager.render()
    assert manager.state()['v']['2']['value']==pytest.approx(expected);assert axes[0].get_xlim()==before


def test_cursor_drag_and_one_shot_input_assignment(view):
    canvas,axes,manager=view;manager.fetch('v',1);canvas.draw();value=manager.state()['v']['1']['value']
    field=CursorValueSpinBox(manager.entries,'v');field.setRange(-1e6,1e6);field.setDecimals(6)
    menu=W.QMenu();field.populate_cursor_menu(menu);menu.actions()[0].trigger();assigned=field.value()
    x,y=axes[0].transData.transform((value,40));manager.press(MouseEvent('button_press_event',canvas,x,y,button=1))
    manager.motion(MouseEvent('motion_notify_event',canvas,x+35,y,button=1));manager.release(MouseEvent('button_release_event',canvas,x+35,y,button=1))
    assert manager.state()['v']['1']['value']>value and field.value()==assigned
    field.deleteLater();menu.deleteLater()


def test_zoom_anchors_history_and_visible_y_optimization(view):
    canvas,axes,manager=view;axes[0].set_xlim(0,100);manager.zoom_x(.5,'left');np.testing.assert_allclose(axes[0].get_xlim(),[0,50])
    manager.zoom_x(.5,'center');np.testing.assert_allclose(axes[0].get_xlim(),[12.5,37.5])
    manager.toolbar.back();np.testing.assert_allclose(axes[0].get_xlim(),[0,50])
    axes[0].set_xlim(20,30);axes[0].set_ylim(-1000,1000);manager.optimize_y()
    assert 19<axes[0].get_ylim()[0]<20 and 30<axes[0].get_ylim()[1]<31
    assert visible_y_bounds(axes[0])==pytest.approx((20,30))


def test_cursor_state_json_roundtrip_and_invalid_ids(view):
    _,_,manager=view;manager.fetch('v',0);manager.fetch('h',9)
    state=json.loads(json.dumps(manager.snapshot()));expected=manager.state()['v']['0']['value']
    state['test']['v']['99']=dict(value=1);state['test']['h']['2']=dict(value=float('nan'),axis='raw:A')
    manager.restore(state);assert manager.state()['v']['0']['value']==expected
    assert '99' not in manager.state()['v'] and '2' not in manager.state()['h']


def test_cursor_numbers_are_reused_and_horizontal_follows_pointer_subplot(view):
    canvas,axes,manager=view
    for axis,key,value in ((axes[0],'raw:A',30),(axes[1],'final:A',65)):
        x,y=axis.transData.transform((40,value));manager.last_mouse=MouseEvent('motion_notify_event',canvas,x,y)
        assert manager.fetch('h',3)
        assert set(manager.state()['h'])=={'3'} and manager.state()['h']['3']['axis']==key
        assert all(item['ax'] is axis for item in manager.artists if item['direction']=='h')
        assert manager.fetch('v',2)
        assert set(manager.state()['v'])=={'2'}
        assert sum(item['direction']=='v' for item in manager.artists)==2


@pytest.mark.parametrize('seconds,expected',[(0,'00:00:00'),(65,'00:01:05'),(-65,'-00:01:05'),(3661.25,'01:01:01.25'),(3599.9999,'01:00:00'),(.125,'00:00:00.125'),(90000,'25:00:00')])
def test_hms_duration_format(seconds,expected):assert format_time(seconds,'hh:mm:ss')==expected


def test_time_locators_convert_without_changing_data(view):
    _,axes,_=view;original=axes[0].lines[0].get_xydata().copy();axes[0].set_xlim(0,120)
    apply_time_display(axes,'min',force=True)
    assert axes[0].xaxis.get_major_formatter()(60,0)=='1'
    np.testing.assert_array_equal(axes[0].lines[0].get_xydata(),original)
    ticks=TimeLocator('hh:mm:ss',1).tick_values(0,3600);assert 600 in ticks and 3600 in ticks


@pytest.mark.parametrize('text,unit,expected',[('34:55.9','hh:mm:ss',2095.9),('01:02:03.5','hh:mm:ss',3723.5),('1234.5','ms',1.2345),('1.5','min',90),('.5','h',1800)])
def test_cursor_position_units(text,unit,expected):
    from fiberstudio.time_display import parse_time
    assert parse_time(text,unit)==pytest.approx(expected)


@pytest.mark.parametrize('text',['1:99:00','1:60','bad','NaN','1:2:3:4'])
def test_invalid_hms_positions_are_rejected(text):
    from fiberstudio.time_display import parse_time
    with pytest.raises(ValueError):parse_time(text,'hh:mm:ss')


def test_set_position_uses_display_units_without_mutating_views(view):
    _,axes,manager=view;manager.fetch('v',1);before=axes[0].get_xlim()
    manager.set_context('test',1,'min',['raw:A','final:A']);manager.set_position('v',1,'2.5')
    assert manager.state()['v']['1']['value']==150 and axes[0].get_xlim()==before


def test_boundary_tooltip_refresh_preserves_live_binding(app):
    from types import SimpleNamespace
    from fiberstudio.statistics_ui import StatisticsPanel
    table=W.QTableWidget(1,3)
    for column in (1,2):table.setItem(0,column,W.QTableWidgetItem('10'))
    bindings={(0,1):dict(number=2)}
    table.cellChanged.connect(lambda row,column:bindings.pop((row,column),None))
    panel=SimpleNamespace(windows=table,cursor_bindings=bindings,tx=lambda zh,en:en)
    StatisticsPanel.update_binding_tooltips(panel)
    assert (0,1) in bindings and 'V2' in table.item(0,1).toolTip()
    table.item(0,1).setText('11')
    assert (0,1) not in bindings
    table.deleteLater()


def test_level_shade_selection_over_an_active_bleaching_interval(view):
    from types import SimpleNamespace
    from fiberstudio.interval_editor import IntervalEditor
    canvas,axes,_=view
    workspace=SimpleNamespace(canvas=canvas,fit_list=W.QListWidget(),side_tabs=W.QTabWidget(),channel_tabs=W.QTabBar(),ctrl_level_target=W.QComboBox(),busy=lambda:False)
    editor=IntervalEditor(workspace);editor.clear('test')
    editor.add(axes[0],'fit',0,0,100,'1',.54)
    editor.add(axes[0],'baseline',0,20,40,'Fitting Baseline',.9)
    canvas.draw();editor.select('fit',0)
    px,py=axes[0].transData.transform((30,50))
    assert editor.pick(MouseEvent('button_press_event',canvas,px,py,button=1))['key']=='baseline'
    px,py=axes[0].transData.transform((70,50))
    assert editor.pick(MouseEvent('button_press_event',canvas,px,py,button=1))['key']=='fit'
    region=editor.regions[1]
    assert region['text'].get_position()[1]>1 and not region['text'].get_clip_on()
    editor.deselect()

def test_vertical_cursor_uses_single_top_label(view):
    canvas,axes,manager=view;manager.fetch('v',2);canvas.draw()
    for item in manager.artists:
        if item['direction']=='v' and item['number']==2:
            assert len(item['labels'])==2
            assert item['labels'][-1].get_text().startswith('2  x=')
            assert not item['labels'][-1].get_clip_on()

def test_vertical_cursor_bottom_number_does_not_cover_time_ticks(view):
    canvas,axes,manager=view;manager.fetch('v',1);canvas.draw()
    for item in manager.artists:
        if item['direction']!='v':continue
        bottom=item['labels'][0].get_window_extent(canvas.get_renderer())
        assert bottom.y0>item['ax'].bbox.y0
        for tick in item['ax'].get_xticklabels():
            if tick.get_visible():assert not bottom.overlaps(tick.get_window_extent(canvas.get_renderer()))
