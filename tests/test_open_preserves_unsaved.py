from test_multi_preview import view,app


def test_open_recent_keeps_never_saved_pretreatment_in_original_window(view,tmp_path,monkeypatch):
    w,pre,_,errors=view
    assert not w.project_path
    original=pre.records;result=pre.record()['result'];opened=[]
    class Target:
        def load_project(self,path):opened.append(path)
    target=Target();monkeypatch.setattr(w,'new_project',lambda:target)
    path=str(tmp_path/'another.json')
    w.load_project(path)
    assert opened==[path] and pre.records is original and pre.record()['result'] is result
    assert not w.project_path and not errors
