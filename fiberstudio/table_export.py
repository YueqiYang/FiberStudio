"""Save current analysis results without rounding their numeric values."""
from PyQt5 import QtWidgets as W


def save_csv(parent, frame, tx, suggested, headers=None):
    if frame is None or frame.empty:
        W.QMessageBox.information(parent, tx('保存 CSV','Save CSV'), tx('尚无分析结果，请先计算。','No analysis results yet; calculate first.'))
        return
    path,_=W.QFileDialog.getSaveFileName(parent,tx('保存分析结果','Save analysis results'),suggested,'CSV (*.csv)')
    if not path:return
    if not path.lower().endswith('.csv'):path+='.csv'
    output=frame.copy()
    if headers is not None and len(headers)==len(output.columns):output.columns=headers
    try:output.to_csv(path,index=False,encoding='utf-8-sig',na_rep='')
    except (OSError,ValueError) as error:
        W.QMessageBox.warning(parent,tx('保存失败','Save failed'),str(error))
