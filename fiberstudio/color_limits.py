"""Reflect rendered color limits without triggering redraw signals."""
def show_auto_limits(minimum,maximum,images):
    images=list(images)
    if not images:return
    limits=[image.get_clim() for image in images]
    low=min(pair[0] for pair in limits);high=max(pair[1] for pair in limits)
    detail='\n'.join(f"{image.axes.get_title(loc='left') or image.axes.get_title() or i+1}: {a:.10g} … {b:.10g}" for i,(image,(a,b)) in enumerate(zip(images,limits)))
    for field,value in ((minimum,low),(maximum,high)):
        blocked=field.blockSignals(True)
        try:field.setValue(value);field.setToolTip(detail)
        finally:field.blockSignals(blocked)
