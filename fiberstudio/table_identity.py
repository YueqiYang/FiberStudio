"""Identity columns for aligned-analysis display and exports only."""
from pathlib import Path
import pandas as pd


def identity_first(frame,workspace,record=None):
    if not getattr(workspace,'aligned',False) and record is None:return frame
    if 'file' not in frame and 'animal' not in frame:return frame
    result=frame.copy()
    panel=getattr(workspace,'research',None)
    metadata=panel.metadata() if panel is not None else []
    lookup={str(m['file']):m for m in metadata}
    original_names={}
    if getattr(workspace,'aligned',False):
        for item in workspace.records:
            original=item.get('aligned_identity',{}).get('file')
            if not original or original=='grand':continue
            path=str(item['config'].path)
            aliases=[path,str(Path(path).resolve()),Path(path).stem]
            if panel is not None:aliases.append(panel.file_key(item))
            for alias in aliases:original_names[alias]=Path(str(original)).name
    if record is not None:
        key=panel.file_key(record) if panel is not None else str(Path(record['config'].path).resolve())
        name=Path(record['config'].path).stem
        info=lookup.get(key) or (getattr(panel,'saved_metadata',{}).get(key) if panel is not None else None) or record.get('aligned_identity') or dict(animal=name,session=name)
        for column in ('animal','session'):result[column]=info.get(column,'')
        if 'file' in result and key in original_names:result['file']=original_names[key]
        return result[['animal','session']+[c for c in result if c not in ('animal','session')]]
    stems={}
    for m in metadata:stems.setdefault(Path(str(m['file'])).stem,[]).append(m)
    def source(value):
        key=str(value)
        if key in lookup:return lookup[key]
        matches=stems.get(Path(key).stem,[])
        return matches[0] if len(matches)==1 else None
    if 'file' in result:
        matches=result['file'].map(source)
        for key in ('animal','session'):
            previous=result[key] if key in result else pd.Series('',index=result.index,dtype=object)
            result[key]=[m.get(key,'') if m is not None else old for m,old in zip(matches,previous)]
    elif 'session' not in result:
        files=getattr(workspace,'files',None)
        selected=metadata
        if files is not None and panel is not None:
            from PyQt5 import QtCore
            allowed={panel.file_key(r) for i,r in enumerate(workspace.records) if files.item(i) is not None and files.item(i).checkState()==QtCore.Qt.Checked}
            selected=[m for m in metadata if m['file'] in allowed]
        def sessions(row):
            values=[m.get('session','') for m in selected if m.get('animal')==row['animal'] and ('condition' not in row or m.get('condition')==row['condition'])]
            return '; '.join(dict.fromkeys(str(v) for v in values if v))
        result['session']=result.apply(sessions,axis=1) if len(result) else pd.Series(dtype=object)
    if 'file' in result and original_names:result['file']=result['file'].map(lambda value:original_names.get(str(value),value))
    return result[['animal','session']+[c for c in result if c not in ('animal','session')]]
