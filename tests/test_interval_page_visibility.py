import copy
from dataclasses import asdict
from fiberstudio.pretreat import Level
from test_multi_preview import view,app,settle


def test_offset_and_bleach_pages_only_show_their_own_intervals(view,app):
    _,pre,_,errors=view
    channel=pre.channel();channel.offset=Level('mean',0,[2,4]);channel.baseline=Level('mean',100,[10,14]);channel.fit_regions=[[5,8],[20,30]]
    pre.select_channel(pre.channels.currentItem(),commit=False)
    before=copy.deepcopy(asdict(pre.config()))
    pre.tabs.setCurrentWidget(pre.preview);pre.side_tabs.setCurrentIndex(2)
    for index,keys in ((0,{'offset','baseline'}),(1,{'fit'}),(0,{'offset','baseline'})):
        pre.channel_tabs.setCurrentIndex(index);settle(app)
        assert {r['key'] for r in pre.interval_editor.regions}==keys
        assert asdict(pre.config())==before
    pre.interval_editor.active=('fit',0)
    pre.side_tabs.setCurrentIndex(3);settle(app)
    assert not pre.interval_editor.regions and pre.interval_editor.active is None
    assert asdict(pre.config())==before
    pre.side_tabs.setCurrentIndex(2);pre.channel_tabs.setCurrentIndex(1);settle(app)
    assert {r['key'] for r in pre.interval_editor.regions}=={'fit'}
    assert pre.preview_visibility['fit'].isChecked()
    assert pre.preview_visibility['offset'].isChecked() and pre.preview_visibility['baseline'].isChecked()
    assert not errors
