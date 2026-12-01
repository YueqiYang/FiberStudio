"""Explicit preprocessing confirmations, raw-first layout and panel affordances."""
import numpy as np
from PyQt5 import QtWidgets as W


def run_stage_check(window,pre,destination,settle,await_work):
    original_message=window.message;messages=[];window.message=messages.append
    original_scope=pre.choose_stage_channels
    pre.choose_stage_channels=lambda:[c.name for c in pre.config().channels if c.enabled]
    try:
        # Applying an unchanged mapping is a true no-op, including cached results and the view.
        from dataclasses import asdict
        import copy
        pre.edit_channel.setCurrentIndex(1);pre.tabs.setCurrentWidget(pre.preview);settle()
        record=pre.record();original=copy.deepcopy(asdict(pre.config()));result=record['result'];details=record['details']
        editing=pre.edit_channel.currentText();preview=pre.preview_channel.currentText();limits=pre.figure.axes[0].get_xlim()
        button=next(b for b in pre.mapping.findChildren(W.QPushButton) if 'Apply columns' in b.text() or '应用列与' in b.text())
        button.click();settle()
        assert asdict(pre.config())==original and record['result'] is result and record['details'] is details
        assert pre.edit_channel.currentText()==editing and pre.preview_channel.currentText()==preview
        np.testing.assert_allclose(pre.figure.axes[0].get_xlim(),limits)
        pre.edit_channel.setCurrentIndex(0)
        for record in pre.records:
            record.update(result=None,base_result=None,details=None,bleach_result=None,bleach_details=None,motion_result=None,motion_details=None,statistics=None)
            for channel in record['config'].channels:channel.levels_confirmed=False
        pre.select_file(pre.current);pre.tabs.setCurrentWidget(pre.preview);settle()
        assert len(pre.figure.axes)==1
        window.grab().save(str(destination/'raw_only.png'))
        assert not pre.file_panel.toggle.isChecked()
        pre.file_panel.set_expanded(True);settle();assert pre.files.isVisible()
        pre.left_splitter.setSizes([220,450]);assert len(pre.left_splitter.sizes())==2
        pre.file_panel.set_expanded(False)
        pre.run_motion();assert messages and all(r['result'] is None for r in pre.records);messages.clear()
        pre.run_bleach();assert messages;messages.clear()
        pre.confirm_levels();settle();assert not messages and len(pre.figure.axes)==2
        pre.edit_channel.setCurrentIndex(1)
        editing_name=pre.edit_channel.currentText()
        pre.preview_channel.setCurrentIndex(2);preview_name=pre.preview_channel.currentText()
        editing_name=preview_name
        pre.run_bleach();await_work(pre)
        assert pre.edit_channel.currentText()==editing_name and pre.channel().name==editing_name and pre.channel_title.text()==editing_name
        assert pre.preview_channel.currentText()==preview_name
        assert not messages and all(r.get('bleach_result') is not None and r['result'] is None for r in pre.records)
        assert len(pre.figure.axes)==2 and all(not any(c.endswith(' | processed') for c in r['bleach_result']) for r in pre.records)
        snapshot=window.session_snapshot();assert all(r['stage']=='bleach' for r in snapshot['view']['pretreat']['records'])
        window.restore_project(snapshot);settle();await_work(pre)
        assert all(r.get('bleach_result') is not None and r['result'] is None for r in pre.records)
        pre.side_tabs.setCurrentIndex(2)
        assert pre.beta.isHidden() and pre.beta_label.isHidden()
        original=pre.model.currentData();pre.model.setCurrentIndex(pre.model.findData('pls'))
        assert not pre.beta.isHidden() and not pre.smoothing.isHidden()
        pre.model.setCurrentIndex(pre.model.findData(original))
        editing_name=pre.edit_channel.currentText();preview_name=pre.preview_channel.currentText()
        pre.run_motion();await_work(pre)
        assert pre.edit_channel.currentText()==editing_name and pre.preview_channel.currentText()==preview_name
        assert not messages and all(r['result'] is not None for r in pre.records) and len(pre.figure.axes)==3
        # Re-running bleaching must not attempt final-signal statistics prematurely.
        import pandas as pd
        from .pretreat_stats import COLUMNS
        pre.records[0]['statistics']=pd.DataFrame(columns=COLUMNS)
        pre.run_bleach();await_work(pre)
        assert all(r['result'] is None for r in pre.records)
        assert '漂白矫正完成' in pre.host.status.text() or 'Bleaching correction complete' in pre.host.status.text()
        pre.run_motion();await_work(pre);pre.run_normalization();await_work(pre);assert not messages
        # A same-file refresh preserves the synchronized channel choice.
        pre.edit_channel.setCurrentIndex(2);editing_name=pre.channel().name
        pre.preview_channel.setCurrentIndex(1);preview_name=pre.preview_channel.currentText()
        editing_name=preview_name
        pre.select_file(pre.current)
        assert pre.channel().name==editing_name and pre.preview_channel.currentText()==preview_name
        assert pre.channel().name==editing_name and pre.preview_channel.currentText()==preview_name
        pre.edit_channel.setCurrentIndex(0)
        assert pre.preview_channel.currentText()==pre.channel().name
        assert pre.record()['result'] is not None,pre.record()['status']
        # View scrollbars pan the data, preserving the visible interval width.
        ax=pre.figure.axes[0];ax.set_xlim(50,100)
        low,high=ax.get_ylim();ax.set_ylim(low+(high-low)*.2,low+(high-low)*.8);pre.canvas.draw();settle()
        viewport=pre.plot_viewport;assert viewport.horizontal.isEnabled() and viewport.vertical[0].isEnabled()
        before=ax.get_xlim();viewport.horizontal.setValue(min(10000,viewport.horizontal.value()+1500));settle()
        assert ax.get_xlim()!=before;np.testing.assert_allclose(np.ptp(ax.get_xlim()),np.ptp(before))
        before=ax.get_ylim();viewport.vertical[0].setValue(min(10000,viewport.vertical[0].value()+1000));settle()
        assert ax.get_ylim()!=before;np.testing.assert_allclose(np.ptp(ax.get_ylim()),np.ptp(before))
        pre.toolbar.home();settle()
    finally:window.message=original_message;pre.choose_stage_channels=original_scope
