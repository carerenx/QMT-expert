from pathlib import Path
import pandas as pd,numpy as np,json
P=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_jump_decay_20270101")
R=pd.read_csv(P/"rounds.csv")
D=pd.read_csv(P/"decisions.csv")
def parts(q):
    main=q[q["sample"]=="main"]
    return [("main",main),("early",main[main.start<"2024-01-01"]),("late",main[main.start>="2024-01-01"]),("supplemental",q[q["sample"]=="supplemental"])]
# Exploratory contrast, not an additional preregistered exit candidate.
rows=[]
for (group,pressure),r in R[R.variant=="top"].groupby(["group","pressure"]):
    dec=D[(D.group==group)&(D.variant=="top")&(D.decision_after==1)].set_index("start")
    for period,q in parts(r):
        x=q.pivot(index="start",columns="hold",values="ret_mark")
        rel=dec.rel.reindex(x.index)
        continuation=x[3]-x[1];w=continuation[rel];s=continuation[~rel]
        rows.append(dict(group=group,pressure=pressure,period=period,weak_n=len(w),strong_n=len(s),weak_mean=w.mean(),strong_mean=s.mean(),weak_median=w.median(),strong_median=s.median(),contrast=w.mean()-s.mean(),weak_trim3=np.sort(w)[:-3].mean() if len(w)>3 else None,strong_trim3=np.sort(s)[:-3].mean() if len(s)>3 else None,weak_positive=int((w>0).sum()),strong_positive=int((s>0).sum())))
X=pd.DataFrame(rows);X.to_csv(P/"exploratory_reversal.csv",index=False)
rank=[]
for (group,pressure,hold),z in R[R.group.isin(["original","external","all"])].groupby(["group","pressure","hold"]):
    for period,q in parts(z):
        x=q.pivot(index="start",columns="variant",values="ret_mark")
        for v in ["next","rank11_15","rank16_20","matched_random"]:
            delta=x[v]-x.top
            rank.append(dict(group=group,pressure=pressure,hold=hold,period=period,variant=v,n=len(delta),ret=x[v].mean(),top=x.top.mean(),delta=delta.mean(),trim3=np.sort(delta)[:-3].mean(),win=int((delta>0).sum())))
B=pd.DataFrame(rank);B.to_csv(P/"rank_paired_exploratory.csv",index=False)
print(X[(X.group.isin(["original","external","all"]))&(X.pressure=="strict")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print(B[(B.group=="all")&(B.hold==3)&(B.pressure=="strict")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))
print(B[(B.group=="original")&(B.hold==3)&(B.pressure=="strict")&(B.period=="main")].to_string(index=False,float_format=lambda x:f"{100*x:.3f}"))

