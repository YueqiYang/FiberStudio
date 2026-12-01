import copy
from dataclasses import asdict
from PyQt5 import QtCore
from test_multi_preview import view,app,settle


def test_interval_edits_do_not_spread_when_switching_same_named_files(view,app,tmp_path):
    _,pre,_,errors=view
    for folder in ('mouse1','mouse2'):
        path=tmp_path/folder/'Fluorescence.csv';path.parent.mkdir()
        pre.records[0]['frame'].to_csv(path,index=False)
        pre.import_paths([path],interactive=False)
    selected=pre.current;before=[copy.deepcopy(asdict(r['config'])) for r in pre.records]
    pre.files.item(0).setCheckState(QtCore.Qt.Unchecked);pre.files.item(1).setCheckState(QtCore.Qt.Unchecked)
    pre.selected_span(2,5,target='offset');pre.selected_span(10,15,target='baseline');pre.selected_span(20,30,target='fit')
    edited=copy.deepcopy(asdict(pre.config()))
    for index in (0,1,selected,1,0,selected):
        pre.files.setCurrentRow(index);settle(app)
        channel=pre.channel()
        assert pre.level_controls['offset'][0].currentData()==channel.offset.method
        assert pre.level_controls['baseline'][0].currentData()==channel.baseline.method
        for i,r in enumerate(pre.records):
            expected=edited if i==selected else before[i]
            assert asdict(r['config'])==expected,(index,i,asdict(r['config']),expected)
    assert not errors


def test_rebuilding_already_selected_channel_still_loads_new_file_values(view,app,tmp_path,monkeypatch):
    _,pre,_,errors=view
    path=tmp_path/'other'/'Fluorescence.csv';path.parent.mkdir();pre.records[0]['frame'].to_csv(path,index=False)
    pre.import_paths([path],interactive=False)
    current=pre.current
    pre.channel().offset.method='mean';pre.channel().offset.window=[4.,5.]
    pre.channel().baseline.method='mean';pre.channel().baseline.window=[1.,2.]
    pre.channel().fit_regions=[[10.,20.]]
    pre.select_channel(pre.channels.currentItem(),commit=False)
    before=copy.deepcopy(asdict(pre.records[0]['config']))
    add=pre.channels.addTopLevelItem
    def add_selected(item):
        add(item)
        if pre.channels.topLevelItemCount()==1:pre.channels.setCurrentItem(item)
    monkeypatch.setattr(pre.channels,'addTopLevelItem',add_selected)
    pre.files.setCurrentRow(0);settle(app)
    assert pre.current==0
    assert pre.level_controls['offset'][0].currentData()==pre.channel().offset.method
    assert pre.level_controls['baseline'][0].currentData()==pre.channel().baseline.method
    assert pre.fit_list.count()==len(pre.channel().fit_regions)
    pre.files.setCurrentRow(current);settle(app)
    assert asdict(pre.records[0]['config'])==before
    assert not errors
