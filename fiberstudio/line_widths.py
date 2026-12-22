"""Independent display widths in points. Zero restores the artist's own default."""
import math

DEFAULTS=dict(trace=0.,axis=0.,event=0.)
current=DEFAULTS.copy()


def normalized(values):
    result=DEFAULTS.copy()
    if isinstance(values,dict):
        for key in result:
            value=values.get(key)
            if isinstance(value,(int,float)) and math.isfinite(value) and 0.1<=value<=10:
                result[key]=round(value,1)
    return result


def apply_width(artist,kind):
    width=current[kind]
    original=getattr(artist,'_fiber_original_width',None)
    if width:
        if original is None:artist._fiber_original_width=artist.get_linewidth()
        if artist.get_linewidth()!=width:artist.set_linewidth(width)
    elif original is not None:
        artist.set_linewidth(original)
        del artist._fiber_original_width


def plot_trace(ax,*args,**kwargs):
    lines=ax.plot(*args,**kwargs)
    for line in lines:
        line._fiber_signal_line=True
        apply_width(line,'trace')
    return lines


def sync_widths(figure):
    for ax in figure.axes:
        for spine in ax.spines.values():apply_width(spine,'axis')
        for line in ax.lines:
            if getattr(line,'_fiber_signal_line',False):apply_width(line,'trace')
            elif (line.get_gid() or '').startswith('event-'):apply_width(line,'event')

