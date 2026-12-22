"""Wrap rotated axis titles using measured pixels and available axis height."""

def wrap_axis_labels(figure,renderer):
    changed=False
    for ax in figure.axes:
        if wrap_trace_title(ax,renderer):changed=True
        for annotation in ax.texts:
            if hasattr(annotation,'_fit_parts'):
                changed=wrap_fit_annotation(annotation,renderer) or changed
        text=ax.yaxis.label
        if not text.get_visible() or text.get_rotation() not in (90,270):continue
        current=text.get_text();previous=getattr(text,'_fiber_wrapped_label',None)
        if current!=previous:text._fiber_full_label=current
        full=getattr(text,'_fiber_full_label',current)
        if not full or '$' in full:continue
        width=max(24.,ax.bbox.height*.85)
        size=text.get_fontsize();last=getattr(text,'_fiber_label_font_applied',None)
        if last is None or abs(size-last)>1e-8:text._fiber_label_font_base=size
        base=text._fiber_label_font_base;prop=text.get_fontproperties().copy();prop.set_size(base)
        longest=max((renderer.get_text_width_height_descent(word,prop,False)[0] for word in full.replace('\n',' ').split()),default=1.)
        target=max(6.,base*min(1.,width*.95/max(1.,longest)))
        if abs(size-target)>1e-8:text.set_fontsize(target);changed=True
        text._fiber_label_font_applied=target;prop=text.get_fontproperties()
        measure=lambda value:renderer.get_text_width_height_descent(value,prop,False)[0]
        lines=[]
        for paragraph in full.split('\n'):
            line=''
            for word in paragraph.split(' '):
                candidate=(line+' '+word).strip()
                if measure(candidate)<=width:line=candidate;continue
                if line:lines.append(line);line=''
                if measure(word)<=width+1e-6:line=word
                else:
                    for char in word:
                        if line and measure(line+char)>width:lines.append(line);line=''
                        line+=char
            lines.append(line)
        wrapped='\n'.join(lines)
        if current!=wrapped:text.set_text(wrapped);changed=True
        text._fiber_wrapped_label=wrapped
    return changed

def wrap_trace_title(ax,renderer):
    text=ax._left_title
    if not hasattr(text,'_trace_original'):return False
    current=text.get_text()
    if current!=getattr(text,'_trace_last',current):text._trace_original=current
    width=max(40,ax.bbox.width-6)
    font=text.get_fontproperties()
    key=(text._trace_original,int(width),renderer.points_to_pixels(1),str(font))
    if key==getattr(text,'_trace_layout',None):return False
    text._trace_layout=key
    lines=[]
    for part in text._trace_original.splitlines():
        while part:
            lo,hi=1,len(part)
            while lo<hi:
                n=(lo+hi+1)//2
                if renderer.get_text_width_height_descent(part[:n],font,False)[0]<=width:lo=n
                else:hi=n-1
            if lo<len(part):
                boundary=max(part.rfind(c,0,lo) for c in (' ','_','-'))+1
                if boundary>lo*.65:lo=boundary
            lines.append(part[:lo].rstrip())
            part=part[lo:].lstrip()
    text._trace_last='\n'.join(lines)
    if current==text._trace_last:return False
    text.set_text(text._trace_last)
    return True

def wrap_fit_annotation(annotation,renderer):
    formula,parameters=annotation._fit_parts
    width=max(1,annotation.axes.bbox.width*.96-10)
    font=annotation.get_fontproperties()
    def fits(line):
        return renderer.get_text_width_height_descent(line,font,line.startswith('$'))[0]<=width
    lines=[formula] if fits(formula) else [r'$y=C+$', '$'+formula.split('+',1)[1]]
    for row in parameters.splitlines():
        lines.extend([row] if fits(row) else row.replace('; ', ', ').split(', '))
    text='\n'.join(lines)
    if annotation.get_text()==text:
        return False
    annotation.set_text(text)
    return True
