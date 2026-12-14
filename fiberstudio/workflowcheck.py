"""Regression check for analysis selection, preview independence and selective exports."""
from pathlib import Path
import json
import time

from PyQt5 import QtCore, QtGui, QtWidgets as W
from PyQt5.QtTest import QTest


def settle(duration=.2):
    deadline = time.monotonic() + duration
    while time.monotonic() < deadline:
        W.QApplication.processEvents()
        time.sleep(.01)


def run_workflow_check(window, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    errors = []
    window.message = errors.append
    window.resize(1480, 940)
    window.show()
    assert not window.windowIcon().isNull() and not hasattr(window, "logo_label")
    assert window.tabs.widget(0) is window.data_table
    assert window.events_box.isHidden() and window.heat_strip.isHidden()
    assert window.side_tabs.count() == 3 and window.side_tabs.widget(2).widget() is window.export_options
    assert window.side_tabs.tabText(2) == window.t("save_options")
    window.side_tabs.setCurrentIndex(1)
    window.parameter_scroll.ensureWidgetVisible(window.wstart)
    settle()
    def wheel(widget):
        center = widget.rect().center()
        event = QtGui.QWheelEvent(QtCore.QPointF(center), QtCore.QPointF(widget.mapToGlobal(center)),
                                 QtCore.QPoint(), QtCore.QPoint(0, 120), QtCore.Qt.NoButton,
                                 QtCore.Qt.NoModifier, QtCore.Qt.NoScrollPhase, False)
        W.QApplication.sendEvent(widget, event)
    initial_value = window.wstart.value()
    wheel(window.wstart)
    assert window.wstart.value() == initial_value
    window.activateWindow()
    QTest.mouseClick(window.wstart.lineEdit(), QtCore.Qt.LeftButton)
    settle()
    wheel(window.wstart)
    assert window.wstart.value() != initial_value
    window.wstart.setValue(initial_value)
    window.codes.setFocus()
    settle()
    wheel(window.wstart)
    assert window.wstart.value() == initial_value
    mode_index = window.mode.currentIndex()
    window.mode.setFocus()
    wheel(window.mode)
    assert window.mode.currentIndex() == mode_index
    window.set_project_mode("files")
    window.load_demo()
    deadline = time.monotonic() + 40
    while window.worker and window.worker.isRunning() and time.monotonic() < deadline:
        settle(.03)
    settle()
    assert window.result is not None and not errors, errors
    assert window.mean_canvas.cursors.axis_keys==list(window.result.channels)
    assert window.heat_canvas.cursors.axis_keys==list(window.result.channels)
    assert window.mean_canvas.cursors.fetch('h',1)
    assert window.mean_canvas.cursors.state()['h']['1']['axis']==list(window.result.channels)[0]
    window.mean_canvas.cursors.clear()
    assert len(window.result_checks) == 2 and len(window.mean_fig.axes) == 2
    assert all(ax.get_ylabel() != "有效 N" and ax.get_ylabel() != "Valid N" for ax in window.mean_fig.axes)
    window.result_checks["CA1 | dff"].setChecked(False)
    assert len(window.mean_fig.axes) == 1 and len(window.result.channels) == 2
    window.result_checks["CA1 | dff"].setChecked(True)
    window.tabs.setCurrentWidget(window.pages["mean_tab"])
    settle()
    assert window.mean_fig.axes[0].get_position().y0 > window.mean_fig.axes[1].get_position().y0
    assert abs(window.mean_fig.axes[0].get_position().x0 - window.mean_fig.axes[1].get_position().x0) < .02
    # Deliver a native Qt drop to the same widget used by mouse dragging.
    from .display import DraggableChannel
    choices = window.result_choices_widget
    mime = QtCore.QMimeData()
    mime.setData(DraggableChannel.mime_type, b"CA1 | dff")
    point = QtCore.QPoint(0, choices.height() // 2)
    enter = QtGui.QDragEnterEvent(point, QtCore.Qt.MoveAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    W.QApplication.sendEvent(choices, enter)
    assert enter.isAccepted()
    drop = QtGui.QDropEvent(QtCore.QPointF(point), QtCore.Qt.MoveAction, mime, QtCore.Qt.LeftButton, QtCore.Qt.NoModifier)
    W.QApplication.sendEvent(choices, drop)
    settle()
    assert drop.isAccepted() and window._result_order == ["CA1 | dff", "PVN | dff"]
    assert [ax._channel_key for ax in window.mean_fig.axes] == window._result_order
    assert all(w.isChecked() for w in window.result_checks.values())
    window_result = window.result
    snapshot = window.session_snapshot()
    window.restore_project(snapshot)
    assert window._result_order == ["CA1 | dff", "PVN | dff"]
    window.analysis_done(window_result)
    window.export_unit.setCurrentText("min")
    window.side_tabs.setCurrentIndex(2)
    settle()
    log_count = len(window.log.entries)
    window.language.setCurrentIndex(window.language.findData("en"))
    english_log = window.log.editors['alignment'].toPlainText()
    assert "Alignment" in english_log and "Completed" in english_log
    assert "事件对齐" not in english_log and len(window.log.entries) == log_count
    window.language.setCurrentIndex(window.language.findData("zh"))
    assert "事件对齐" in window.log.editors['alignment'].toPlainText()
    assert len(window.log.entries) == log_count
    tab_top = window.tabs.mapTo(window, QtCore.QPoint(0, 0)).y()
    tab_positions = []
    for key in ("table_tab", "raw_tab", "mean_tab", "heat_tab", "mean_tab"):
        window.tabs.setCurrentWidget(window.pages[key])
        settle()
        tab_positions.append(window.tabs.mapTo(window, QtCore.QPoint(0, 0)).y())
        assert tab_positions[-1] == tab_top, (key, tab_positions)
        if key in ("mean_tab", "heat_tab"):
            assert window.view_strip.parent() is window.pages[key]
            assert window.pages[key].layout().itemAt(0).widget() is window.view_strip
    window.grab().save(str(destination / "stacked_mean_panels.png"))
    # Reproduce the reported bug: change one file's checked channels, then analyze all files.
    for i in range(window.signal_list.count()):
        item = window.signal_list.item(i)
        item.setCheckState(QtCore.Qt.Checked if item.text() == "PVN" else QtCore.Qt.Unchecked)
    assert all(source.signals == ["PVN"] for source in window.sources)
    # Older projects may carry stale per-file choices not reflected in the current file.
    window.sources[-1].signals.append("CA1")
    window.run_analysis()
    while window.worker and window.worker.isRunning() and time.monotonic() < deadline:
        settle(.03)
    settle()
    assert not errors and set(window.result.channels) == {"PVN | dff"}, errors
    assert len(window.result.channels["PVN | dff"].labels) == 5
    result = window.result
    window.tabs.setCurrentWidget(window.pages["heat_tab"])
    settle()
    assert window.heat_strip.isVisible() and window.events_box.isHidden()
    for name in ("jet", "blue_yellow"):
        index = window.palette.findData(name)
        assert index >= 0 and not window.palette.itemIcon(index).isNull()
        if name == "blue_yellow":
            assert window.palette.itemText(index) == "blue-yellow"
        window.palette.setCurrentIndex(index)
        settle()
        assert window.heat_fig.axes[0].images[0].get_cmap().name == name
    window.palette.showPopup()
    settle()
    window.palette.view().grab().save(str(destination / "palette_options.png"))
    window.palette.hidePopup()
    # Preview can hide analyzed channels, but cannot show unchecked analysis channels.
    window.set_preview_signals([])
    assert all(isinstance(widget, W.QCheckBox) for widget in window.preview_actions.values())
    assert window.result is result and window.export_btn.isEnabled()
    assert all(source.signals == ["PVN"] for source in window.sources)
    labels = [line.get_label() for line in window.raw_fig.axes[0].lines]
    assert "CA1" not in labels and "PVN" not in labels, labels
    assert list(window.preview_actions)==['PVN']
    window.set_preview_signals(['PVN'])
    assert any(line.get_label()=='PVN' for line in window.raw_fig.axes[0].lines)
    window.tabs.setCurrentWidget(window.pages["raw_tab"])
    settle()
    assert window.events_box.isVisible() and window.heat_strip.isHidden()
    raw_ax = window.raw_fig.axes[0]
    raw_ax.set_xlim(0, 500)
    raw_ax.set_ylim(-.1, .3)
    view = (raw_ax.get_xlim(), raw_ax.get_ylim())
    window.event_checkbox(1).setCheckState(QtCore.Qt.Checked)
    window.event_table.cellClicked.emit(1, 2)
    assert window.raw_fig.axes[0] is raw_ax and (raw_ax.get_xlim(), raw_ax.get_ylim()) == view
    assert window.current_source().selected_events == [1]
    assert next(line for line in raw_ax.lines if line.get_gid() == "event-1").get_color() == "#c74b50"
    window.set_marker_selection([0])
    window.analysis_done(result)
    window.grab().save(str(destination / "independent_preview.png"))
    saved_picker, saved_info = W.QFileDialog.getExistingDirectory, W.QMessageBox.information
    saved_name_picker=W.QInputDialog.getText
    try:
        W.QFileDialog.getExistingDirectory = lambda *args, **kwargs: str(destination)
        W.QInputDialog.getText=lambda *a,**k:(k['text'],True)
        W.QMessageBox.information = lambda *args, **kwargs: W.QMessageBox.Ok
        for mode, csv, images, records in (("csv_only", True, False, False),
                                          ("images_only", False, True, False),
                                          ("records_only", False, False, True)):
            old = set(destination.glob("FiberStudio_*"))
            window.export_csv.setChecked(csv)
            window.export_images.setChecked(images)
            window.export_records.setChecked(records)
            window.png.setChecked(True)
            window.svg.setChecked(False)
            window.pdf.setChecked(False)
            window.export()
            assert not errors, errors
            created = set(destination.glob("FiberStudio_*")) - old
            assert len(created) == 1, created
            folder = created.pop()
            names = [p.name for p in folder.iterdir()]
            assert all("CA1" not in name for name in names), names
            if csv:
                import pandas as pd
                summary = pd.read_csv(next(folder.glob("*_summary.csv")))
                aligned = pd.read_csv(next(folder.glob("*_aligned.csv")))
                metadata = pd.read_csv(next(folder.glob("*_metadata.csv")))
                assert "time_min" in summary and "Time(min)" in aligned
                assert "onset_min" in metadata and "onset_s" not in metadata
                assert abs(summary.time_min.iloc[0] - result.channels["PVN | dff"].time[0] / 60) < 1e-10
                assert len(names) == 3 and all(name.endswith(".csv") for name in names), names
            elif images:
                assert len(names) == 2 and all(name.endswith(".png") for name in names), names
            else:
                assert set(names) == {"analysis.json", "view.json", "warnings.txt"}, names
            folder.rename(destination / mode)
    finally:
        W.QFileDialog.getExistingDirectory, W.QMessageBox.information = saved_picker, saved_info
        W.QInputDialog.getText=saved_name_picker
    snapshot = window.session_snapshot()
    window.restore_project(snapshot)
    assert all(source.signals == ["PVN"] for source in window.sources)
    assert window.export_unit.currentText() == "min"
    assert window.preview_signals[window.current_source().path] == ["PVN"]
    window.set_project_mode("trials")
    window.load_demo()
    deadline = time.monotonic() + 40
    while window.worker and window.worker.isRunning() and time.monotonic() < deadline:
        settle(.03)
    settle()
    assert window.event_table.rowCount() == 3 and window.event_table.columnCount() == 10
    window.tabs.setCurrentWidget(window.pages["raw_tab"])
    settle()
    table = window.event_table
    assert table.isVisible()
    header = table.horizontalHeader()
    for col in range(table.columnCount()):
        expected = max(header.minimumSectionSize(), header.sectionSizeHint(col)+8, table.sizeHintForColumn(col)+6)
        assert table.columnWidth(col) == expected, (col, table.columnWidth(col), expected)
    window.event_table.horizontalHeader().resizeSection(0, 85)
    ax = window.raw_fig.axes[0]
    ax.set_xlim(100, 200)
    ax.set_ylim(900, 1300)
    before = (ax.get_xlim(), ax.get_ylim())
    window.event_checkbox(1).setCheckState(QtCore.Qt.Unchecked)
    window.event_table.cellClicked.emit(2, 1)
    assert window.raw_fig.axes[0] is ax
    assert (ax.get_xlim(), ax.get_ylim()) == before
    window.event_checkbox(1).setCheckState(QtCore.Qt.Checked)
    assert (ax.get_xlim(), ax.get_ylim()) == before
    line = next(line for line in ax.lines if line.get_gid() == "event-1")
    assert line.get_color() == "#c74b50"
    assert window.event_table.columnWidth(0) == 85
    window.marker_edit.setText("1-2,4-5")
    window.apply_marker_text()
    assert window.current_source().selected_events == [0, 1, 3, 4]
    assert (ax.get_xlim(), ax.get_ylim()) == before and window.event_table.columnWidth(0) == 85
    window.grab().save(str(destination / "transposed_markers.png"))
    # Exercise the single-subplot window in the frozen runtime as well.
    original_title=ax.get_title();popup=window.raw_canvas.plot_popup.open(ax)
    assert popup is not None and len([item for item in popup.figure.axes if item.axison and not hasattr(item,'_colorbar')])==1
    popup.axis.set_title('Popup check');popup.canvas.draw();popup.grab().save(str(destination/'subplot_popup.png'))
    popup.close();settle()
    assert ax.get_visible() and ax.get_title()=='Popup check'
    ax.set_title(original_title)
    # Batch filtering and malformed-file handling are exercised through the real importer.
    from .importing import find_matching_files, FolderImportDialog
    batch = destination / "batch_input"
    (batch / "nested").mkdir(parents=True)
    valid = "Time,470,Ratio,Events\n0,100,2,0\n1,101,2.1,0\n2,102,2.2,1\n3,103,2.3,0\n"
    for path in (batch / "A_tail.csv", batch / "B_tail.TXT", batch / "nested" / "C_tail.csv", batch / "unmatched.csv"):
        path.write_text(valid, encoding="utf-8")
    (batch / "bad_tail.csv").write_text("not,a,valid,data\n", encoding="utf-8")
    matched = find_matching_files(batch, "tail", ["csv", "txt"], True)
    assert len(matched) == 4
    assert len(find_matching_files(batch, "tail", ["csv"], False, "bad")) == 1
    window.set_project_mode("files")
    dialog = FolderImportDialog(window, window.lang, str(batch))
    dialog.contains.setText("tail")
    dialog.refresh()
    assert dialog.list.count() == 4
    count = len(window.sources)
    window.import_paths(matched,interactive=False)
    assert len(window.sources) == count + 3
    assert errors and any("bad_tail" in error for error in errors), errors
    errors.clear()
    dialog.deleteLater()
    window.language.setCurrentIndex(window.language.findData("en"))
    assert window.palette.itemText(window.palette.findData("blue_yellow")) == "blue-yellow"
    assert window.mean_fig.axes[0].texts[0].get_text() == "Run analysis to view results"
    assert window.heat_fig.axes[0].texts[0].get_text() == "Run analysis to view results"
    (destination / "workflowcheck.json").write_text(json.dumps(dict(ok=True, selected_channel_only=True,
        files_analyzed=5, preview_independent=True, csv_only=True, images_only=True,
        separate_save_tab=True, analysis_log_language_refresh=True, fixed_page_navigation=True, result_controls_below_tabs=True, vertical_mean_panels=True, channel_drag_reorder=True, export_time_units=True,
        optional_json=True, project_roundtrip=True, transposed_markers=True, single_subplot_popup=True,
        marker_selection_preserves_scale=True, existing_axes_preserved=True,
        folder_batch_import=True, name_extension_filters=True, invalid_files_skipped=True,
        palette_previews=True, jet_and_blue_yellow=True, english_empty_state=True), indent=2), encoding="utf-8")
