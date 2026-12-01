from PyQt5 import QtCore,QtWidgets as W
from test_multi_preview import view,app,settle


def test_raw_preview_only_lists_selected_analysis_channels(view,app,tmp_path):
    window,pre,_,errors=view
    frame=pre.record()['frame'];path=tmp_path/'signals.csv';frame.to_csv(path,index=False)
    window.set_project_mode('trials');window.import_paths([str(path)],interactive=False)
    assert window.apply_mapping_button.isHidden()
    ratio=next((i for i in range(window.signal_list.count()) if window.signal_list.item(i).text()=='CH1-470'),None)
    assert ratio is not None
    for i in range(window.signal_list.count()):
        window.signal_list.item(i).setCheckState(QtCore.Qt.Checked if i==ratio else QtCore.Qt.Unchecked)
    settle(app)
    assert list(window.preview_actions)==['CH1-470']
    assert [line.get_label() for line in window.raw_fig.axes[0].lines if not line.get_label().startswith('_')]==['CH1-470']
    window.preview_actions['CH1-470'].setChecked(False);settle(app)
    assert window.current_source().signals==['CH1-470']
    window.set_project_mode('files');assert not window.apply_mapping_button.isHidden()
    assert not errors
