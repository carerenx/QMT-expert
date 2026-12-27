"""Priority lists for any of the next 11 trading sessions. V185.md. No current quotes."""
import numpy as np
from order_guard import guard


def lists(codes,close,reference,lead):
    guard(type(lead) is int and 1<=lead<=11,"unsupported lead")
    guard(len(codes)==len(set(codes)) and codes[0]=="510300","bad pool")
    end = np.asarray(close,dtype=float)
    ref = np.asarray(reference,dtype=float)
    guard(end.shape==ref.shape==(20,len(codes)),"need twenty known closes")
    guard(np.isfinite(end).all() and np.isfinite(ref).all() and (end>0).all() and (ref>0).all(),"bad inputs")
    ratios = (end/ref)[lead-1:]
    scores = dict(dip=np.std(np.log(ratios),axis=0,ddof=1),jump=np.prod(ratios[:10],axis=0))
    return {k:[codes[j+1] for j in np.argsort(-v[1:],kind="stable")] for k,v in scores.items()}


def combine(ranks,k):
    guard(type(k) is int and 0<k<=len(ranks["dip"]),"bad depth")
    seen = []
    for a,b in zip(ranks["dip"][:k],ranks["jump"][:k],strict=True):
        seen.extend([a,b])
    return list(dict.fromkeys(seen))
