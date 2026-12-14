"""Project-persisted, categorized operation records with fixed tab navigation."""
import copy,json,html
from datetime import datetime,timezone,timedelta
from PyQt5 import QtCore,QtGui,QtWidgets as W

ACTIONS={
 'skip':('跳过预处理步骤','Skip step'),'bypass':('跳过全部预处理','Bypass preprocessing'),
 'qc':('质量检查','Quality check'),'detect':('瞬变检测','Transient detection'),
 'manual':('手动添加峰','Add peak'),'remove':('删除峰','Remove peaks'),
 'video_link':('关联视频','Link video'),'video_change':('更换视频','Replace video'),
 'video_remove':('解除视频关联','Unlink video'),'apply':('视频时间同步','Video synchronization'),
 'add_event':('新增事件','Add event'),'delete_event':('删除事件','Delete events'),
 'mark':('视频打标','Video marking'),'load':('导入行为表','Import behavior'),
 'join':('行为联合分析','Behavior alignment'),'map':('空间均值热图','Spatial mean map'),
 'commit':('行为写入事件表','Import behavior events'),'export_trace':('导出分析表或报告','Export table or report'),
 'levels':('① Offset / Baseline 确认','① Offset / Baseline'),
 'bleach':('② 漂白矫正','② Bleaching correction'),
 'motion_only':('③ 运动矫正 / Ratio','③ Motion / Ratio'),
 'normalize':('④ ΔF/F0 和 Z-score 计算','④ ΔF/F0 and Z-score'),
 'pretreat':('预处理','Pretreatment'),'curves':('曲线加工','Curve processing'),
 'alignment':('事件对齐','Alignment'),'statistics':('区间统计','Interval statistics'),
 'kinetics':('动力学分析','Kinetic properties'),'relationships':('通道关系分析','Channel relationships'),
 'conditions':('条件比较','Condition comparison')}
FIELDS={'files':('文件','Files'),'channels':('通道','Channels'),'parameters':('参数','Parameters'),
 'result':('结果','Result'),'warnings':('提示','Warnings'),'error':('错误','Error')}


def serializable(value):
    if hasattr(value,'tolist'):return value.tolist()
    if hasattr(value,'item'):return value.item()
    return str(value)


class ActivityLogTabs(W.QTabWidget):
    def __init__(self,sections,language,parent=None):
        super().__init__(parent);self.sections=sections;self.language=language;self.entries=[];self.summaries={};self.editors={}
        self.setMinimumSize(0,0)
        for key,zh,en in sections:
            editor=W.QTextBrowser();editor.setMinimumSize(0,0);editor.document().setDocumentMargin(18)
            option=editor.document().defaultTextOption();option.setWrapMode(QtGui.QTextOption.WrapAtWordBoundaryOrAnywhere);editor.document().setDefaultTextOption(option)
            self.editors[key]=editor;self.addTab(editor,'')
        self.retranslate()
    def tx(self,zh,en):return zh if self.language()=='zh' else en
    def add(self,section,action,fields=None,status='completed'):
        if section not in self.editors:raise ValueError(section)
        fields=json.loads(json.dumps(fields or {},ensure_ascii=False,default=serializable))
        self.entries.append(dict(section=section,action=action,status=status,time=datetime.now(timezone(timedelta(hours=8))).strftime('%Y-%m-%d %H:%M:%S'),fields=fields))
        self.render(section)
    def setPlainText(self,text):
        self.summaries[self.sections[0][0]]=str(text);self.render(self.sections[0][0])
    def toPlainText(self):return self.currentWidget().toPlainText()
    def retranslate(self):
        for i,(key,zh,en) in enumerate(self.sections):self.setTabText(i,self.tx(zh,en));self.render(key)
    def render(self,section):
        entries=[entry for entry in self.entries if entry['section']==section]
        editor=self.editors[section];bar=editor.verticalScrollBar();position=bar.value();at_end=position>=bar.maximum()
        if not entries:
            text=self.summaries.get(section) or self.tx('尚无操作记录。执行相应步骤后显示。','No operation records yet. Run a corresponding operation to view its log.')
            editor.setPlainText(text);return
        blocks=[]
        for entry in entries:
            title=self.tx(*ACTIONS.get(entry['action'],(entry['action'],entry['action'])))
            state=self.tx('完成','Completed') if entry['status']=='completed' else self.tx('未完成','Not completed')
            blocks.append('<h3 style="color:#2e4258;font-size:14px;margin:16px 0 8px">'+html.escape(entry['time']+'  '+title+' · '+state)+'</h3>')
            for key,value in entry['fields'].items():
                label=self.tx(*FIELDS.get(key,(key,key)))
                if isinstance(value,(list,dict)):value=json.dumps(value,ensure_ascii=False,default=serializable)
                blocks.append('<p style="margin:4px 0;color:#46545e"><b>'+html.escape(label)+'</b>　'+html.escape(str(value))+'</p>')
            blocks.append('<hr>')
        editor.setHtml(''.join(blocks));bar.setValue(bar.maximum() if at_end else position)
    def snapshot(self):return copy.deepcopy(dict(entries=self.entries,summaries=self.summaries,current=self.currentIndex()))
    def restore(self,state):
        self.entries=copy.deepcopy(state.get('entries',[]));self.summaries=dict(state.get('summaries',{}));self.retranslate();self.setCurrentIndex(min(max(0,state.get('current',0)),self.count()-1))


def record_analysis(workspace,action,parameters=None,result=None,error=None):
    book=workspace.host.log if getattr(workspace,'aligned',False) else workspace.log
    fields={}
    if parameters is not None:fields['parameters']=parameters
    if result is not None:fields['result']=result
    if error:fields['error']=str(error)
    book.add('analysis',action,fields,'failed' if error else 'completed')


def restore_legacy_analysis_summary(workspace):
    book=workspace.host.log if getattr(workspace,'aligned',False) else workspace.log
    if any(entry['section']=='analysis' for entry in book.entries):return
    tables={key:len(frame) for key,frame in workspace.research.frames.items()}
    statistics=sum(len(r['statistics']) for r in workspace.records if r.get('statistics') is not None)
    kinetic=len(workspace.research.kinetic.summary)
    if not (tables or statistics or kinetic):return
    message=book.tx('已从历史项目恢复分析结果。此项目没有逐次操作日志，无法还原原始操作时间。','Saved analysis results were restored. This older project has no operation history, so original operation times are unavailable.')
    book.summaries['analysis']=message+'\n\n'+json.dumps(dict(interval_statistics_rows=statistics,kinetic_rows=kinetic,result_tables=tables),ensure_ascii=False,indent=2)
    book.render('analysis')
