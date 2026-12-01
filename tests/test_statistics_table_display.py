import pytest
from test_multi_preview import view,app,settle
from fiberstudio.pretreat_stats import COLUMNS


def test_result_order_and_legacy_duration(view):
    import pandas as pd
    _,pre,_,_=view
    assert COLUMNS[COLUMNS.index('window')+1:COLUMNS.index('window')+4]==['start_s','end_s','duration_s']
    assert COLUMNS[COLUMNS.index('event_code')-1]=='event_number'
    row={c:None for c in COLUMNS if c!='duration_s'};row.update(start_s=-5,end_s=15)
    pre.record()['statistics']=pd.DataFrame([row]);pre.statistics.render()
    assert pre.statistics.frame.iloc[0]['duration_s']==20


@pytest.mark.parametrize('font_size',[12,16])
def test_interval_table_leaves_room_for_header_and_rows(view,app,font_size):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData('en'))
    window.apply_fonts(font_size,10);pre.tabs.setCurrentWidget(pre.research);stats=pre.statistics
    for count in (1,3):
        while stats.windows.rowCount()<count:stats.add_window()
        stats.update_window_height();settle(app)
        assert stats.windows.viewport().height()>=sum(stats.windows.rowHeight(i) for i in range(count))
    assert 'Total AUC' in stats.table.horizontalHeaderItem(stats.frame.columns.get_loc('auc')).text()
    assert COLUMNS.index('auc')<COLUMNS.index('sd')
    assert not errors,errors


def test_interval_table_grows_and_shrinks_exactly_one_row(view,app):
    _,pre,_,_=view;stats=pre.statistics;pre.tabs.setCurrentWidget(pre.research);settle(app)
    stats.update_window_height();settle(app)
    for _ in range(5):
        previous=stats.windows.height();stats.add_window();settle(app)
        assert stats.windows.height()-previous==stats.windows.rowHeight(stats.windows.rowCount()-1)
    for _ in range(5):
        index=stats.windows.rowCount()-1;height=stats.windows.rowHeight(index);previous=stats.windows.height()
        stats.windows.setCurrentCell(index,0);stats.remove_window();settle(app)
        assert previous-stats.windows.height()==height
