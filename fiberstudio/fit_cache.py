"""Bounded content-verified cache for fitted curves, safe across worker threads."""
import copy,hashlib,json,threading
from collections import OrderedDict
import numpy as np
_cache=OrderedDict();_lock=threading.RLock();_bytes=0;LIMIT=128*1024**2

def cached_fit(compute,time,adjusted,level,channel,mask,cancelled=None):
    global _bytes
    if cancelled and cancelled():raise InterruptedError('Cancelled')
    if channel.model=='none':return compute(time,adjusted,level,channel,mask,cancelled)
    from dataclasses import asdict
    digest=hashlib.blake2b(digest_size=24)
    for array in (time,adjusted,mask):
        value=np.ascontiguousarray(array);digest.update(str((value.dtype.str,value.shape)).encode());digest.update(memoryview(value).cast('B'))
    digest.update(json.dumps([level,asdict(channel)],sort_keys=True).encode());key=digest.digest()
    with _lock:
        found=_cache.get(key)
        if found is not None:_cache.move_to_end(key);return found[0].copy(),copy.deepcopy(found[1])
    curve,details=compute(time,adjusted,level,channel,mask,cancelled)
    if curve.nbytes<=LIMIT and details.get('converged',True):
        with _lock:
            if key not in _cache:
                while _cache and _bytes+curve.nbytes>LIMIT:
                    _,old=_cache.popitem(last=False);_bytes-=old[0].nbytes
                _cache[key]=(curve.copy(),copy.deepcopy(details));_bytes+=curve.nbytes
    return curve,details
