from pathlib import Path
import json,hashlib,math
import numpy as np
import pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_jump_decay_20270101"
R=pd.read_csv(OUT/"rounds.csv",dtype={"picks":str})
D=pd.read_csv(OUT/"daily.csv",dtype={"positions":str,"locks":str},keep_default_na=False)
F=pd.read_csv(OUT/"fills.csv",dtype={"code":str})
O=pd.read_csv(OUT/"orders.csv",dtype={"code":str})
Q=pd.read_csv(OUT/"invalid_quotes.csv",dtype={"code":str})
J=json.loads((OUT/"result.json").read_text());assert R.runid.is_unique and len(R)==J["rounds"] and len(F)==J["fills"] and len(D)==J["days"]
R["guarded"]=R.runid.isin(Q.runid)
# verify saved daily accounts and orders independently of original execution code.
F["signed_after_fee"]=-F.side*F.qty*F.px-F.fee
agg=F.groupby("runid").agg(tradecash=("signed_after_fee","sum"),fees=("fee","sum"),fills=("qty","size"))
last=D.groupby("runid").tail(1).set_index("runid");orders=O.groupby("runid").size()
divs=D.groupby("runid").actions.apply(lambda xx:sum(float(v[4]) for x in xx for v in json.loads(x).values()))
for x in R.itertuples():
    q=last.loc[x.runid];a=agg.loc[x.runid] if x.runid in agg.index else dict(tradecash=0,fees=0,fills=0)
    assert abs(float(q.cash)-x.cash)<1e-6 and abs(float(q.nav)/50000-1-x.ret_mark)<1e-9
    assert abs(50000+a["tradecash"]+divs[x.runid]-x.cash-x.due)<1e-5
    assert abs(a["fees"]-x.fees)<1e-6 and a["fills"]==x.fill_count
    assert orders.get(x.runid,0)==x.order_count
    assert x.settled==(not q.positions and not q.locks and x.due==0)
    if x.settled:assert abs(x.ret-(x.cash/50000-1))<1e-9
g=F.groupby(["runid","day","code","side","submit"]).agg(qty=("qty","sum"),fee=("fee","sum")).reset_index()
merged=O.merge(g,on=["runid","day","code","side","submit"],how="left",suffixes=("_ord","_fill"))
merged[["qty_fill","fee_fill"]]=merged[["qty_fill","fee_fill"]].fillna(0)
assert len(merged)==len(O) and (merged.filled==merged.qty_fill).all() and np.allclose(merged.fee_ord,merged.fee_fill,atol=1e-7,rtol=0)
# Independent horizon-prefix equality: same daily state and same transactions until first exit decision.
state_cols=["day","cash","nav","due","positions","locks","actions","checks"]
run_daily={k:v.sort_values("day") for k,v in D.groupby("runid")}
run_fills={k:v.sort_values(["day","code","minute","side","submit"]).reset_index(drop=True) for k,v in F.groupby("runid")}
run_orders={k:v.sort_values(["day","code","side","submit"]).reset_index(drop=True) for k,v in O.groupby("runid")}
prefixchecks=0;fill_checks=0;order_checks=0
for (g,v,day,pressure),z in R.groupby(["group","variant","start","pressure"]):
    assert len(z)==3 and set(z.hold)=={1,2,3}
    zz=z.set_index("hold");long=zz.loc[3].runid
    for h in (1,2):
        rn=zz.loc[h].runid
        a=run_daily[rn].iloc[:h];b=run_daily[long].iloc[:h]
        pd.testing.assert_frame_equal(a[state_cols].reset_index(drop=True),b[state_cols].reset_index(drop=True),rtol=0,atol=1e-8)
        cutoff=a.day.iloc[-1]
        if rn in run_fills or long in run_fills:
            f1=run_fills.get(rn,pd.DataFrame(columns=F.columns));f2=run_fills.get(long,pd.DataFrame(columns=F.columns))
            f1=f1[f1.day<=cutoff].drop(columns="runid");f2=f2[f2.day<=cutoff].drop(columns="runid")
            pd.testing.assert_frame_equal(f1.reset_index(drop=True),f2.reset_index(drop=True),check_dtype=False,rtol=0,atol=1e-8);fill_checks+=len(f1)
        if rn in run_orders or long in run_orders:
            o1=run_orders.get(rn,pd.DataFrame(columns=O.columns));o2=run_orders.get(long,pd.DataFrame(columns=O.columns))
            o1=o1[o1.day<=cutoff].drop(columns="runid");o2=o2[o2.day<=cutoff].drop(columns="runid")
            pd.testing.assert_frame_equal(o1.reset_index(drop=True),o2.reset_index(drop=True),check_dtype=False,rtol=0,atol=1e-8);order_checks+=len(o1)
        prefixchecks+=h
old=pd.read_csv(ROOT/"dot_jump_execution_20270101/rounds.csv")
prev=old[(old.scope=="core")&(old.variant=="top")].merge(R[(R.variant=="top")&(R["sample"]=="main")],on=["runid"],suffixes=("_old","_new"))
assert len(prev)==756 and np.allclose(prev.ret_mark_old,prev.ret_mark_new,rtol=0,atol=1e-9) and np.allclose(prev.dd_old,prev.dd_new,rtol=0,atol=1e-9)
# Selected policy is identical pre-exit state, then fixed horizon execution triggered only by known close(s).
pols=["market","rel","both"];adapt=[]
for (g,v,day,pressure),z in R.groupby(["group","variant","start","pressure"]):
    zz=z.set_index("hold");b=zz.loc[3]
    for pol in pols:
        h=int(b[pol]);a=zz.loc[h]
        adapt.append(dict(group=g,variant=v,start=day,pressure=pressure,sample=b["sample"],policy=pol,hold=h,runid=a.runid,ret=a.ret_mark,baseline=b.ret_mark,delta=a.ret_mark-b.ret_mark,dd=a.dd,base_dd=b.dd,settled=a.settled and b.settled,guarded=a.guarded or b.guarded,fees=a.fees,base_fees=b.fees))
A=pd.DataFrame(adapt);A.to_csv(OUT/"adaptive_rounds.csv",index=False)
def parts(q):
    main=q[q["sample"]=="main"];supp=q[q["sample"]=="supplemental"]
    return [("main",main),("early",main[main.start<"2024-01-01"]),("late",main[main.start>="2024-01-01"]),("supplemental",supp)]
fixed=[]
for (g,v,h,pr),z in R.groupby(["group","variant","hold","pressure"]):
    for p,q in parts(z):
        fixed.append(dict(group=g,variant=v,hold=h,pressure=pr,period=p,n=len(q),mean=q.ret_mark.mean(),median=q.ret_mark.median(),dd=q.dd.median(),worst=q.dd.min(),settled=q.settled.sum(),guarded=q.guarded.sum(),fees=q.fees.mean(),wins=(q.ret_mark>0).sum()))
S=pd.DataFrame(fixed);S.to_csv(OUT/"fixed_summary.csv",index=False)
sums=[];ung=[]
for (g,v,pr,pol),z in A.groupby(["group","variant","pressure","policy"]):
    for p,q in parts(z):
        q=q.sort_values("start");n=len(q)
        ret=R[(R.group==g)&(R.variant==v)&(R.pressure==pr)&R.start.isin(q.start)].pivot(index="start",columns="hold",values="ret_mark").loc[q.start]
        matrix=ret[[1,2,3]].to_numpy();hh=q.hold.to_numpy()-1;actual=matrix[np.arange(n),hh].mean()
        assert abs(actual-q.ret.mean())<1e-9
        counts=np.bincount(hh,minlength=3);expected=float(matrix.mean(axis=0)@counts/n)
        seed=int.from_bytes(hashlib.sha256(f"20270101/{g}/{v}/{pr}/{pol}/{p}".encode()).digest()[:8],"little")
        rng=np.random.default_rng(seed);draws=np.array([matrix[np.arange(n),rng.permutation(hh)].mean() for _ in range(500)])
        percentile=float((draws<actual-1e-12).mean()+.5*(abs(draws-actual)<=1e-12).mean())
        r=dict(group=g,variant=v,pressure=pr,policy=pol,period=p,n=n,net=actual,base=q.baseline.mean(),delta=q.delta.mean(),
               trim3=np.sort(q.delta.to_numpy())[:-3].mean(),early1=int(counts[0]),early2=int(counts[1]),normal3=int(counts[2]),avg_hold=q.hold.mean(),expected=expected,timing=actual-expected,percentile=percentile,dd=q.dd.median(),base_dd=q.base_dd.median(),settled=int(q.settled.all()),guarded=int(q.guarded.sum()),wins=int((q.delta>0).sum()))
        sums.append(r)
        u=q[~q.guarded&q.settled]
        ung.append(dict(group=g,variant=v,pressure=pr,policy=pol,period=p,n=len(u),delta=u.delta.mean(),trim3=np.sort(u.delta.to_numpy())[:-3].mean() if len(u)>3 else None))
U=pd.DataFrame(ung);U.to_csv(OUT/"unguarded_summary.csv",index=False)
X=pd.DataFrame(sums);X.to_csv(OUT/"adaptive_summary.csv",index=False)
G={}
for pol in pols:
    passed=[];sup=[]
    for g in R.group.unique():
        q=X[(X.group==g)&(X.variant=="top")&(X.policy==pol)&X.period.isin(["early","late"])]
        ok=(q.n>=10)&(q.net>0)&(q.trim3>0)&(q.timing>0)&(q.percentile>=.75)&(q.dd>=q.base_dd-.01)&(q.settled==1)
        if len(ok)==4 and ok.all():passed.append(g)
        sp=X[(X.group==g)&(X.variant=="top")&(X.policy==pol)&(X.period=="supplemental")]
        if len(sp)==2 and (sp.delta>0).all() and (sp.settled==1).all():sup.append(g)
    G[pol]=dict(passed=passed,supplemental_pass=sup,pass_gate="original" in passed and "external" in passed and len(set(passed)&{"E","F","C","D","V84","peer72"})>=4 and "original" in sup and "external" in sup)
# Segment decomposition in price-only baskets.
P=pd.read_csv(OUT/"price_decay.csv");ps=[]
for (g,v,seg),z in P.groupby(["group","variant","segment"]):
    for p,q in parts(z):
        ps.append(dict(group=g,variant=v,segment=seg,period=p,n=len(q),stock=q.stock.mean(),etf=q.etf.mean(),excess=q.excess.mean(),median_excess=q.excess.median(),positive=int((q.excess>0).sum())))
PS=pd.DataFrame(ps);PS.to_csv(OUT/"decay_summary.csv",index=False)
# Signal predictive check: condition flags at close 1, and close2 among not triggered at close1, 
# compare continuation net benefit (fixed3 versus exiting immediately next session).
dec=pd.read_csv(OUT/"decisions.csv");pred=[]
for (g,v),z in dec.groupby(["group","variant"]):
    if v!="top":continue
    for pol in pols:
        d1=z[z.decision_after==1].set_index("start")[pol];d2=z[z.decision_after==2].set_index("start")[pol]
        for pressure in ("strict","half"):
            rr=R[(R.group==g)&(R.variant==v)&(R.pressure==pressure)]
            for p,q in parts(rr):
                mat=q.pivot(index="start",columns="hold",values="ret_mark")
                for j,flag in [(1,d1),(2,d2)]:
                    f=flag.reindex(mat.index)
                    eligible=~d1.reindex(mat.index) if j==2 else pd.Series(True,index=mat.index)
                    for activated in (True,False):
                        ix=eligible&(f==activated)
                        cont=(mat[3]-mat[j])[ix]
                        pred.append(dict(group=g,policy=pol,pressure=pressure,period=p,decision_after=j,activated=activated,n=len(cont),continue_mean=cont.mean(),continue_median=cont.median()))
pd.DataFrame(pred).to_csv(OUT/"condition_diagnostic.csv",index=False)
status=dict(result=J,account_rechecks=len(R),order_rechecks=len(O),prefix_account_checks=prefixchecks,prefix_fill_checks=fill_checks,prefix_order_checks=order_checks,prior_model_matches=len(prev),adaptive_paths=len(A),gates=G)
(OUT/"verification.json").write_text(json.dumps(status,indent=2,default=lambda x:x.item()),encoding="utf-8")
print(json.dumps(status),flush=True)
print(S[(S.group.isin(["original","external","all"]))&(S.variant=="top")&(S.period=="main")].to_string(index=False,float_format=lambda x:f"{x:.5f}"),flush=True)
print(X[(X.group.isin(["original","external"]))&(X.variant=="top")&(X.period.isin(["main","early","late","supplemental"]))].to_string(index=False,float_format=lambda x:f"{x:.5f}"),flush=True)

