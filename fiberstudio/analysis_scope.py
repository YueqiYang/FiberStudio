"""Resolve a calculation scope without changing visible file selections."""
from PyQt5 import QtCore


def analysis_indices(workspace):
    if hasattr(workspace,'choose_analysis_scope'):return workspace.choose_analysis_scope()
    return [i for i in range(len(workspace.records)) if workspace.files.item(i) is not None and workspace.files.item(i).checkState()==QtCore.Qt.Checked]
