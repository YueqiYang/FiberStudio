"""Pairwise-complete Pearson correlations across all lags, using FFT sums."""
import numpy as np
from scipy.signal import correlate

def pearson_lags(x,y,kmax):
    mx=np.isfinite(x);my=np.isfinite(y)
    # Center before summation to avoid cancellation for bright signals.
    a=np.where(mx,x-(np.mean(x[mx]) if mx.any() else 0),0.)
    b=np.where(my,y-(np.mean(y[my]) if my.any() else 0),0.)
    a/=max(float(np.max(np.abs(a))),1e-300);b/=max(float(np.max(np.abs(b))),1e-300)
    mx=mx.astype(float);my=my.astype(float);center=len(x)-1
    take=slice(center-kmax,center+kmax+1)
    corr=lambda right,left:correlate(right,left,mode='full',method='fft')[take]
    n=np.rint(corr(my,mx)).astype(int);sx=corr(my,a);sy=corr(b,mx)
    xx=corr(my,a*a);yy=corr(b*b,mx);xy=corr(b,a)
    safe=np.maximum(n,1);vx=xx-sx*sx/safe;vy=yy-sy*sy/safe
    good=(n>=max(3,int(np.ceil(len(x)*.5))))&(vx>1e-20)&(vy>1e-20)
    result=np.full(len(n),np.nan);result[good]=np.clip((xy[good]-sx[good]*sy[good]/safe[good])/np.sqrt(vx[good]*vy[good]),-1,1)
    if (np.ptp(x[np.isfinite(x)]) if np.isfinite(x).any() else 0)<=1e-12 or (np.ptp(y[np.isfinite(y)]) if np.isfinite(y).any() else 0)<=1e-12:return np.full(len(n),np.nan),n
    uncertain=(n>=max(3,int(np.ceil(len(x)*.5))))&((vx<=1e-10*np.maximum(np.abs(xx),1e-300))|(vy<=1e-10*np.maximum(np.abs(yy),1e-300)))
    for index in np.flatnonzero(uncertain):
        k=index-kmax;left,right=(x[:-k],y[k:]) if k>0 else (x[-k:],y[:k]) if k<0 else (x,y)
        valid=np.isfinite(left)&np.isfinite(right);left=left[valid];right=right[valid]
        result[index]=np.corrcoef(left,right)[0,1] if np.ptp(left)>1e-12 and np.ptp(right)>1e-12 else np.nan
    return result,n
