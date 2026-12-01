"""Fit correlation labels and values to the rendered cells, including export."""
import math
from matplotlib.ticker import FixedFormatter


def fit_matrix_labels(figure,renderer):
    changed=False
    for ax in figure.axes:
        names=getattr(ax,'_fiber_corr_labels',None)
        if not names:continue
        origin=ax.transData.transform((0,0));step=ax.transData.transform((1,1))
        cell_x=abs(step[0]-origin[0]);cell_y=abs(step[1]-origin[1]);dpi=figure.dpi
        font=max(5.,min(7.,min(cell_x,cell_y)*.7*72/dpi))
        budget=max(32.,min(figure.bbox.width*.28,figure.bbox.height*.24))
        labels=[]
        for i,name in enumerate(names):
            base=name.split(' | ')[0].replace('\n',' ');label=f'{i+1}: {base}'
            prop=ax.yaxis.get_ticklabels()[0].get_fontproperties().copy();prop.set_size(font)
            while len(label)>5 and renderer.get_text_width_height_descent(label,prop,False)[0]>budget:label=label[:-2]+'…' if label.endswith('…') else label[:-1]+'…'
            labels.append(label)
        for axis,spacing in ((ax.xaxis,cell_x),(ax.yaxis,cell_y)):
            ticks=axis.get_major_ticks();stride=max(1,math.ceil(font*dpi/72*1.35/max(1.,spacing)))
            for i,(tick,label) in enumerate(zip(ticks,labels)):
                text=tick.label1;visible=(i%stride==0)
                if text.get_text()!=label:text.set_text(label);changed=True
                # FixedFormatter is also updated so Axis._update_ticks keeps these names.
                if abs(text.get_fontsize()-font)>1e-6:text.set_fontsize(font);changed=True
                if text.get_visible()!=visible:text.set_visible(visible);changed=True
            formatter=axis.get_major_formatter()
            if not isinstance(formatter,FixedFormatter) or list(formatter.seq)!=labels:
                axis.set_major_formatter(FixedFormatter(labels));changed=True
        for text in ax.texts:
            if text.get_gid()!='correlation-value':continue
            prop=text.get_fontproperties().copy();prop.set_size(7.)
            width,height,_=renderer.get_text_width_height_descent(text.get_text(),prop,False)
            size=min(7.,7.*cell_x*.78/max(1.,width),7.*cell_y*.65/max(1.,height))
            visible=size>=5.5
            if text.get_visible()!=visible:text.set_visible(visible);changed=True
            if visible and abs(text.get_fontsize()-size)>1e-6:text.set_fontsize(size);changed=True
    return changed
