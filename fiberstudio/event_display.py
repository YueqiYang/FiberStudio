"""Display-only event annotations shared by pretreatment previews."""
import colorsys
from .core import detect_events


def draw_events(axes,time,events):
    draw_records(axes,detect_events(time,events))


def draw_records(axes,records):
    palette=['#bf4b45','#277da8','#7b58a4','#35946c','#b87922','#b34f91','#5970b2','#718326']
    names=sorted({str(e.get('label') or e['code']) for e in records})
    colors={name:palette[i] if i<len(palette) else colorsys.hsv_to_rgb(i/max(1,len(names)),.65,.7) for i,name in enumerate(names)}
    for ax in axes:
        ax._event_records=records
        ax.add_artist(EventLayout())
        for row,event in enumerate(records):
            label=str(event.get('label') or event['code'])
            color=colors[label]
            line=ax.axvline(event['time'],color=color,alpha=.65,lw=.8,ls='--',label='_event')
            line.set_gid('event-line')
            from .line_widths import apply_width
            apply_width(line,'event')
            text=ax.annotate(label,(event['time'],.98),xycoords=ax.get_xaxis_transform(),
                             xytext=(3,0),textcoords='offset points',va='top',ha='left',
                             color=color,fontsize=8,clip_on=True)
            text._event_name=label
            text._event_row=row
            text.set_gid('event-label');text.set_in_layout(False)

def hit_event(pointer):
    ax=pointer.inaxes
    if ax is None or not hasattr(ax,'_event_records'):return None
    renderer=pointer.canvas.get_renderer()
    for text in reversed(ax.texts):
        i=getattr(text,'_event_row',None)
        if i is not None and text.get_visible() and text.get_window_extent(renderer).contains(pointer.x,pointer.y):
            return ax._event_records,i


def description(e):
    lines=[str(e.get('label') or e['code']),f"{e['time']:.6g} s"]
    if e.get('end_time') is not None:lines.append(f"→ {e['end_time']:.6g} s")
    if e.get('duration_s') is not None:lines.append(f"({e['duration_s']:.6g} s)")
    return '  '.join(lines)


def details(parent,hit,tx):
    from PyQt5 import QtWidgets as W,QtCore as Q
    from .trace_ui import TraceTable,FrameModel
    import pandas as pd
    events,row=hit
    dialog=W.QDialog(parent)
    dialog.setAttribute(Q.Qt.WA_DeleteOnClose)
    dialog.setWindowTitle(tx('事件详细信息','Event details'))
    dialog.resize(820,440)
    layout=W.QVBoxLayout(dialog)
    table=TraceTable(dialog)
    data=pd.DataFrame(events)
    first=[k for k in ('label','code','time','end_time','duration_s','created') if k in data]
    table.setModel(FrameModel(data[first+[k for k in data if k not in first]],table))
    layout.addWidget(table)
    table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
    dialog.show()
    table.selectRow(row)
    table.scrollTo(table.model().index(row,0),W.QAbstractItemView.PositionAtCenter)
    return dialog

from matplotlib.artist import Artist


class EventLayout(Artist):
    """Place labels after layout, before annotations are painted."""
    def __init__(self):
        super().__init__()
        self.set_in_layout(False)
        self.set_zorder(2.9)

    def draw(self,renderer):
        ax=self.axes
        box=ax.bbox
        unit=renderer.points_to_pixels(1)
        lanes=[]
        for text in ax.texts:
            if not hasattr(text,'_event_row'):continue
            x=ax.transData.transform((text.xy[0],0))[0]
            if not box.x0<=x<=box.x1:
                text.set_visible(False)
                continue
            font=text.get_fontproperties()
            label=text._event_name
            width=renderer.get_text_width_height_descent(label,font,False)[0]
            if width>box.width-8*unit:
                while len(label)>1 and renderer.get_text_width_height_descent(label+'…',font,False)[0]>box.width-8*unit:
                    label=label[:-1]
                label+='…'
                width=renderer.get_text_width_height_descent(label,font,False)[0]
            text.set_text(label)
            left=x+3*unit if x+width+5*unit<=box.x1 else max(box.x0+2*unit,x-width-3*unit)
            lane=next((i for i,used in enumerate(lanes) if all(left>r+2*unit or left+width<l-2*unit for l,r in used)),len(lanes))
            if (lane+1)*13*unit>box.height*.76:
                text.set_visible(False)
                continue
            if lane==len(lanes):lanes.append([])
            lanes[lane].append((left,left+width))
            text.set_visible(True)
            text.set_position(((left-x)/unit,-lane*13))

