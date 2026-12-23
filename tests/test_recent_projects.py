import json
from pathlib import Path
from fiberstudio.recent_projects import remember_project,recent_paths
from test_multi_preview import view,app,settle


def test_recent_list_limit_and_unique_most_recent(tmp_path):
    store=tmp_path/'recent.json'
    for i in range(12):remember_project(store,tmp_path/f'project-{i}.json')
    assert len(recent_paths(store))==10
    remember_project(store,tmp_path/'project-5.json')
    assert recent_paths(store)[0]==str((tmp_path/'project-5.json').resolve())
    assert len(recent_paths(store))==10 and len(set(recent_paths(store)))==10


def test_recent_menu_names_tooltips_and_open(view,app,tmp_path,monkeypatch):
    window,_,_,errors=view;path=tmp_path/'My project.json';path.write_text(json.dumps({'test':'project'}))
    window.remember_project(path);window.populate_recent_projects()
    action=window.recent_menu.actions()[0]
    assert action.text()=='My project' and action.toolTip()==str(path.resolve())
    assert window.recent_menu.toolTipsVisible()
    # Exercise the empty-window branch. Nonempty projects open in a separate window.
    monkeypatch.setattr(window,'empty_project',lambda:True)
    loaded=[];monkeypatch.setattr(window,'restore_project',lambda project:loaded.append(project));monkeypatch.setattr(window,'mark_loaded_project_clean',lambda:None)
    action.trigger();assert loaded==[{'test':'project'}] and window.project_path==str(path.resolve())
    assert not errors
