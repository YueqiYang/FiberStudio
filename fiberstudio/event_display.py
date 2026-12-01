"""Display-only event annotations shared by pretreatment previews."""
import colorsys
from .core import detect_events


def draw_events(axes,time,events):
    palette=['#bf4b45','#277da8','#7b58a4','#35946c','#b87922','#b34f91','#5970b2','#718326']
    records=detect_events(time,events)
    names=sorted({str(e.get('label') or e['code']) for e in records})
    colors={name:palette[i] if i<len(palette) else colorsys.hsv_to_rgb(i/max(1,len(names)),.65,.7) for i,name in enumerate(names)}
    for ax in axes:
        previous=[]
        for event in records:
            label=str(event.get('label') or event['code'])
            color=colors[label]
            line=ax.axvline(event['time'],color=color,alpha=.65,lw=.8,ls='--',label='_event')
            line.set_gid('event-line')
            x=ax.transData.transform((event['time'],0))[0]
            lane=next((i for i,end in enumerate(previous) if x>end),len(previous))
            width=max(30,len(label)*7)
            if lane==len(previous):previous.append(x+width+8)
            else:previous[lane]=x+width+8
            text=ax.annotate(label,(event['time'],.98),xycoords=ax.get_xaxis_transform(),
                             xytext=(3,-lane*13),textcoords='offset points',va='top',ha='left',
                             color=color,fontsize=8,clip_on=True)
            text.set_gid('event-label');text.set_in_layout(False)
