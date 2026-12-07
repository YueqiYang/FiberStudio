"""File reading, result decompression and atomic writes off the GUI thread."""
import json
from pathlib import Path
from PyQt5 import QtCore
from .core import Source,read_table
from .checkpoint_store import read_project_json
from .pretreat import config_from_dict
from .result_cache import unpack,analysis_unpack,resolve_results
from .updating import atomic_json

def source_from_entry(entry):
    values=dict(entry);encoded=values.pop('embedded_frame',None)
    frame=unpack(encoded,frame=True) if encoded is not None else read_table(values['path'],values.get('sheet'),options=values.get('import_options'))
    if not set([values['time_col'],values['event_col']]+values['signals']).issubset(frame):raise ValueError('Source columns changed / 源文件列已更改')
    return Source(frame=frame,**values)

class ProjectIO(QtCore.QThread):
    progress=QtCore.pyqtSignal(str)
    done=QtCore.pyqtSignal(object,object)
    def __init__(self,task):super().__init__();self.task=task
    def run(self):
        try:self.done.emit(self.task(self),None)
        except Exception as error:self.done.emit(None,str(error))
        finally:self.task=None
    def check(self):
        if self.isInterruptionRequested():raise InterruptedError('Cancelled / 已取消')

def read_project(path,worker):
    worker.progress.emit('Reading project / 正在读取项目');project=read_project_json(path);worker.check()
    if project.get('format')!='fiberstudio-project' or project.get('version')!=1:raise ValueError('Unsupported project / 项目格式不受支持')
    sources=[]
    for entry in project.get('sources',[]):
        worker.check();worker.progress.emit('Reading source / 读取源文件 · '+Path(entry['path']).name)
        sources.append(source_from_entry(entry))
    records=[]
    for entry in project.get('view',{}).get('pretreat',{}).get('records',[]):
        config=config_from_dict(entry['config']);worker.check()
        record=dict(restore_stage=entry.get('stage','raw'),config=config,result=None,details=None,status='')
        for key,value in entry.get('computed',{}).items():
            worker.check();worker.progress.emit('Restoring results / 正在恢复结果 · '+key)
            record[key]=unpack(value,frame=key in ('frame','result','base_result','bleach_result','motion_result'))
        if record.get('frame') is None:record['frame']=read_table(config.path,config.sheet,min_columns=2,options=config.import_options)
        import pandas as pd
        record['statistics']=pd.DataFrame(entry['statistics']) if entry.get('statistics') is not None else None
        records.append(record)
    worker.progress.emit('Restoring alignment / 正在恢复对齐结果');worker.check()
    analysis=analysis_unpack(project.get('computed_alignment'));worker.check()
    return project,dict(sources=sources,records=records,analysis=analysis)

def write_project(path,project,fingerprint,worker):
    worker.progress.emit('Encoding results / 正在编码结果');project=resolve_results(project,worker.check);worker.check()
    worker.progress.emit('Writing project / 正在写入项目');value=fingerprint(project);project['saved_fingerprint']=value
    atomic_json(Path(path),project)
    return value
