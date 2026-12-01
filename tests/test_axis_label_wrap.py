from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from fiberstudio.legend_sync import install_legend_sync


def test_rotated_axis_labels_wrap_without_overlapping_and_unwrap_when_taller():
    figure=Figure(figsize=(7,4),dpi=100,layout='constrained');canvas=FigureCanvasAgg(figure);axes=figure.subplots(3,1)
    original=['Raw Fluo.','Bleach corrected','Final signal']
    for ax,label in zip(axes,original):ax.plot([0,1],[0,1]);ax.set_ylabel(label,fontsize=25)
    install_legend_sync(figure);canvas.draw();canvas.draw();renderer=canvas.get_renderer()
    boxes=[ax.yaxis.label.get_window_extent(renderer) for ax in axes]
    assert any('\n' in ax.get_ylabel() for ax in axes)
    for ax,box in zip(axes,boxes):assert box.height<=ax.bbox.height+.5
    for top,bottom in zip(boxes,boxes[1:]):assert bottom.y1<top.y0
    figure.set_size_inches(7,13);canvas.draw();canvas.draw()
    assert [ax.get_ylabel() for ax in axes]==original
    axes[0].set_ylabel('Custom renamed title');canvas.draw()
    assert axes[0].yaxis.label._fiber_full_label=='Custom renamed title'
