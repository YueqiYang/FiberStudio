"""A shared ten-project MRU list, separate from appearance preferences."""
from pathlib import Path
from .updating import atomic_json
import json


def recent_paths(store):
    try:values=json.loads(Path(store).read_text(encoding='utf-8')).get('projects',[])
    except (OSError,ValueError,AttributeError):return []
    if not isinstance(values,list):return []
    result=[];seen=set()
    for value in values:
        if not isinstance(value,str) or not value.strip():continue
        path=str(Path(value).resolve());key=path.casefold()
        if key not in seen:result.append(path);seen.add(key)
    return result[:10]


def remember_project(store,path):
    path=str(Path(path).resolve());values=[p for p in recent_paths(store) if p.casefold()!=path.casefold()]
    values.insert(0,path);atomic_json(Path(store),{'projects':values[:10]})
