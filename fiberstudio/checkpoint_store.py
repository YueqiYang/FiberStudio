"""Incremental automatic checkpoints. Formal projects remain self-contained."""
import hashlib,json,re,uuid
from pathlib import Path

def write_checkpoint(path,snapshot):
    from .updating import atomic_json
    path=Path(path);folder=path.parent/'_blobs';folder.mkdir(parents=True,exist_ok=True)
    def compact(value):
        if isinstance(value,str) and len(value)>4096:
            payload=value.encode();digest=hashlib.sha256(payload).hexdigest();target=folder/(digest+'.blob')
            if not target.exists() or target.stat().st_size!=len(payload) or hashlib.sha256(target.read_bytes()).hexdigest()!=digest:
                temporary=folder/(digest+'.'+uuid.uuid4().hex+'.new')
                try:temporary.write_bytes(payload);temporary.replace(target)
                finally:temporary.unlink(missing_ok=True)
            return {'$fiber_blob':digest}
        if isinstance(value,dict):return {k:compact(v) for k,v in value.items()}
        if isinstance(value,list):return [compact(v) for v in value]
        return value
    atomic_json(path,dict(format='fiberstudio-checkpoint',version=1,snapshot=compact(snapshot)))

def read_project_json(path):
    path=Path(path);document=json.loads(path.read_text(encoding='utf-8'))
    if document.get('format')!='fiberstudio-checkpoint':return document
    def expand(value):
        if isinstance(value,dict) and set(value)=={'$fiber_blob'}:
            digest=value['$fiber_blob']
            if not isinstance(digest,str) or not re.fullmatch('[a-f0-9]{64}',digest):raise ValueError('Invalid checkpoint reference')
            payload=(path.parent/'_blobs'/(digest+'.blob')).read_bytes()
            if hashlib.sha256(payload).hexdigest()!=digest:raise ValueError('Checkpoint data checksum mismatch')
            return payload.decode()
        if isinstance(value,dict):return {k:expand(v) for k,v in value.items()}
        if isinstance(value,list):return [expand(v) for v in value]
        return value
    return expand(document['snapshot'])
