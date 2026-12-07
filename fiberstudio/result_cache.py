"""Compressed result snapshots with content-checked memoization and deferred encoding."""
import base64,zlib,json,io,weakref,hashlib
from contextvars import ContextVar
from contextlib import contextmanager
from dataclasses import asdict
import numpy as np
import pandas as pd

_deferred=ContextVar('deferred_results',default=False)
_cache={}
class Deferred:
    def __init__(self,value,analysis=False):self.value=value;self.analysis=analysis

@contextmanager
def defer_results():
    token=_deferred.set(True)
    try:yield
    finally:_deferred.reset(token)

def resolve_results(value,check=None):
    memo={}
    def resolve(item):
        if check:check()
        if isinstance(item,Deferred):
            key=(id(item.value),item.analysis)
            if key not in memo:memo[key]=analysis_pack(item.value) if item.analysis else pack(item.value,upgrade=True)
            return memo[key]
        if isinstance(item,dict):return {k:resolve(v) for k,v in item.items()}
        if isinstance(item,list):return [resolve(v) for v in item]
        return item
    return resolve(value)


def _default(value):
    if value is pd.NA:return None
    return value.tolist() if isinstance(value,np.ndarray) else value.item()

def _frame_token(frame):
    digest=hashlib.blake2b(digest_size=20)
    digest.update(pd.util.hash_pandas_object(frame,index=True).values.tobytes())
    digest.update(json.dumps([list(frame.columns),[str(d) for d in frame.dtypes],frame.attrs],sort_keys=True,default=_default).encode())
    return digest.digest()

def _remember(value,token,encoded):
    key=id(value)
    _cache[key]=(weakref.ref(value,lambda reference,key=key:_cache.pop(key,None)),token,encoded)
    return encoded

def _binary_frame(frame):
    arrays={};codecs=[]
    def encode(key,values):
        values=np.asarray(values)
        if values.dtype.kind=='O':
            arrays[key]=np.frombuffer(json.dumps(values.tolist(),default=_default).encode(),dtype=np.uint8);return 'json'
        arrays[key]=values;return 'array'
    for i,column in enumerate(frame.columns):codecs.append(encode('c'+str(i),frame[column].to_numpy()))
    if isinstance(frame.index,pd.RangeIndex):index=['range',frame.index.start,frame.index.stop,frame.index.step]
    else:index=[encode('index',frame.index.to_numpy())]
    header=dict(columns=list(frame.columns),codecs=codecs,index=index,attrs=frame.attrs)
    arrays['header']=np.frombuffer(json.dumps(header,default=_default).encode(),dtype=np.uint8)
    stream=io.BytesIO();np.savez_compressed(stream,**arrays)
    return base64.b64encode(stream.getvalue()).decode('ascii')

def pack(value,upgrade=False):
    if value is None:return None
    if _deferred.get():return Deferred(value)
    original=value;token=None
    if isinstance(value,pd.DataFrame):
        token=_frame_token(value);cached=_cache.get(id(value))
        if cached and cached[0]() is value and cached[1]==token and (not upgrade or cached[2].startswith('UEs')):return cached[2]
        return _remember(original,token,_binary_frame(value))
    text=json.dumps(value,default=_default)
    return base64.b64encode(zlib.compress(text.encode(),6)).decode('ascii')

def unpack(value,frame=False):
    if value is None:return None
    encoded=value;payload=base64.b64decode(value)
    if frame and payload.startswith(b'PK'):
        with np.load(io.BytesIO(payload),allow_pickle=False) as archive:
            header=json.loads(archive['header'].tobytes().decode())
            def decode(key,codec):return json.loads(archive[key].tobytes().decode()) if codec=='json' else archive[key]
            index=header['index'];index=pd.RangeIndex(*index[1:]) if index[0]=='range' else decode('index',index[0])
            result=pd.DataFrame({column:decode('c'+str(i),codec) for i,(column,codec) in enumerate(zip(header['columns'],header['codecs']))},index=index,copy=False)
            result.attrs=header.get('attrs',{})
    else:
        text=zlib.decompress(payload).decode();value=json.loads(text)
        if not frame:return value
        result=pd.read_json(io.StringIO(value['table']),orient='split');result.attrs=value.get('attrs',{})
    _remember(result,_frame_token(result),encoded)
    return result

def analysis_pack(result):
    if result is None:return None
    if _deferred.get():return Deferred(result,analysis=True)
    # Avoid dataclasses.asdict deep-copying every trial matrix on each snapshot.
    payload=dict(settings=asdict(result.settings),channels={k:vars(c) for k,c in result.channels.items()},warnings=result.warnings,sources=result.sources)
    digest=hashlib.blake2b(digest_size=20)
    for channel in result.channels.values():
        for key in ('time','matrix','mean','sem','sd','n'):digest.update(np.ascontiguousarray(getattr(channel,key)).tobytes())
        digest.update(json.dumps([channel.name,channel.metric,channel.labels,channel.metadata],default=_default).encode())
    digest.update(json.dumps([payload['settings'],result.warnings,result.sources],default=_default).encode());token=digest.digest();cached=_cache.get(id(result))
    if cached and cached[0]() is result and cached[1]==token:return cached[2]
    return _remember(result,token,pack(payload))

def analysis_unpack(value):
    from .core import Analysis,Settings,ChannelResult
    data=unpack(value)
    if data is None:return None
    channels={}
    for key,c in data['channels'].items():
        for name in ('time','matrix','mean','sem','sd','n'):c[name]=np.asarray(c[name])
        channels[key]=ChannelResult(**c)
    return Analysis(Settings(**data['settings']),channels,data['warnings'],data['sources'])
