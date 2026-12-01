from PyQt5 import QtWidgets as W
from test_multi_preview import view,app,settle


def test_interval_and_region_all_channels_bulk_selection(view,app):
    _,pre,_,errors=view;stats=pre.statistics;stats.refresh_channels()
    assert stats.all_channels.isChecked()
    stats.all_channels.setChecked(False);assert not any(box.isChecked() for box in stats.checks.values())
    stats.all_channels.setChecked(True);assert all(box.isChecked() for box in stats.checks.values())
    next(iter(stats.checks.values())).setChecked(False)
    assert not stats.all_channels.isChecked() and any(box.isChecked() for box in stats.checks.values())
    pre.tabs.setCurrentWidget(pre.research);p=pre.research;p.tabs.setCurrentIndex(3);settle(app)
    p.correlation_all.setChecked(False);assert not any(box.isChecked() for box in p.correlation_checks.values())
    p.correlation_all.setChecked(True);assert all(box.isChecked() for box in p.correlation_checks.values())
    next(iter(p.correlation_checks.values())).setChecked(False)
    assert not p.correlation_all.isChecked() and any(box.isChecked() for box in p.correlation_checks.values())
    assert not errors


def test_channel_strip_recomputes_height_on_font_change_without_resize(app):
    from fiberstudio.display import WrappingChannelChoices
    widget=WrappingChannelChoices();layout=widget.layout()
    for i in range(12):layout.addWidget(W.QCheckBox(f'CH{i+1}-470 | ΔF/F0'))
    widget.resize(420,40);widget.show();settle(app);before=widget.height()
    font=widget.font();font.setPixelSize(22);widget.setFont(font);settle(app)
    assert widget.height()>before
    assert all(item.widget().geometry().bottom()<widget.height() for item in [layout.itemAt(i) for i in range(layout.count())])
    widget.close();widget.deleteLater();settle(app)
