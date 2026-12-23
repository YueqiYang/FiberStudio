"""Preview-only time labels; internal analysis times remain seconds."""
import numpy as np
from matplotlib.ticker import Locator,MaxNLocator,FuncFormatter
from PyQt5 import QtWidgets as W

TIME_FACTORS={'Hz':1.,'ms':.001,'s':1.,'min':60.,'h':3600.,'hh:mm:ss':1.}
TIME_MODES=['s','ms','min','h','hh:mm:ss']


def format_time(seconds,unit):
    if unit!='hh:mm:ss':return f'{seconds/TIME_FACTORS[unit]:.7g}'
    absolute=abs(float(seconds));rounded=round(absolute,3);sign='-' if seconds<0 and rounded else ''
    hours=int(rounded//3600);minutes=int(rounded%3600//60);sec=rounded%60
    tail=f'{sec:06.3f}'.rstrip('0').rstrip('.') if abs(sec-round(sec))>1e-7 else f'{int(round(sec)):02d}'
    if '.' in tail and len(tail.split('.')[0])<2:tail='0'+tail
    return f'{sign}{hours:02d}:{minutes:02d}:{tail}'


class TimeLocator(Locator):
    def __init__(self,unit,data_factor):super().__init__();self.unit=unit;self.factor=data_factor
    def __call__(self):return self.tick_values(*self.axis.get_view_interval())
    def tick_values(self,vmin,vmax):
        low,high=sorted((vmin*self.factor,vmax*self.factor))
        if self.unit=='hh:mm:ss':
            steps=[.001,.002,.005,.01,.02,.05,.1,.2,.5,1,2,5,10,15,30,60,120,300,600,900,1800,3600,7200,10800,21600,43200,86400]
            target=(high-low)/6;step=next((s for s in steps if s>=target),max(86400,np.ceil(target/86400)*86400))
            ticks=np.arange(np.floor(low/step),np.ceil(high/step)+1)*step
        else:
            factor=TIME_FACTORS[self.unit];ticks=MaxNLocator(nbins=7).tick_values(low/factor,high/factor)*factor
        return self.raise_if_exceeds(ticks/self.factor)


def apply_time_display(axes,unit,data_factor=1.,force=False):
    for ax in axes:
        if not ax.axison or not ax.get_navigate():continue
        if not force and not ax.get_xlabel().startswith(("Time","时间")) and not hasattr(ax,"_channel_key"):continue
        ax._fiber_time_axis=True
        ax.xaxis.set_major_locator(TimeLocator(unit,data_factor))
        ax.xaxis.set_major_formatter(FuncFormatter(lambda value,pos,factor=data_factor,unit=unit:format_time(value*factor,unit)))
        if ax.get_xlabel().startswith('Time') or ax.get_xlabel().startswith('时间'):ax.set_xlabel('Time ('+unit+')')


class TimeAxisControl:
    def __init__(self,canvas,get_unit,set_unit,language):
        canvas.time_axis_control=self
        self.canvas=canvas;self.get_unit=get_unit;self.set_unit=set_unit;self.language=language
        canvas.mpl_connect('button_press_event',self.press)
    def press(self,event):
        if not event.dblclick or event.button!=1:return
        if not any(ax.xaxis.label.get_text().startswith('Time') and ax.xaxis.label.contains(event)[0] for ax in self.canvas.figure.axes):return
        options=['秒 (s)','毫秒 (ms)','分钟 (min)','小时 (h)','时:分:秒'] if self.language()=='zh' else ['Seconds (s)','Milliseconds (ms)','Minutes (min)','Hours (h)','Hours:minutes:seconds']
        current=TIME_MODES.index(self.get_unit()) if self.get_unit() in TIME_MODES else 0
        value,ok=W.QInputDialog.getItem(self.canvas.window(),'时间轴显示' if self.language()=='zh' else 'Time-axis display','显示格式' if self.language()=='zh' else 'Display format',options,current,False)
        if ok:self.set_unit(TIME_MODES[options.index(value)])


def parse_time(text,unit):
    text=str(text).strip()
    if unit!='hh:mm:ss':
        value=float(text)*TIME_FACTORS[unit]
    else:
        sign=-1 if text.startswith('-') else 1;text=text.lstrip('+-');parts=text.split(':')
        if len(parts)==1:value=float(parts[0])*sign
        elif len(parts) in (2,3):
            numbers=[float(part) for part in parts]
            if any(n<0 for n in numbers) or numbers[-1]>=60 or (len(parts)==3 and numbers[1]>=60) or any(n!=int(n) for n in numbers[:-1]):
                raise ValueError('Use hh:mm:ss.sss or mm:ss.sss')
            value=sign*sum(number*60**i for i,number in enumerate(reversed(numbers)))
        else:raise ValueError('Use hh:mm:ss.sss or mm:ss.sss')
    if not np.isfinite(value):raise ValueError('Position must be finite')
    return float(value)
