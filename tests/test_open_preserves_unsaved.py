import json
import pytest
from test_multi_preview import view,app,settle


@pytest.mark.parametrize('saved',[False,True])
def test_open_recent_keeps_pretreatment_in_original_window(view,tmp_path,monkeypatch,saved):
    w,pre,_,errors=view
    original_path=str(tmp_path/'original.json') if saved else None;w.project_path=original_path
    original=pre.records;result=pre.record()['result'];opened=[]
    class Target:
        def load_project(self,path,*,_reuse_window=False):
            assert _reuse_window
            opened.append(path)
    target=Target();monkeypatch.setattr(w,'new_project',lambda:target)
    path=str(tmp_path/'another.json')
    w.load_project(path)
    assert opened==[path] and pre.records is original and pre.record()['result'] is result
    assert w.project_path==original_path and not errors


def test_saved_dirty_project_stays_open_when_another_is_loaded(view,app,tmp_path):
    w,pre,_,errors=view
    target_path=tmp_path/'other.json';target_path.write_text(json.dumps(w.session_snapshot()),encoding='utf-8')
    w.project_path=str(tmp_path/'original.json')
    original_records=pre.records;original_result=pre.record()['result']
    pre.record()['config'].channels[0].region='Unsaved region'
    before=set(w.project_windows());w.load_project(str(target_path));settle(app)
    added=set(w.project_windows())-before;assert len(added)==1
    loaded=added.pop()
    try:
        assert loaded.project_path==str(target_path.resolve())
        assert w.project_path==str(tmp_path/'original.json') and w.isVisible()
        assert pre.records is original_records and pre.record()['result'] is original_result
        assert pre.record()['config'].channels[0].region=='Unsaved region'
        assert loaded.pretreat_workspace.record()['config'].channels[0].region!='Unsaved region'
        assert not errors
    finally:
        loaded._restarting=True;loaded.close();settle(app)
