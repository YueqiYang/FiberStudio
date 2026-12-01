"""Wrap rotated axis titles using measured pixels and available axis height."""

def wrap_axis_labels(figure,renderer):
    changed=False
    for ax in figure.axes:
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
