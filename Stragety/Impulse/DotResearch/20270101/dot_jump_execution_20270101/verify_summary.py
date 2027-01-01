from pathlib import Path
import json,statistics
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse")
OUT=ROOT/"dot_jump_execution_20270101"
R=pd.read_csv(OUT/"rounds.csv",dtype={"picks":str})
D=pd.read_csv(OUT/"daily.csv",dtype={"positions":str,"locks":str},keep_default_na=False)
F=pd.read_csv(OUT/"fills.csv",dtype={"code":str})
O=pd.read_csv(OUT/"orders.csv",dtype={"code":str})
Q=pd.read_csv(OUT/"invalid_quotes.csv",dtype={"code":str})
J=json.loads((OUT/"result.json").read_text())
assert R.runid.is_unique and len(R)==J["rounds"] and len(F)==J["fills"] and len(D)==J["days"]
R["guarded"]=R.runid.isin(Q.runid)
# Independent aggregate accounting and one-order fill reconciliation against saved ledger.
F["signed_after_fee"]=-F.side*F.qty*F.px-F.fee
agg=F.groupby("runid").agg(tradecash=("signed_after_fee","sum"),fees=("fee","sum"),fills=("qty","size"))
dvals=D.groupby("runid").tail(1).set_index("runid");orders=O.groupby("runid").size()
divs=D.groupby("runid").actions.apply(lambda xx:sum(float(v[4]) for x in xx for v in json.loads(x).values()))
for x in R.itertuples():
    if x.runid not in dvals.index:
        assert not isinstance(x.picks,str) and x.cash==50000 and x.ret==0
        continue
    q=dvals.loc[x.runid]
    a=agg.loc[x.runid] if x.runid in agg.index else dict(tradecash=0,fees=0,fills=0)
    assert abs(float(q.cash)-x.cash)<1e-6 and abs(float(q.nav)/50000-1-x.ret_mark)<1e-9
    assert abs(50000+a["tradecash"]+divs[x.runid]-x.cash-x.due)<1e-5
    assert abs(a["fees"]-x.fees)<1e-6 and a["fills"]==x.fill_count
    assert orders.get(x.runid,0)==x.order_count
    assert x.settled==(not q.positions and not q.locks and x.due==0)
    if x.settled:assert abs(x.ret-(x.cash/50000-1))<1e-9
# independently verify aggregate submitted/filled quantities per order.
group=F.groupby(["runid","day","code","side","submit"]).agg(qty=("qty","sum"),fee=("fee","sum")).reset_index()
merged=O.merge(group,on=["runid","day","code","side","submit"],how="left",suffixes=("_ord","_fill"))
merged[["qty_fill","fee_fill"]]=merged[["qty_fill","fee_fill"]].fillna(0)
assert len(merged)==len(O) and (merged.filled==merged.qty_fill).all() and np.allclose(merged.fee_ord,merged.fee_fill,atol=1e-7,rtol=0)
# Original V306 reference when start and 5 picks match, strict and no quote guard and no corporate events. Should match actual archived prior result.
v305=pd.read_csv(ROOT.parent.parent/"Stragety/Impulse/V305_rounds.csv",dtype={"start":str})
v306=pd.read_csv(ROOT.parent.parent/"Stragety/Impulse/V306_rounds.csv",dtype={"start":str})
old=v305[(v305["kind"]=="reset")&(v305["mode"]=="jump")].merge(v306[v306["mode"]=="jump"],on="start",suffixes=("_305","_306"))
old["date"]=pd.to_datetime(old.start).dt.strftime("%Y-%m-%d")
matches=[]
for x in R[(R.group=="original")&(R.variant=="top")&(R.pressure=="strict")&(R.hold==3)].itertuples():
    z=old[old.date==x.start]
    if len(z)==1 and set(x.picks.split())==set(z.iloc[0].targets.split()) and not x.guarded and not x.corp:
        q=z.iloc[0];prev=float(q.pct)/100
        matches.append(dict(start=x.start,ours=x.ret,reference=prev,delta=x.ret-prev))
pd.DataFrame(matches).to_csv(OUT/"reference_check.csv",index=False)
def period(q,p):
    if p=="early":return q[q.start<"2024-01-01"]
    if p=="late":return q[q.start>="2024-01-01"]
    return q
stats=[]
core=R[R.scope=="core"]
for (g,v,h,pressure),df in core.groupby(["group","variant","hold","pressure"]):
    for p in ("full","early","late"):
        z=period(df,p);ret=z.ret_mark
        stats.append(dict(group=g,variant=v,hold=h,pressure=pressure,period=p,n=len(z),settled=int(z.settled.sum()),guarded=int(z.guarded.sum()),mean=ret.mean(),median=ret.median(),wins=int((ret>0).sum()),full_first=(z.firstseats==5).mean(),full_end=(z.endseats==5).mean(),seats=z.endseats.mean(),ddmed=z.dd.median(),ddworst=z.dd.min(),invested=z.invested.mean(),fees=z.fees.mean(),comp=np.prod(1+ret)-1))
S=pd.DataFrame(stats);S.to_csv(OUT/"summary.csv",index=False)
paired=[]
for (g,v,h,pr),q in core.groupby(["group","variant","hold","pressure"]):
    bv="cap" if v=="cap" else "top"
    b=core[(core.group=="original")&(core.variant==bv)&(core.hold==h)&(core.pressure==pr)]
    if len(b)==0:continue
    for part in ("all","unguarded"):
        z=q.merge(b,on="start",suffixes=("","_base"))
        if part=="unguarded":z=z[~z.guarded&~z.guarded_base&z.settled&z.settled_base]
        for p in ("full","early","late"):
            x=period(z,p);delta=x.ret_mark-x.ret_mark_base
            pp=np.sort(delta.to_numpy())
            paired.append(dict(group=g,variant=v,hold=h,pressure=pr,part=part,period=p,n=len(x),net=x.ret_mark.mean(),base=x.ret_mark_base.mean(),excess=delta.mean(),trim3=pp[:-3].mean() if len(pp)>3 else None,wins=int((delta>0).sum()),full_end=(x.endseats==5).mean(),base_end=(x.endseats_base==5).mean(),ddmed=x.dd.median(),ddbase=x.dd_base.median(),unsettled=int((~x.settled|~x.settled_base).sum()),guarded=int((x.guarded|x.guarded_base).sum())))
P=pd.DataFrame(paired);P.to_csv(OUT/"paired_summary.csv",index=False)
# exact prespecified gate for external each policy, strict and half, both time halves; report both all and unguarded
G={}
for v in ("top","cap"):
    q=P[(P.group=="external")&(P.variant==v)&(P.hold==3)&P.period.isin(["early","late"])&(P.part=="all")]
    ok=(q.net>0)&(q.excess>0)&(q.trim3>0)&(q.unsettled==0)&(q.full_end>=q.base_end-.1)&(q.ddmed>=q.ddbase-.01)
    G[v]=dict(pass_gate=bool(len(q)==4 and ok.all()),passing_cells=int(ok.sum()),total_cells=len(q),guarded_pairs=int(q.guarded.sum()))
co=R[R.scope=="cohort"];cr=[]
for (g,rep),q in co.groupby(["group","rep"]):
    for p in ("full","early","late"):
        z=period(q,p);cr.append(dict(group=g,rep=rep,period=p,n=len(z),mean=z.ret_mark.mean(),dd=z.dd.median(),full_end=(z.endseats==5).mean(),guarded=z.guarded.sum(),unsettled=(~z.settled).sum()))
C=pd.DataFrame(cr);C.to_csv(OUT/"cohort_results.csv",index=False)
cs=C.groupby(["group","period"]).agg(n=("rep","size"),mean=("mean","mean"),min=("mean","min"),median=("mean","median"),max=("mean","max"),full_end=("full_end","mean"),dd=("dd","mean")).reset_index()
cs.to_csv(OUT/"cohort_summary.csv",index=False)
# capacity filter compared to same original group unfiltered, not only versus separate variant baseline
B=core[(core.hold==3)]
diff=[]
for (g,pr),z in B.groupby(["group","pressure"]):
    a=z[z.variant=="cap"];b=z[z.variant=="top"]
    if len(a)==0:continue
    x=a.merge(b,on="start",suffixes=("","_top"))
    for p in ("full","early","late"):
        q=period(x,p);r=q.ret_mark-q.ret_mark_top
        diff.append(dict(group=g,pressure=pr,period=p,n=len(q),cap=q.ret_mark.mean(),top=q.ret_mark_top.mean(),delta=r.mean(),trim3=np.sort(r)[:-3].mean(),cap_full=(q.endseats==5).mean(),top_full=(q.endseats_top==5).mean(),cap_invest=q.invested.mean(),top_invest=q.invested_top.mean()))
pd.DataFrame(diff).to_csv(OUT/"capacity_effect.csv",index=False)
status=dict(result=J,account_rechecks=len(R),order_rechecks=len(O),reference_matches=len(matches),reference_max_delta=max([abs(r["delta"]) for r in matches]or[0]),gates=G)
(OUT/"verification.json").write_text(json.dumps(status,indent=2,default=lambda x:x.item()),encoding="utf-8");print(json.dumps(status),flush=True)
show=S[(S.group.isin(["original","external","all"]))&(S.period=="full")]
print(show.to_string(index=False,float_format=lambda x:f"{x:.4f}"),flush=True)
print(P[(P.group=="external")&(P.hold==3)&(P.part=="all")].to_string(index=False,float_format=lambda x:f"{x:.4f}"),flush=True)
print(cs.to_string(index=False,float_format=lambda x:f"{x:.4f}"),flush=True)

