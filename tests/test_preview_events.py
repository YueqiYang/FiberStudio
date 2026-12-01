import numpy as np
from test_multi_preview import view,app,settle


def event_artists(panel,kind):
    return [[a for a in (ax.lines if kind=='line' else ax.texts) if a.get_gid()=='event-'+kind] for ax in panel.figure.axes]


def test_event_switches_on_each_subplot_and_do_not_change_data(view,app):
    _,pre,multi,errors=view
    record=pre.record();frame=record['frame'];frame.loc[20:21,'Events']=1;frame.loc[60:61,'Events']=2
    before=record['result'].copy(deep=True)
    for panel,checkbox in ((pre,pre.show_events),(multi,multi.show_events)):
        pre.tabs.setCurrentWidget(pre.preview if panel is pre else multi)
        checkbox.setChecked(True);settle(app);panel.canvas.draw()
        assert all(len(lines)==2 for lines in event_artists(panel,'line'))
        assert all(len(labels)==2 for labels in event_artists(panel,'label'))
        colors=[line.get_color() for line in event_artists(panel,'line')[0]]
        assert colors[0]!=colors[1]
        checkbox.setChecked(False);settle(app)
        assert not any(event_artists(panel,'line'))
    assert record['result'].equals(before)
    assert not errors
