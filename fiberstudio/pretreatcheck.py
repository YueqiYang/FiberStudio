"""End-to-end checks for the independent pretreatment mode, including real mouse drags."""
from pathlib import Path
import json
import time

import numpy as np
import pandas as pd
from PyQt5 import QtCore, QtGui, QtWidgets as W
from PyQt5.QtTest import QTest


def settle(duration=.2):
    end=time.monotonic()+duration
    while time.monotonic()<end:
        W.QApplication.processEvents();time.sleep(.01)


def await_work(pre):
    end=time.monotonic()+120
    idle=None
    while time.monotonic()<end:
        settle(.03)
        if pre.busy():idle=None
        elif idle is None:idle=time.monotonic()
        elif time.monotonic()-idle>.35:break
    W.QApplication.processEvents()
    assert not pre.busy(),"Pretreatment worker timed out"


def run_pretreat_check(window,destination):
    destination=Path(destination);destination.mkdir(parents=True,exist_ok=True)
    errors=[];window.message=errors.append
    window.resize(1480,960);window.show()
    window.set_project_mode("pretreat")
    pre=window.pretreat_workspace
    assert pre.isVisible() and window.main_splitter.isHidden()
    assert pre.tabs.widget(0) is pre.table
    from .importcheck import run_import_check
    run_import_check(window,destination)
    pre.load_demo();await_work(pre)
    original=pre.tabs.currentWidget()
    panel=pre.bench.spectrum
    pre.tabs.setCurrentWidget(panel)
    settle()
    panel.fields['window'].setValue(10)
    panel.fields['bands'].setPlainText('.1,1')
    panel.calculate()
    deadline=time.monotonic()+30
    while panel.worker is not None and time.monotonic()<deadline:
        settle(.05)
    assert panel.worker is None and panel.batch and 'spectrum' in panel.frames,errors
    panel.grab().save(str(destination/"spectrum.png"))
    pre.tabs.setCurrentWidget(original)
    settle()
    from .headercheck import run_header_check
    run_header_check(window,pre,destination,settle)
    from .stagecheck import run_stage_check
    run_stage_check(window,pre,destination,settle,await_work)
    from .navigationcheck import run_navigation_check
    run_navigation_check(pre,settle)
    assert len(pre.records)==2 and not errors,errors
    channel_count=len(pre.config().channels)
    assert pre.preview_channel.isHidden()==(channel_count<=5)
    assert len(pre.preview_checks)==(channel_count if channel_count<=5 else 0)
    assert all(r["result"] is not None for r in pre.records)
    assert all(c.motion=="ratio" for c in pre.config().channels if "470" in c.name or "488" in c.name)
    assert all(c.motion=="none" for c in pre.config().channels if "410" in c.name or "405" in c.name)
    assert pre.config().motion_exclude and not pre.config().bleach_exclude
    assert pre.config().normalize and not pre.config().zscore
    pre.side_tabs.setCurrentIndex(2);settle()
    pre.channels.setCurrentItem(pre.channels.topLevelItem(0));pre.arm_selection("baseline");settle()
    # Drag the real Qt canvas over the first raw panel.
    ax=pre.figure.axes[0]
    y=sum(ax.get_ylim())/2
    def point(x):
        px,py=ax.transData.transform((x,y))
        return QtCore.QPoint(round(px/pre.canvas.devicePixelRatioF()),round(pre.canvas.height()-py/pre.canvas.devicePixelRatioF()))
    first,last=point(10),point(35)
    mouse_events=[]
    for kind in ("button_press_event","motion_notify_event","button_release_event"):
        pre.canvas.mpl_connect(kind,lambda event: mouse_events.append((event.name,event.xdata,event.ydata,event.button)))
    window.grab().save(str(destination/"before_drag.png"))
    QTest.mousePress(pre.canvas,QtCore.Qt.LeftButton,pos=first)
    W.QApplication.sendEvent(pre.canvas,QtGui.QMouseEvent(QtCore.QEvent.MouseMove,QtCore.QPointF(last),QtCore.Qt.NoButton,QtCore.Qt.LeftButton,QtCore.Qt.NoModifier))
    QTest.mouseRelease(pre.canvas,QtCore.Qt.LeftButton,pos=last)
    settle()
    method,value,start,end=pre.level_controls["baseline"]
    assert method.currentData()=="mean" and end.value()>start.value(), (first,last,pre.canvas.size(),mouse_events)
    record=pre.record();time_s,_=__import__("fiberstudio.pretreat",fromlist=["arrays"]).arrays(record["frame"],pre.config())
    raw=record["frame"][pre.channel().name].to_numpy(float)
    keep=(time_s>=start.value())&(time_s<end.value())
    assert abs(value.value()-np.mean(raw[keep]))<1e-4
    assert pre.apply_channel()
    assert pre.record()["result"] is None
    pre.arm_selection("fit");pre.selected_span(5,70)
    pre.arm_selection("fit");pre.selected_span(130,195)
    assert pre.channel().fit_regions==[[5.,70.],[130.,195.]]
    pre.arm_selection("f0");pre.selected_span(10,40)
    assert pre.config().f0_window==[10.,40.]
    pre.z.setChecked(True)
    pre.motion.setCurrentIndex(pre.motion.findData("robust"));assert pre.apply_channel()
    pre.run_selected();await_work(pre)
    assert not errors and all(r["result"] is not None for r in pre.records),errors
    current=pre.record()
    info=current["details"]["channels"][pre.channel().name]
    assert info["motion"]["mode"]=="robust" and info["motion"]["samples"]<len(current["frame"])
    assert any(c.endswith(" | zscore") for c in current["result"])
    pre.curves.enabled.setChecked(True);pre.curves.window.setValue(1.)
    pre.curves.downsample.setChecked(True);pre.curves.stride.setValue(3)
    pre.curves.apply_checked();await_work(pre)
    assert not errors,errors
    assert all(len(r["result"])<len(r["base_result"]) for r in pre.records)
    from .curves import process_curves
    expected,_=process_curves(pre.record()["base_result"],pre.config().curve)
    pd.testing.assert_frame_equal(pre.record()["result"],expected)
    stats=pre.statistics
    stats.refresh_channels();stats.refresh_events()
    for name,box in stats.checks.items():box.setChecked(name=="PVN 470")
    stats.event.setCurrentIndex(stats.event.findData(1))
    pre.arm_selection("statistics");pre.selected_span(90,115)
    assert float(stats.windows.item(0,1).text())==0 and float(stats.windows.item(0,2).text())==25
    stats.calculate();await_work(pre)
    assert not errors and len(stats.frame)==2,errors
    row=stats.frame[stats.frame.file.str.contains("02")].iloc[0]
    output=pre.record()["result"]
    name=next(c for c in output if c.startswith("PVN 470") and c.endswith(" | dF_F0"))
    mask=(output["Time(s)"]>=90)&(output["Time(s)"]<=115)
    assert abs(row["mean"]-output.loc[mask,name].mean())<1e-12
    old_clipboard=W.QApplication.clipboard().text()
    stats.copy_all()
    assert "PVN 470" in W.QApplication.clipboard().text() and "\t" in W.QApplication.clipboard().text()
    stats.table.setRangeSelected(W.QTableWidgetSelectionRange(0,0,0,3),True)
    QTest.keyClick(stats.table,QtCore.Qt.Key_C,QtCore.Qt.ControlModifier)
    assert len(W.QApplication.clipboard().text().split("\t"))==4
    W.QApplication.clipboard().setText(old_clipboard)
    pre.tabs.setCurrentWidget(pre.research);pre.research.tabs.setCurrentIndex(0);settle();window.grab().save(str(destination/"statistics_zh.png"))
    stats.time_mode.setCurrentIndex(stats.time_mode.findData("absolute"))
    pre.arm_selection("statistics");pre.selected_span(10,35)
    assert float(stats.windows.item(0,1).text())==10 and float(stats.windows.item(0,2).text())==35
    stats.calculate();await_work(pre)
    assert len(stats.frame)==2 and stats.frame.event_number.isna().all()
    pre.tabs.setCurrentWidget(pre.preview)
    pre.metric.setCurrentIndex(pre.metric.findData("dff"));settle()
    window.grab().save(str(destination/"pretreat_zh.png"))
    window.language.setCurrentIndex(window.language.findData("en"));settle()
    assert pre.side_tabs.tabText(2)=="Pretreatment"
    window.grab().save(str(destination/"pretreat_en.png"))
    # Both files retain independent parameters when one file is edited.
    assert pre.records[0]["config"].channels[0].baseline.method=="manual"
    assert pre.records[1]["config"].channels[0].baseline.method=="mean"
    snapshot=window.session_snapshot()
    assert all(r["statistics"] for r in snapshot["view"]["pretreat"]["records"])
    assert "pretreat" not in window.view_settings(include_workspace=False)
    saved_statistics=stats.frame.copy()
    window.restore_project(snapshot);settle();await_work(pre)
    assert len(stats.frame),dict(status=stats.status.text(),recompute=getattr(pre,"_statistics_recompute",None),
        results=[r["result"] is not None for r in pre.records],states=[r["status"] for r in pre.records],busy=pre.busy())
    pd.testing.assert_frame_equal(stats.frame,saved_statistics,check_dtype=False,atol=1e-10)
    assert pre.config().channels[0].fit_regions==[[5.,70.],[130.,195.]]
    assert all(r["result"] is not None for r in pre.records) and not errors,errors
    pick,information=W.QFileDialog.getExistingDirectory,W.QMessageBox.information
    name_picker=W.QInputDialog.getText
    choose_scope=pre.choose_export_files
    try:
        pre.choose_export_files=lambda:list(range(len(pre.records)))
        W.QFileDialog.getExistingDirectory=lambda *a,**k:str(destination)
        W.QInputDialog.getText=lambda *a,**k:(k['text'],True)
        W.QMessageBox.information=lambda *a,**k:W.QMessageBox.Ok
        pre.export_unit.setCurrentText("min");pre.save_images.setChecked(True);pre.save_records.setChecked(True)
        pre.export()
        assert not errors,errors
        folder=next(destination.glob("FiberStudio_pretreat_*"))
        assert len(list(folder.glob("*.csv")))==2 and len(list(folder.glob("*.json")))==4
        assert list(folder.glob("*.png"))
        for report in folder.glob("*.json"):
            payload=json.loads(report.read_text(encoding="utf-8"))
            assert "statistics" not in payload
            if report.name.endswith('.manifest.json'):
                assert payload['format']=='fiberstudio-processed';continue
            assert payload["curve_processing"]["settings"]["stride"]==3
        table=pd.read_csv(next(folder.glob("*.csv")))
        assert "Time(min)" in table and "Events" in table
        pre.f0_end.setValue(45)
        assert pre.record()["result"] is None
        pre.export();assert errors and "stale" in errors[-1]
        errors.clear()
    finally:
        pre.choose_export_files=choose_scope
        W.QFileDialog.getExistingDirectory,W.QMessageBox.information=pick,information
        W.QInputDialog.getText=name_picker
    pre.copy_settings();pre.run_selected();await_work(pre)
    assert not errors and all(r["result"] is not None for r in pre.records),errors
    means=[r["details"]["channels"]["PVN 470"]["fitting_baseline"] for r in pre.records]
    assert means[0]!=means[1]
    assert all(abs(r["config"].channels[0].baseline.value-mean)<1e-10 for r,mean in zip(pre.records,means))
    # Old analysis modes remain available and contain no preprocessing controls.
    window.set_project_mode("files");settle()
    assert window.main_splitter.isVisible() and pre.isHidden()
    from .advancedcheck import run_advanced_check
    original_scope=pre.choose_stage_channels
    pre.choose_stage_channels=lambda:[c.name for c in pre.config().channels if c.enabled]
    try:run_advanced_check(window,pre,destination,settle,await_work)
    finally:pre.choose_stage_channels=original_scope
    from .cursorcheck import run_cursor_check
    run_cursor_check(window,pre,destination,settle,await_work)
    (destination/"pretreatcheck.json").write_text(json.dumps(dict(ok=True,batch_files=2,
        brain_region_pairs=True,raw_mean_mouse_drag=True,batch_template_recomputes_means=True,multiple_fit_regions=True,
        motion_event_exclusion=True,independent_file_settings=True,zscore_baseline_dff_sd=True,
        project_restart_roundtrip=True,csv_and_images=True,stale_export_blocked=True,
        unchanged_mapping_preserves_settings_and_results=True,channel_selection_preserved_after_processing=True,sidebar_fit_selection=True,draggable_legends=True,level_shade_selection=True,labels_above_plot=True,cursors_shortcuts=True,cursor_static_and_live_boundaries=True,cursor_set_position=True,time_axis_formats=True,interval_apply_reuse=True,editable_interval_edges=True,separate_ratio_channel=True,ratio_dependency_refresh=True,ratio_exclusion_disabled=True,transparent_stacked_header=True,narrow_form_labels=True,explicit_channel_editor=True,selection_channel_lock=True,explicit_stage_confirmations=True,raw_first_layout=True,axis_view_scrollbars=True,collapsible_file_panel=True,axis_wheel_zoom=True,selection_view_preserved=True,right_drag_pan_during_selection=True,language_switch=True,existing_modes_preserved=True,post_normalization_smoothing=True,decimation=True,
        processed_curve_statistics=True,absolute_and_event_drag_windows=True,statistics_project_only=True,statistics_clipboard=True),indent=2),encoding="utf-8")
