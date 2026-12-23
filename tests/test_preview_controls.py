from PyQt5 import QtCore,QtWidgets as W
from fiberstudio.pretreat import Channel
from fiberstudio.multi_preview import default_preview_order
from test_multi_preview import view,app,settle


def test_panel_and_overlay_visibility_preserves_cursors(view,app):
    _,pre,_,errors=view;pre.tabs.setCurrentWidget(pre.preview);pre.draw();settle(app)
    assert all(ax.get_xticklabels() and any(label.get_visible() for label in ax.get_xticklabels()) for ax in pre.figure.axes)
    cursor=pre.canvas.cursors;cursor.fetch('v',1);cursor.fetch('h',1);settle(app)
    saved=cursor.snapshot()
    pre.preview_visibility['v'].setChecked(False);settle(app)
    assert cursor.snapshot()==saved and all(item['direction']!='v' for item in cursor.artists)
    pre.preview_visibility['v'].setChecked(True);settle(app)
    assert any(item['direction']=='v' for item in cursor.artists)
    pre.preview_visibility['raw'].setChecked(False);settle(app)
    assert len(pre.figure.axes)==2 and pre.interval_editor.regions==[]
    assert pre.figure.axes[0].get_ylabel()=='漂白矫正后'
    pre.preview_visibility['bleach'].setChecked(False);pre.preview_visibility['final'].setChecked(False);settle(app)
    assert len(pre.figure.axes)==1 and not pre.figure.axes[0].axison
    pre.arm_selection('offset');settle(app)
    assert pre.preview_visibility['raw'].isChecked() and pre.figure.axes[0].axison
    assert not errors


def test_multichannel_controls_wrap_and_defaults(view,app):
    _,pre,panel,_=view
    panel.strip.resize(340,50);panel.strip.show();panel.strip.sync_height();settle(app)
    boxes=list(panel.checks.values())
    assert panel.strip.height()>=panel.strip.layout().heightForWidth(panel.strip.width())
    assert all(box.geometry().bottom()<panel.strip.height() for box in boxes)
    channels=[Channel('CH2-560','ch2'),Channel('CH1-Ratio','ch1',derived_from='CH1-470',derived_reference='CH1-410'),Channel('CH1-560','ch1'),Channel('CH2-410','ch2'),Channel('CH1-470','ch1'),Channel('CH1-410','ch1')]
    assert default_preview_order(channels)==['CH1-410','CH1-470','CH1-Ratio','CH1-560','CH2-410','CH2-560']
    original=panel.figure.axes[0].get_xlim()
    panel.figure.axes[0].set_xlim(-40,150);panel.refresh(True);settle(app)
    assert panel.figure.axes[0].get_xlim()==(-40,150)
    panel.toolbar.home();settle(app)
    assert panel.figure.axes[0].get_xlim()==original
    pre.record()['result']=pre.record()['result'].iloc[:100].copy()
    panel.refresh(True);settle(app);panel.toolbar.home();settle(app)
    assert panel.figure.axes[0].get_xlim()[1]<22


def test_help_menu_and_local_markdown(view,monkeypatch):
    window,_,_,_=view
    from fiberstudio.help_ui import populate_help,show_about,show_readme,readme_path
    window.lang='en';populate_help(window,window.help_menu)
    assert [a.text() for a in window.help_menu.actions()]==['Release notes','About Fiber Studio','User guide (README.md)']
    messages=[];monkeypatch.setattr(W.QMessageBox,'information',lambda *args:messages.append(args[-1]))
    show_about(window)
    assert 'Yueqi Yang & Codex' in messages[0] and 'Updated:' in messages[0]
    assert readme_path().is_file()
    show_readme(window)
    dialogs=window.findChildren(W.QDialog)
    assert any(d.findChildren(W.QTextBrowser) for d in dialogs)
    for d in dialogs:d.close()


def test_twelve_channel_controls_grow_at_narrow_width(app,tmp_path):
    from fiberstudio.display import WrappingChannelChoices,DraggableChannel,NoWheelComboBox
    controls=WrappingChannelChoices();layout=controls.layout()
    layout.addWidget(W.QLabel('Result type'));combo=NoWheelComboBox();combo.addItem('ΔF/F0 / ΔR/R0');layout.addWidget(combo)
    boxes=[]
    for region in range(1,5):
        for wave in ('410','470','Ratio'):
            name=f'CH{region}-{wave}';box=DraggableChannel(name,name,controls);box.setChecked(True);boxes.append(box);layout.addWidget(box)
    controls.resize(750,40);controls.show();settle(app);controls.sync_height();settle(app)
    wide=controls.height();assert len({box.y() for box in boxes})>1
    controls.resize(400,wide);settle(app);controls.sync_height();settle(app)
    assert controls.height()>wide
    assert all(0<=box.x() and box.geometry().right()<controls.width() and box.geometry().bottom()<controls.height() for box in boxes)
    controls.grab().save(str(tmp_path/'wrapped-channels.png'));controls.close();controls.deleteLater()
