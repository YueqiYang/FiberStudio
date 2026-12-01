"""Refresh legend proxy styles from the original artists before every render."""
from collections import defaultdict,deque
import numpy as np
import textwrap
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from matplotlib.collections import Collection


def sync_legends(figure,renderer=None):
    for ax in figure.axes:
        legend=ax.get_legend()
        if legend is None:continue
        legend.set_in_layout(False)
        proxies=getattr(legend,'legend_handles',getattr(legend,'legendHandles',[]))
        if not hasattr(legend,'_fiber_sources'):
            handles,labels=ax.get_legend_handles_labels();by_label=defaultdict(deque)
            for handle,label in zip(handles,labels):by_label[label].append(handle)
            legend._fiber_sources=[by_label[text.get_text()].popleft() if by_label[text.get_text()] else None for text in legend.get_texts()]
        for proxy,text,source in zip(proxies,legend.get_texts(),legend._fiber_sources):
            if source is None:continue
            if hasattr(source,'get_label'):text.set_text(source.get_label())
            if isinstance(proxy,Line2D) and isinstance(source,Line2D):
                for name in ('color','linestyle','linewidth','marker','markersize','markeredgecolor','markeredgewidth','markerfacecolor','alpha'):
                    getattr(proxy,'set_'+name)(getattr(source,'get_'+name)())
            elif isinstance(proxy,Collection) and isinstance(source,Collection):
                proxy.set_facecolor(source.get_facecolor());proxy.set_edgecolor(source.get_edgecolor());proxy.set_alpha(source.get_alpha())
            elif isinstance(proxy,Patch):
                artist=source.patches[0] if hasattr(source,'patches') and source.patches else source
                for name in ('facecolor','edgecolor','linewidth','linestyle','hatch','alpha'):
                    if not hasattr(artist,'get_'+name):continue
                    value=getattr(artist,'get_'+name)()
                    if name in ('facecolor','edgecolor') and np.ndim(value)>1:
                        if not len(value):continue
                        value=value[0]
                    if name=='linewidth' and np.ndim(value):value=value[0]
                    if name=='linestyle' and isinstance(value,list):value=value[0]
                    getattr(proxy,'set_'+name)(value)
        if renderer is not None:
            width=max(60.,ax.bbox.width*.9/max(1,getattr(legend,'_ncols',1))-40.)
            for text in legend.get_texts():
                label=text.get_text()
                if '$' in label:continue
                prop=text.get_fontproperties();sample='abcdefghijklmnopqrstuvwxyz0123456789'
                unit=renderer.get_text_width_height_descent(sample,prop,False)[0]/len(sample)
                characters=max(8,int(width/max(1,unit)))
                while True:
                    lines=[]
                    for paragraph in label.split('\n'):
                        lines.extend(textwrap.wrap(paragraph,width=characters,break_long_words=True,break_on_hyphens=False) or [''])
                    if characters<=8 or all(renderer.get_text_width_height_descent(line,prop,False)[0]<=width for line in lines):break
                    characters-=1
                text.set_text('\n'.join(lines))


def install_legend_sync(figure):
    if getattr(figure,'_fiber_legend_sync',False):return
    original=figure.draw
    def draw(renderer):
        from .axis_labels import wrap_axis_labels
        from .matrix_layout import fit_matrix_labels
        wrap_axis_labels(figure,renderer);fit_matrix_labels(figure,renderer);sync_legends(figure,renderer)
        result=original(renderer)
        labels_changed=wrap_axis_labels(figure,renderer)
        matrix_changed=fit_matrix_labels(figure,renderer)
        if labels_changed or matrix_changed:result=original(renderer)
        return result
    figure.draw=draw;figure._fiber_legend_sync=True
