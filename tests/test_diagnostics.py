import sys
from PyQt5 import QtWidgets as W
from fiberstudio.diagnostics import install_exception_logging
from test_multi_preview import app


def test_unhandled_qt_error_is_logged_without_blocking(app,tmp_path,monkeypatch):
    monkeypatch.setattr(sys,'excepthook',sys.excepthook)
    monkeypatch.setattr('fiberstudio.diagnostics.faulthandler.enable',lambda *args,**kwargs:None)
    report=install_exception_logging(app,tmp_path)
    report(RuntimeError,RuntimeError('language test error'),None);app.processEvents()
    assert 'language test error' in (tmp_path/'error.log').read_text(encoding='utf-8')
    assert app._fiber_error_box.isVisible()
    app._fiber_error_box.close();app._fiber_fault_stream.close();app.processEvents()
