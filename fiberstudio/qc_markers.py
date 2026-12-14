"""QC issue numbers follow the detail table, independently of chart zoom."""
from matplotlib.artist import Artist
from matplotlib.collections import LineCollection
from matplotlib.text import Text
from matplotlib.transforms import IdentityTransform
import numpy as np


class IssueLabels(Artist):
    def __init__(self, points):
        super().__init__()
        self.points=points
        self.set_gid('qc-numbers')
        self.set_in_layout(False)
        self.set_zorder(6)

    def draw(self,renderer):
        if not self.get_visible():return
        ax=self.axes
        box=ax.bbox
        unit=renderer.points_to_pixels(1.)
        low,high=sorted(ax.get_xlim())
        visible=[(stamp,i) for stamp,i in self.points if low<=stamp<=high]
        if not visible:return
        xs=ax.get_xaxis_transform().transform([(stamp,0) for stamp,_ in visible])[:,0]
        # Consolidate only the text at overview scale. Keep every dashed line.
        occupied=[]
        self.groups=[]
        for x,(_,i) in sorted(zip(xs,visible)):
            if self.groups and x-self.groups[-1][0]<10*unit:
                self.groups[-1][1].append(i)
            else:self.groups.append((x,[i]))
        for x,nums in self.groups:
            nums.sort()
            label=', '.join(map(str,nums))
            if len(label)>26:
                label=f'{nums[0]}–{nums[-1]}' if nums[-1]-nums[0]+1==len(nums) else f'{nums[0]} +{len(nums)-1}'
            text=Text(text=label,fontsize=8,color='#963e29',va='top',ha='center',
                      transform=IdentityTransform(),bbox=dict(boxstyle='round,pad=.18',fc='white',ec='#cb8067',lw=.6,alpha=.95))
            text.set_figure(ax.figure)
            half=text.get_window_extent(renderer).width/2+4*unit
            center=np.clip(x,box.x0+half,box.x1-half)
            lane=next((j for j,end in enumerate(occupied) if end<center-half),len(occupied))
            if lane==len(occupied):occupied.append(0.)
            occupied[lane]=center+half
            text.set_position((center,box.y1-(4+14*lane)*unit))
            text.draw(renderer)


def annotate_issues(ax,points):
    for artist in list(ax.collections)+list(ax.artists):
        if artist.get_gid() in ('qc-lines','qc-numbers'):artist.remove()
    if not points:return
    lines=LineCollection([[(t,0),(t,1)] for t,_ in points],transform=ax.get_xaxis_transform(),
                         colors='#be543b',linestyles='--',linewidths=.85,alpha=.8,zorder=3)
    lines.set_gid('qc-lines')
    ax.add_collection(lines,autolim=False)
    ax.add_artist(IssueLabels(points))

