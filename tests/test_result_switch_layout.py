from dataclasses import replace
from PyQt5 import QtCore
from test_multi_preview import view,app,settle
from test_aligned_analysis import aligned_result


def test_mean_switch_first_frame_has_settled_wrapped_controls(view,app,monkeypatch):
    window,pre,_,errors=view;window.language.setCurrentIndex(window.language.findData('en'));window.apply_fonts(16,10)
    window.resize(1150,850);window.set_project_mode('files');result=aligned_result(pre);template=next(iter(result.channels.values()))
    result.channels={f'{i}-key':replace(template,name=f'CH{i%4+1}-Ratio | processed',metric='dff' if i<4 else 'z') for i in range(8)}
    window._result_selection=['0-key','1-key'];window.analysis_done(result);settle(app)
    calls=[];draw=window.mean_canvas.draw
    def checked_draw():
        choices=window.result_choices_widget;settings=window.result_settings_widget
        assert settings.y()>choices.geometry().bottom()
        assert choices.geometry().bottom()<window.view_strip.height()
        calls.append(True);return draw()
    monkeypatch.setattr(window.mean_canvas,'draw',checked_draw)
    for key in ('table_tab','raw_tab','log_tab','heat_tab'):
        window.tabs.setCurrentWidget(window.pages[key]);settle(app);calls.clear()
        window.tabs.setCurrentWidget(window.pages['mean_tab'])
        assert window.result_choices_widget.geometry().bottom()<window.view_strip.height()
        for _ in range(4):app.processEvents()
        assert len(calls)<=2,(key,len(calls))
    assert not errors
