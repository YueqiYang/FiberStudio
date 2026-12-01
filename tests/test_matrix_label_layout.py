import numpy as np
from matplotlib.figure import Figure
from matplotlib.backends.backend_agg import FigureCanvasAgg
from fiberstudio.legend_sync import install_legend_sync


def test_matrix_numbers_and_tick_labels_do_not_overlap_at_small_sizes():
    figure=Figure(figsize=(3.4,3.2),dpi=100,layout='constrained');canvas=FigureCanvasAgg(figure);ax=figure.subplots()
    n=8;matrix=np.eye(n);ax.imshow(matrix,vmin=-1,vmax=1)
    names=[f'ROI-{i//3+1}_sig_{[470,410,561][i%3]} | processed | dF_F0' for i in range(n)]
    ax._fiber_corr_labels=names
    ax.set_xticks(range(n),names,rotation=90,ha='right');ax.set_yticks(range(n),names)
    for i,j in np.ndindex(matrix.shape):ax.text(j,i,f'{matrix[i,j]:.2f}',ha='center',va='center').set_gid('correlation-value')
    install_legend_sync(figure)
    for size in ((3.4,3.2),(2.8,2.7),(7,6)):
        figure.set_size_inches(*size);canvas.draw();canvas.draw();renderer=canvas.get_renderer()
        dx,dy=np.abs(ax.transData.transform((1,1))-ax.transData.transform((0,0)))
        for text in ax.texts:
            if text.get_visible():
                box=text.get_window_extent(renderer);assert box.width<dx and box.height<dy
        for axis in (ax.xaxis,ax.yaxis):
            boxes=[label.get_window_extent(renderer) for label in axis.get_ticklabels() if label.get_visible()]
            for a,b in zip(boxes,boxes[1:]):assert not a.overlaps(b)
        assert all('\n' not in label.get_text() and 'processed' not in label.get_text() for label in ax.get_yticklabels())
    assert all(text.get_visible() for text in ax.texts)
