import pytest
from test_multi_preview import view,app


@pytest.mark.parametrize('target,start,end',[('offset',2.,6.),('baseline',10.,16.)])
def test_selected_level_immediately_updates_current_channel_shading(view,target,start,end):
    _,pre,_,errors=view
    channel=pre.channel()
    other=pre.config().channels[1]
    original=getattr(other,target)
    pre.arm_selection(target)
    pre.selected_span(start,end)
    spec=getattr(pre.channel(),target)
    assert spec.method=='mean' and spec.window==[start,end]
    region=next(r for r in pre.interval_editor.regions if r['key']==target)
    assert (region['start'],region['end'])==(start,end)
    assert getattr(other,target)==original
    assert not pre.channel().levels_confirmed and not errors
