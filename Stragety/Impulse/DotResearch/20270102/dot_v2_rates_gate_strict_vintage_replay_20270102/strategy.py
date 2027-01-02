"""465: dated-vintage correction only; same frozen rate gate and actual execution."""
from pathlib import Path
import argparse,inspect,json,hashlib,importlib.util
import numpy as np,pandas as pd
CODES=("510050","510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;o.mkdir(exist_ok=True,parents=True)
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_cross_instrument_20270102"/"strategy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 cl,adj,bars,acts,q,audit=m.load(r);c,b,ac,qual,au=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=b;acts["159915"]=ac;q["159915"]=qual
 m1=x.repair_sources(r,o,cl,bars,q)
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("510050","159915"):').replace('["sh"+c]','[("sz" if c.startswith("15") else "sh")+c]')
 exec(compile(repair,"fixed_source_repair","exec"),globals());m2=repair_sources(r,o,cl,bars,q)
 F=pd.read_csv(r/"dot_v2_treasury_full_vintage_calendar_20270102"/"strict_vintage_calendar.csv").set_index("date");assert F.index.equals(cl.index)
 old=F.copy();old.state=F.original_state;F.state=F.strict_vintage_state
 assert (old.state.eq("bear_flatten")!=F.state.eq("bear_flatten")).sum()==2
 def loadold(folder,policy):
  d=pd.read_csv(r/folder/"daily.csv",dtype={"code":str,"target":str,"pos":str}).fillna({"target":"","pos":""});return d[d.policy.isin([policy,"passive"])].copy().assign(policy=lambda t:t.policy.replace(policy,"rates"))
 orig=pd.concat([loadold("dot_v2_yield_gate_all_phase_20270102","rates_only"),loadold("dot_v2_rates_gate_cross_instrument_20270102","rates")])
 R=[];B=[];S=[];D=[];exact=0;changed=0
 cols=["date","signal_date","target","pos","qty","cash","receivable","nav","ret","gross_turn","fees"]
 for off in range(20):
  for code in CODES:
   a0=z.plans(old,code,off,"rates");a1=z.plans(F,code,off,"rates");first=int(np.flatnonzero(a1.valid)[0]);assert np.array_equal(a0.valid,a1.valid)
   pd.testing.assert_frame_equal(a1.iloc[:1000],z.plans(F.iloc[:1000],code,off,"rates"))
   i=np.arange(first,len(F)-1,20);diff=a0.state_target.iloc[i]!=a1.state_target.iloc[i]
   for j in i[diff]:D.append(dict(offset=off,code=code,date=F.index[j],old=old.state.iloc[j],new=F.state.iloc[j],old_target=a0.state_target.iloc[j],new_target=a1.state_target.iloc[j]))
   for cap in (30000,50000):
    v,b=x.execute(cl,a1,bars,acts,q,cap,True,step=20);key=dict(offset=off,code=code,capital=cap);oldv=orig[(orig.offset==off)&(orig.code==code)&(orig.capital==cap)&(orig.policy=="rates")].reset_index(drop=True);passv=orig[(orig.offset==off)&(orig.code==code)&(orig.capital==cap)&(orig.policy=="passive")].reset_index(drop=True)
    assert len(v)==len(oldv)==len(passv) and v.date.equals(oldv.date) and v.date.equals(passv.date)
    if not diff.any():
     pd.testing.assert_frame_equal(v[cols],oldv[cols],check_exact=False,check_dtype=False,atol=1e-10,rtol=1e-10);exact+=len(v)
    else:changed+=1
    for n,k in key.items():v[n]=k;b[n]=k
    R.append(v);B.append(b)
    for name,mask in [("all",np.ones(len(v),bool)),("2024+",v.date>="2024-01-01"),("2026",v.date>="2026-01-01")]:
     vv=v[mask];oo=oldv[mask];pp=passv[mask];A=z.pair(vv.set_index("date").ret,pp.set_index("date").ret);oldA=z.pair(oo.set_index("date").ret,pp.set_index("date").ret)
     S.append(dict(**key,period=name,target_changed=bool(diff.any()),strict_net=m.stats(vv)["net"],old_net=m.stats(oo)["net"],passive_net=m.stats(pp)["net"],strict_dd=m.stats(vv)["dd"],old_dd=m.stats(oo)["dd"],strict_fee=vv.fees.sum()/cap,old_fee=oo.fees.sum()/cap,**A,old_log_alpha=oldA["log_alpha"],old_trim3=oldA["trim3"],old_lo=oldA["lo"]))
 A=pd.concat(R);O=pd.concat(B);S=pd.DataFrame(S);D=pd.DataFrame(D)
 assert len(R)==160 and (A.cash>=-1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all() and A.error.max()<1e-6
 T=[]
 for (code,cap,period),g in S.groupby(["code","capital","period"]):
  assert len(g)==20
  T.append(dict(code=code,capital=cap,period=period,strict_net=g.strict_net.median(),old_net=g.old_net.median(),passive_net=g.passive_net.median(),strict_dd=g.strict_dd.median(),old_dd=g.old_dd.median(),positive=int((g.log_alpha>0).sum()),old_positive=int((g.old_log_alpha>0).sum()),ci_positive=int((g.lo>0).sum()),old_ci_positive=int((g.old_lo>0).sum()),trim_positive=int((g.trim3>0).sum()),old_trim_positive=int((g.old_trim3>0).sum())))
 T=pd.DataFrame(T)
 for n,v in [("daily",A),("orders",O),("paired",S),("phase_summary",T),("changed_decisions",D)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(accounts=len(R),rows=len(A),fills=len(O),exact_unchanged_rows=exact,affected_accounts=changed,decisions=len(D),maxerr=float(A.error.max()),strict_source=m1|m2,calendar_sha=sha(r/"dot_v2_treasury_full_vintage_calendar_20270102"/"strict_vintage_calendar.csv"))
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.period=="all")].to_string(index=False));print(S[S.target_changed & (S.period=="all")].to_string(index=False))
if __name__=="__main__": main()
