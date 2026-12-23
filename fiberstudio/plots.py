from .line_widths import plot_trace,apply_width
import numpy as np
from matplotlib.figure import Figure
from matplotlib.legend import DraggableLegend

from .i18n import tr

ACCENT = "#405f80"
INK = "#333a42"


class LockedDraggableLegend(DraggableLegend):
    def __init__(self,legend,**kwargs):
        self._drag_lock=legend.figure.canvas.widgetlock
        super().__init__(legend,**kwargs)
    """Keep legend drags exclusive of cursors, intervals and marker selection."""
    def on_pick(self,event):
        if event.artist is not self.ref_artist or event.mouseevent.button!=1:return
        lock=self._drag_lock
        if not lock.available(self):return
        lock(self)
        try:super().on_pick(event)
        except Exception:
            if lock.isowner(self):lock.release(self)
            raise
    def on_release(self,event):
        try:super().on_release(event)
        finally:
            if self._drag_lock.isowner(self):self._drag_lock.release(self)
            owner=getattr(self,'_restore_owner',None);self._restore_owner=None
            if owner is not None and self._drag_lock.available(owner):self._drag_lock(owner)
    def disconnect(self):
        if self._drag_lock.isowner(self):self._drag_lock.release(self)
        super().disconnect()


def draggable_legend(ax,**options):
    from .legend_sync import install_legend_sync
    install_legend_sync(ax.figure)
    legend=ax.legend(**options)
    legend.set_in_layout(False)
    legend._draggable=LockedDraggableLegend(legend,use_blit=False)
    return legend


def legend_at(figure,event):
    if event.x is None or event.y is None:return None
    return next((ax.get_legend() for ax in figure.axes if ax.get_legend() is not None and ax.get_legend().get_visible() and ax.get_legend().contains(event)[0]),None)


def guard_legend_navigation(canvas,toolbar):
    """A legend drag takes priority even when the toolbar pan/zoom mode is on."""
    if getattr(toolbar,'_fiber_legend_guard',False):return
    toolbar._fiber_legend_guard=True
    for method in ('press_pan','press_zoom'):
        original=getattr(toolbar,method)
        def press(event,original=original):
            legend=legend_at(canvas.figure,event)
            if legend is None:return original(event)
            if event.button!=1:return
            drag=getattr(legend,'_draggable',None)
            if drag is None:return
            lock=canvas.widgetlock
            if lock.isowner(toolbar):lock.release(toolbar);drag._restore_owner=toolbar
            if lock.available(drag):legend.pick(event)
        setattr(toolbar,method,press)


def heat_colormap(name):
    from matplotlib.colors import LinearSegmentedColormap
    if name == "slate":
        color_map = LinearSegmentedColormap.from_list("slate", ["#355b7c", "#f7f5f0", "#aa6050"], N=256)
    elif name == "blue_yellow":
        color_map = LinearSegmentedColormap.from_list("blue_yellow",
            ["#3c3d9e", "#6878a0", "#a0a49b", "#d1cf63", "#f5e928"], N=256)
    else:
        color_map = __import__("matplotlib").colormaps[name].copy()
    color_map.set_bad("#eaece9")
    return color_map


def style_axis(ax):
    ax.spines[["top", "right"]].set_visible(False)
    for side in ("bottom", "left"):
        ax.spines[side].set_color("#d0d3d4")
        ax.spines[side].set_linewidth(.6)
    ax.tick_params(colors="#7c8389", labelsize=9, width=.6)
    ax.grid(axis="y", alpha=.20, color="#acb2b7", linewidth=.6)
    ax.set_axisbelow(True)
    for spine in ax.spines.values():apply_width(spine,"axis")


def apply_plot_font(fig, size=10):
    from matplotlib.text import Text
    scale = size / 10.
    for text in fig.findobj(Text):
        text.set_fontsize(text.get_fontsize() * scale)


def draw_mean_axis(ax, c, lang="zh", unit="s", individuals=True, show_mean=True, show_sem=True, mean_color=None, sem_color=None,mean_alpha=None,sem_alpha=.13,prepare_layers=False):
    from .core import preview_color
    channel_color=preview_color(None,c.name) or ACCENT
    mean_color=channel_color if mean_color is None else mean_color
    sem_color=channel_color if sem_color is None else sem_color
    factor = {"ms": .001, "s": 1, "min": 60, "h": 3600,"hh:mm:ss":1}[unit]
    x = c.time / factor
    if individuals or prepare_layers:
        for row in c.matrix:
            line=plot_trace(ax,x, row, color="#a9b3bd", lw=.65, alpha=.40, rasterized=True,visible=individuals)[0];line.set_gid('alignment-individual')
    if show_mean or prepare_layers:
        line=plot_trace(ax,x, c.mean, color=mean_color, alpha=mean_alpha,lw=1.8, label='均值' if lang=='zh' else 'Mean')[0];line.set_gid('alignment-mean');line._fiber_style_baseline=(mean_color,1. if mean_alpha is None else mean_alpha)
        line.set_visible(show_mean)
    if show_sem or prepare_layers:
        band=ax.fill_between(x, c.mean - c.sem, c.mean + c.sem, color=sem_color, alpha=sem_alpha, lw=0,label='± SEM');band.set_gid('alignment-sem');band._fiber_style_baseline=(sem_color,sem_alpha)
        band.set_visible(show_sem)
    if prepare_layers:
        ax.relim(visible_only=True)
        if show_sem:
            for values in (c.mean-c.sem,c.mean+c.sem):ax.update_datalim(np.column_stack((x,values)))
        ax.autoscale_view()
    apply_width(ax.axvline(0, gid='event-zero', color="#9c8d80", ls=(0, (3, 4)), lw=.8),"event")
    ax.set_ylabel(r"$\Delta F/F_0$" if c.metric == "dff" else "Band power" if c.metric=="power" else "z-score", color=INK)
    ax.set_title(f"{getattr(c, 'display_name', c.name)}    /    n = {len(c.labels)}", loc="left", color=INK, fontsize=11, pad=16)
    if show_mean or show_sem or prepare_layers:draggable_legend(ax,frameon=False, loc="upper right", fontsize=9)
    ax.set_xlabel(f"Time ({unit})")
    style_axis(ax)


def mean_figure(c, figure=None, lang="zh", unit="s", individuals=True, font_size=10, **options):
    fig = figure if figure is not None else Figure(figsize=(10, 6), facecolor="white")
    fig.clear()
    fig.set_layout_engine("constrained")
    draw_mean_axis(fig.add_subplot(111), c, lang, unit, individuals,**options)
    apply_plot_font(fig, font_size)
    return fig


def heat_row_labels(c, lang="zh", row_mode=None):
    trials = row_mode == "trials" or (row_mode is None and len(c.metadata) > 1 and len({m["file"] for m in c.metadata}) == 1)
    if trials:
        return [f"{'试次' if lang == 'zh' else 'Trial'} {i+1}" for i in range(len(c.labels))]
    return [str(m.get("animal", "")) for m in c.metadata]


def draw_heat_axis(fig, ax, c, lang="zh", unit="s", cmap="RdBu_r", limits=None, row_mode=None):
    factor = {"ms": .001, "s": 1, "min": 60, "h": 3600,"hh:mm:ss":1}[unit]
    x = c.time / factor
    step = x[1] - x[0] if len(x) > 1 else .1
    color_map = heat_colormap(cmap)
    kwargs = dict(cmap=color_map, aspect="auto", interpolation="nearest", origin="upper",
                  extent=[x[0] - step / 2, x[-1] + step / 2, len(c.labels) + .5, .5], rasterized=True)
    if limits is not None:
        kwargs.update(vmin=limits[0], vmax=limits[1])
    elif cmap in ("slate", "RdBu_r", "coolwarm"):
        finite = c.matrix[np.isfinite(c.matrix)]
        bound = max(float(np.max(np.abs(finite))) if len(finite) else 1., 1e-12)
        kwargs.update(vmin=-bound, vmax=bound)
    img = ax.imshow(np.ma.masked_invalid(c.matrix), **kwargs)
    apply_width(ax.axvline(0, gid='event-zero', color="#7f8485", lw=.7, ls=(0, (3, 4)), alpha=.7),"event")
    every = max(1, int(np.ceil(len(c.labels) / 24)))
    positions = np.arange(0, len(c.labels), every)
    names = heat_row_labels(c, lang, row_mode)
    ax.set_yticks(positions + 1, [names[i] for i in positions], fontsize=8)
    ax.set_xlabel(f"Time ({unit})")
    ax.set_ylabel(tr("row", lang))
    ax.set_title(c.display_name, loc="left", color=INK, fontsize=11, pad=16)
    for spine in ax.spines.values():
        spine.set_visible(False)
    cb = fig.colorbar(img, ax=ax, pad=.025)
    cb.set_label(r"$\Delta F/F_0$" if c.metric == "dff" else "Band power" if c.metric=="power" else "z-score")
    cb.outline.set_visible(False)


def heat_figure(c, figure=None, lang="zh", unit="s", cmap="RdBu_r", limits=None, font_size=10, row_mode=None):
    fig = figure if figure is not None else Figure(figsize=(10, 6), facecolor="white")
    fig.clear()
    fig.set_layout_engine("constrained")
    draw_heat_axis(fig, fig.add_subplot(111), c, lang, unit, cmap, limits, row_mode)
    apply_plot_font(fig, font_size)
    return fig


def panel_shape(count):
    columns = 2 if count == 4 else min(3, count)
    return int(np.ceil(count / columns)), columns


def result_panels(channels, figure, kind="mean", lang="zh", unit="s", individuals=True,
                  font_size=10, cmap="slate", limits=None, row_mode=None,show_mean=True,show_sem=True,styles=None,prepare_layers=False):
    figure.clear()
    figure.set_layout_engine("constrained")
    rows, columns = len(channels), 1
    grid = figure.add_gridspec(rows, columns)
    for i, (key, c) in enumerate(channels.items()):
        ax = figure.add_subplot(grid[i // columns, i % columns])
        ax._channel_key = key
        if kind == "mean":
            draw_mean_axis(ax, c, lang, unit, individuals,show_mean,show_sem,prepare_layers=prepare_layers,**(styles or {}).get(key,{}))
        else:
            draw_heat_axis(figure, ax, c, lang, unit, cmap, limits, row_mode)
    apply_plot_font(figure, font_size)
    return figure


def mean_layer_visibility(figure,individuals,show_mean,show_sem):
    states={'alignment-individual':individuals,'alignment-mean':show_mean,'alignment-sem':show_sem}
    for ax in figure.axes:
        for artist in list(ax.lines)+list(ax.collections):
            if artist.get_gid() in states:artist.set_visible(states[artist.get_gid()])
        legend=ax.get_legend()
        if legend is None:continue
        handles,labels=ax.get_legend_handles_labels();lookup=dict(zip(labels,handles))
        sources=getattr(legend,'_fiber_sources',[lookup.get(text.get_text()) for text in legend.get_texts()])
        for proxy,text,source in zip(legend.legend_handles,legend.get_texts(),sources):
            visible=source is not None and source.get_visible();proxy.set_visible(visible);text.set_visible(visible)
        legend.set_visible(show_mean or show_sem)


def reduce_trace(time, values, limit=30000):
    """Min/max envelope for display only; analysis always uses full resolution."""
    if len(time) <= limit:
        return time, values
    size = int(np.ceil(len(time) / (limit // 3)))
    count = len(time) // size
    blocks = values[:count * size].reshape(count, size)
    valid = np.isfinite(blocks)
    low = np.argmin(np.where(valid, blocks, np.inf), axis=1)
    high = np.argmax(np.where(valid, blocks, -np.inf), axis=1)
    # A separator point ensures missing samples in a block do not get hidden.
    sep = np.where(valid.all(axis=1), size - 1, np.argmin(valid, axis=1))
    idx = np.sort((np.arange(count)[:, None] * size + np.stack([low, high, sep], axis=1)).ravel())
    idx = np.r_[idx, np.arange(count * size, len(time))]
    return time[idx], values[idx]


def adaptive_line(ax,time,values,**options):
    """Display envelope at screen resolution; zoom retrieves original local samples."""
    import weakref
    time=np.asarray(time);values=np.asarray(values)
    initial_x,initial_y=reduce_trace(time,values,limit=max(1000,int(ax.bbox.width*4)))
    line,=plot_trace(ax,initial_x,initial_y,**options);line._fiber_full_trace=(time,values)
    state={'key':None,'updating':False}
    def update(*_):
        if state['updating']:return
        state['updating']=True
        try:
            left,right=sorted(ax.get_xlim());limit=max(1000,int(ax.bbox.width*4))
            key=(left,right,limit)
            if state['key']==key:return
            state['key']=key
            lo=max(0,int(np.searchsorted(time,left))-1);hi=min(len(time),int(np.searchsorted(time,right))+1)
            x,y=reduce_trace(time[lo:hi],values[lo:hi],limit=limit)
            line.set_data(x,y)
        finally:state['updating']=False
    line._fiber_update_trace=update;ax.callbacks.connect('xlim_changed',update)
    canvas=ax.figure.canvas
    if not hasattr(canvas,'_fiber_adaptive_lines'):
        canvas._fiber_adaptive_lines=weakref.WeakSet()
        def resized(*_):
            for artist in list(canvas._fiber_adaptive_lines):artist._fiber_update_trace()
        canvas.mpl_connect('resize_event',resized)
    canvas._fiber_adaptive_lines.add(line)
    return line
