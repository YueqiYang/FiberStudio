"""End-to-end verification for both source and frozen distributions."""
from dataclasses import asdict
import json
from pathlib import Path
import time

import numpy as np
from PyQt5 import QtWidgets as W

from .core import export_analysis
from .plots import heat_figure, mean_figure


def run_check(window, destination):
    destination = Path(destination)
    destination.mkdir(parents=True, exist_ok=True)
    errors = []
    window.message = errors.append
    window.resize(1480, 940)
    window.show()
    report = {}
    for mode in ("trials", "files"):
        window.set_project_mode(mode)
        window.load_demo()
        deadline = time.monotonic() + 40
        while window.worker and window.worker.isRunning() and time.monotonic() < deadline:
            W.QApplication.processEvents()
            time.sleep(.01)
        W.QApplication.processEvents()
        if window.worker and window.worker.isRunning():
            raise AssertionError("Worker timed out")
        if errors or window.result is None:
            raise AssertionError(str(errors))
        result = window.result
        expected = 4 if mode == "trials" else 2
        assert len(result.channels) == expected, list(result.channels)
        for channel in result.channels.values():
            assert channel.matrix.shape[0] == (10 if mode == "trials" else 5)
            assert np.isfinite(channel.mean).any()
        window.tabs.setCurrentWidget(window.pages["mean_tab"])
        window.mean_canvas.draw()
        window.heat_canvas.draw()
        W.QApplication.processEvents()
        window.grab().save(str(destination / f"{mode}_mean_ui.png"))
        window.tabs.setCurrentWidget(window.pages["heat_tab"])
        W.QApplication.processEvents()
        window.grab().save(str(destination / f"{mode}_heat_ui.png"))
        window.language.setCurrentIndex(1)
        W.QApplication.processEvents()
        assert window.mode.currentText() in ("Single file · Multiple trials", "Multiple files · One animal per file")
        window.grab().save(str(destination / f"{mode}_english_ui.png"))
        window.language.setCurrentIndex(0)
        stems = export_analysis(result, destination / f"{mode}_export")
        c = next(iter(result.channels.values()))
        for kind, fig in (("mean", mean_figure(c, lang="en")), ("heat", heat_figure(c, lang="en"))):
            for fmt in ("png", "svg", "pdf"):
                fig.savefig(destination / f"{mode}_{kind}.{fmt}", dpi=120)
        # Exercise raw-event and heatmap navigation without changing selection.
        window.locate_event(1)
        W.QApplication.processEvents()
        window.tabs.setCurrentWidget(window.pages["raw_tab"])
        window.grab().save(str(destination / f"{mode}_raw_ui.png"))
        # Save+restore the complete source mapping, event selection and plot configuration.
        manifest = dict(format="fiberstudio-project", version=1, settings=asdict(result.settings),
                        sources=[s.manifest() for s in window.sources], view=window.view_settings())
        project = destination / f"{mode}_project.json"
        project.write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding="utf-8")
        window.restore_project(json.loads(project.read_text(encoding="utf-8")))
        assert len(window.sources) == (1 if mode == "trials" else 5)
        report[mode] = {"channels": list(result.channels), "rows": c.matrix.shape[0], "warnings": result.warnings}
    # Confirm edits invalidate results and prevent stale exports.
    window.analysis_done(result)
    window.wend.setValue(window.wend.value() + 1)
    assert window.result is None and not window.export_btn.isEnabled()
    # Exercise the bundled decoder and numerical helpers in the frozen build.
    import cv2
    from . import trace_tools as tools
    movie=destination/'probe.avi'
    video=cv2.VideoWriter(str(movie),cv2.VideoWriter_fourcc(*'MJPG'),10,(160,100))
    for i in range(10):video.write(np.full((100,160,3),i*20,np.uint8))
    video.release()
    cap=window.bench.capture(str(movie))
    cap.set(1,5)
    assert abs(cap.read()[1].mean()-100)<5
    cap.release()
    trace=np.array([0.,0.,1.,0.,0.])
    assert tools.detect(np.arange(5.),trace,[(0,4)],method='Absolute',threshold=.5)[0][0]['time_s']==2
    report['video']=cv2.__version__
    report["ok"] = True
    (destination / "selfcheck.json").write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
