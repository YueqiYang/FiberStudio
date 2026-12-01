"""Display regression checks run in separate processes for each Qt scale factor."""
from pathlib import Path
import json
import time

import numpy as np
from PyQt5 import QtCore, QtWidgets as W


def settle(seconds=.3):
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        W.QApplication.processEvents()
        time.sleep(.01)


def run_layout_check(window, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    errors = []
    window.message = errors.append
    window.show()
    window.resize(1280, 720)
    window.load_demo()
    deadline = time.monotonic() + 40
    while window.worker and window.worker.isRunning() and time.monotonic() < deadline:
        settle(.03)
    settle()
    assert window.result is not None and not errors, errors
    original = next(iter(window.result.channels.values())).matrix.copy()
    original_result = window.result
    report = dict(dpr=window.devicePixelRatioF(), rounding_policy=int(W.QApplication.highDpiScaleFactorRoundingPolicy()), cases=[])
    for name, width, height, ui, plot in (
        ("external_default", 1280, 720, 12, 10),
        ("external_custom_fonts", 1280, 720, 16, 12),
        ("small_window", 1000, 650, 14, 11),
        ("large_monitor", 1920, 1080, 16, 13),
    ):
        window.resize(width, height)
        window.apply_fonts(ui, plot, redraw=True)
        window.reset_layout()
        settle(.6)
        assert window.result is original_result, "Display changes must not invalidate analysis"
        window.tabs.setCurrentWidget(window.pages["raw_tab"])
        settle()
        assert window.events_box.isVisible() and window.heat_strip.isHidden()
        assert window.mean_canvas.height() >= 150, (name, window.mean_canvas.size())
        table_bottom = window.event_table.mapTo(window.events_box, QtCore.QPoint(0, window.event_table.height())).y()
        assert table_bottom <= window.events_box.height(), (name, table_bottom, window.events_box.height())
        assert window.event_table.viewport().height() >= window.event_table.rowHeight(0), (name, window.event_table.viewport().height(), window.event_table.rowHeight(0))
        assert window.view_strip.height() < 100 and window.heat_strip.height() < 110
        assert all(not label.wordWrap() for label in window.heat_controls_widget.findChildren(W.QLabel))
        assert np.array_equal(next(iter(window.result.channels.values())).matrix, original, equal_nan=True)
        window.tabs.setCurrentWidget(window.pages["mean_tab"])
        settle()
        assert window.events_box.isHidden() and window.heat_strip.isHidden()
        assert window.mean_canvas.height() >= 150
        window.mean_canvas.draw()
        settle()
        window.grab().save(str(destination / f"{name}.png"))
        report["cases"].append(dict(name=name, logical_window=[window.width(), window.height()],
                                    canvas=[window.mean_canvas.width(), window.mean_canvas.height()],
                                    ui=ui, plot=plot, strip_heights=[window.view_strip.height(), window.heat_strip.height()]))
    # Exercise all three native splitters and preserve ratios across workspace restore.
    window.resize(1280, 720)
    window.apply_fonts(14, 11, redraw=True)
    window.reset_layout()
    settle()
    window.tabs.setCurrentWidget(window.pages["raw_tab"])
    settle()
    for splitter in (window.main_splitter, window.left_splitter, window.content_splitter):
        old = splitter.sizes()
        splitter.moveSplitter(old[0] + 45, 1)
        settle()
        if splitter.sizes() == old:
            splitter.moveSplitter(old[0] - 45, 1)
            settle()
        assert splitter.sizes() != old, old
    window.grab().save(str(destination / "resized_panels.png"))
    snapshot = window.session_snapshot()
    window.save_preferences()
    window.apply_fonts(10, 8, redraw=True)
    window.read_preferences()
    assert (window.ui_font_size, window.plot_font_size) == (14, 11)
    window.restore_project(snapshot)
    settle()
    assert (window.ui_font_size, window.plot_font_size) == (14, 11)
    for name, fractions in snapshot["view"]["layout"].items():
        assert np.allclose(window.layout_settings()[name], fractions, atol=.04), name
    # Verify restart failure keeps the current workspace; success carries source mapping and view.
    launches = []
    window.launch_detached = lambda program, args: launches.append((program, args)) or False
    window.restart_application()
    while window.update_worker and window.update_worker.isRunning():
        settle(.03)
    settle()
    assert errors and window.isVisible()
    assert "--restore-session" in launches[-1][1]
    state = Path(launches[-1][1][-1])
    restored = json.loads(state.read_text(encoding="utf-8"))
    assert restored["sources"] == snapshot["sources"]
    assert restored["view"]["ui_font_size"] == 14
    errors.clear()
    def capture_dialog():
        dialog = W.QApplication.activeModalWidget()
        if dialog is not None:
            dialog.grab().save(str(destination / "display_settings.png"))
            dialog.reject()
    QtCore.QTimer.singleShot(150, capture_dialog)
    window.show_display_settings()
    window.analysis_done(original_result)
    window.launch_detached = lambda program, args: launches.append((program, args)) or True
    window.restart_application()
    while window.update_worker and window.update_worker.isRunning():
        settle(.03)
    settle()
    assert window._restarting and not window.isVisible()
    success_state = json.loads(Path(launches[-1][1][-1]).read_text(encoding="utf-8"))
    assert success_state["reanalyze"] and success_state["sources"] == snapshot["sources"]
    window.show()
    report.update(ok=True, splitters=window.layout_settings(), preferences_roundtrip=True,
                  project_roundtrip=True, restart_state=True, restart_failure_keeps_window=True,
                  restart_success=True)
    (destination / "layoutcheck.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
