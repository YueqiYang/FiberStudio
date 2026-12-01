"""Decode RWD name*instance*state markers without dropping simultaneous onsets."""
import json
import re
import numpy as np
import pandas as pd


def metadata_object(metadata):
    if not metadata:return {}
    text=str(metadata).strip()
    if text.startswith('"') and text.endswith('"'):text=text[1:-1].replace('""','"')
    out=[];quoted=False;escaped=False
    for char in text:
        if char=='"' and not escaped:quoted=not quoted
        out.append(',' if char==';' and not quoted else char)
        escaped=char=='\\' and not escaped
    try:
        value=json.loads(''.join(out));return value if isinstance(value,dict) else {}
    except ValueError:return {}


class RwdEvents(np.ndarray):
    def __new__(cls,values,records):
        obj=np.asarray(values,dtype=np.int64).view(cls);obj.records=records;return obj
    def __array_finalize__(self,obj):self.records=getattr(obj,'records',None)


def decode_events(values,metadata=None):
    numeric=pd.to_numeric(values,errors='coerce').to_numpy(float)
    empty=values.isna().to_numpy() | values.astype(str).str.strip().eq('').to_numpy()
    if np.isfinite(numeric[~empty]).all():
        numeric[empty]=0
        if np.any(numeric<0) or np.any(numeric!=np.floor(numeric)):raise ValueError('Events must be nonnegative integers / 事件须为非负整数')
        return numeric.astype(np.int64)
    tokens=[];observed={}
    for row,value in enumerate(values):
        if empty[row] or str(value).strip() in ('0','0.0'):continue
        for token in str(value).split(';'):
            token=token.strip()
            if not token:continue
            match=re.fullmatch(r'(.+)\*([^*;]+)\*([01])',token)
            if not match:raise ValueError(f'Unrecognized RWD event at data row {row+1}: {token} / 无法识别RWD事件')
            label=match[1].strip();key=label.casefold();observed.setdefault(key,label)
            tokens.append((row,key,match[2].strip(),int(match[3])))
    labels={}
    for marker in metadata_object(metadata).get('AllMarking',[]):
        if isinstance(marker,dict) and marker.get('name'):
            name=str(marker['name']).strip();labels.setdefault(name.casefold(),name)
    for key in sorted(observed):labels.setdefault(key,observed[key])
    codes={key:i+1 for i,key in enumerate(labels)}
    active=set();ended=set();seen=set();records=[];open_records={};array=np.zeros(len(values),dtype=np.int64)
    for row,key,instance,state in tokens:
        identity=(key,instance)
        onset=(state==0 and identity not in active) or (state==1 and identity not in active and identity not in ended)
        if onset and (row,identity) not in seen:
            seen.add((row,identity));code=codes[key]
            records.append(dict(row=row,code=code,label=labels[key],instance=instance))
            open_records[identity]=records[-1]
            if not array[row]:array[row]=code
        if state==0:active.add(identity);ended.discard(identity)
        else:
            active.discard(identity);ended.add(identity)
            if identity in open_records:open_records.pop(identity)["end_row"]=row
    records.sort(key=lambda e:e['row'])
    return RwdEvents(array,records)


def event_values(frame,column):
    if 'event_overrides' in frame.attrs:
        records=[];values=np.zeros(len(frame),dtype=np.int64)
        time_column=frame.attrs.get('event_time_column','Time(s)')
        factor=frame.attrs.get('event_time_factor',1.)
        time=pd.to_numeric(frame[time_column],errors='coerce').to_numpy(float)*factor if time_column in frame else None
        for entry in frame.attrs['event_overrides']:
            entry=dict(entry)
            if time is not None:
                if not len(time) or entry['time']<time[0] or entry['time']>time[-1]:continue
                entry['row']=int(np.argmin(np.abs(time-entry['time'])))
                if entry.get('end_time') is not None:entry['end_row']=int(np.argmin(np.abs(time-entry['end_time'])))
            row=min(max(0,entry['row']),len(frame)-1);entry['row']=row
            records.append(entry)
            if not values[row]:values[row]=entry['code']
        return RwdEvents(values,records)
    info=frame.attrs.get('import_info',{})
    raw=frame['Events_RWD'] if column=='Events' and 'Events_RWD' in frame else frame[column]
    if info.get('format') in ('RWD','Inper') or column=='Events_RWD' or (column=='Events' and 'Events_RWD' in frame):
        return decode_events(raw,info.get('parameters_raw'))
    values=pd.to_numeric(raw,errors='coerce').to_numpy(float)
    if not np.isfinite(values).all() or np.any(values<0) or np.any(values!=np.floor(values)):
        raise ValueError('Events must be nonnegative integers (0 = none) / 事件须为非负整数，0代表无事件')
    return values.astype(np.int64)
