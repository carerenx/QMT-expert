"""Study461: stricter within-calendar-year target exposure/turnover and local trend matched noncausal diagnostics. All phases."""
import argparse,hashlib,importlib.util,inspect,json,math
from pathlib import Path
import numpy as np,pandas as pd
CODES=("510050","510300","510500","159915")
GRID=np.r_[575:691:5,785:901:5]
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def metrics(v,total=50000,reserve=0,price=None):
 n=v.nav.to_numpy()+reserve;ret=np.r_[n[0]/total-1,n[1:]/n[:-1]-1];eq=(v.nav.to_numpy()-v.cash.to_numpy()-v.receivable.to_numpy()) if price is None else v.qty.to_numpy()*price.loc[v.date].to_numpy()
 return dict(net=n[-1]/total-1,dd=float(np.min(n/np.maximum.accumulate(np.r_[total,n])[1:]-1)),active=float((v.qty>0).mean()),exposure=float(np.mean(eq/n)),nav_final=float(n[-1])),pd.Series(ret,index=v.date)
def plan(F,code,first,mask):
 target=pd.Series("",index=F.index);valid=np.arange(len(F))>=first
 for j,v in enumerate(mask):
  if v:target.iloc[first+j*20:min(first+(j+1)*20,len(F))]=code
 return pd.DataFrame(dict(state=F.state.where(valid,"warmup"),state_target=target,valid=valid),index=F.index)
def transitions(v):return int(np.count_nonzero(np.diff(np.r_[False,v])))

def matched(F,first,mask,trend_match,seed):
 import itertools
 D=F.index.tolist();idx=np.arange(first,len(D)-1,20);assert len(idx)==len(mask)
 grouping={};blocks=[]
 for k,j in enumerate(idx):
  dates=D[j+1:min(j+21,len(D))];blocks.append(dates)
  if len(dates)==20 and dates[0][:4]==dates[-1][:4]:grouping.setdefault(dates[0][:4],[]).append(k)
 trend=F.local_trend.to_numpy()[idx];choices=[]
 for year,ks in sorted(grouping.items()):
  ks=np.array(ks);orig=mask[ks];n=len(orig)
  if n<=2:continue
  interior=int(orig[1:-1].sum());opts=[]
  for comb in itertools.combinations(range(1,n-1),interior):
   v=np.zeros(n,bool);v[0]=orig[0];v[-1]=orig[-1];v[np.array(comb,dtype=int)]=True
   if transitions(v)!=transitions(orig):continue
   if trend_match and int(np.sum(v&trend[ks]))!=int(np.sum(orig&trend[ks])):continue
   opts.append(v)
  assert len(opts)>=1 and any(np.array_equal(v,orig) for v in opts)
  choices.append((ks,opts))
 def year_counts(v):
  d={}
  for k,z in enumerate(v):
   for dt in blocks[k]:
    y=dt[:4];d[y]=d.get(y,0)+int(z)
  return d
 expected=year_counts(mask);rng=np.random.default_rng(seed);seen={mask.tobytes()};out=[]
 for attempt in range(300):
  v=mask.copy()
  for ks,opts in choices:v[ks]=opts[rng.integers(len(opts))]
  if v.tobytes() in seen:continue
  seen.add(v.tobytes())
  assert v[0]==mask[0] and v[-1]==mask[-1] and transitions(v)==transitions(mask) and year_counts(v)==expected
  if trend_match:
   for ks,_ in choices:assert int(np.sum(v[ks]&trend[ks]))==int(np.sum(mask[ks]&trend[ks]))
  out.append((len(out)+1,v))
  if len(out)==8:break
 return out
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");y=module(r/"dot_v2_us_yield_curve_state_20270102"/"strategy.py");older=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");old=module(r/"dot_v2_older_independent_source_20270102"/"daily_proxy.py");extra=module(r/"dot_v2_shock_cross_instrument_20270102"/"strategy.py")
 cl,adj,bars,acts,q,_=m.load(r);x.repair_sources(r,o,cl,bars,q);(o/"base_source_recovery_proof.json").write_bytes((o/"source_recovery_proof.json").read_bytes())
 c,z,ac,qual,_=extra.load_extra(r,"159915",m.GRID);assert c.index.equals(cl.index);cl["159915"]=c;bars["159915"]=z;acts["159915"]=ac;q["159915"]=qual
 repair=inspect.getsource(x.repair_sources).replace('for c in CODES:','for c in ("510050","159915"):').replace('["sh"+c]','[("sz" if c.startswith("15") else "sh")+c]')
 exec(compile(repair,"fixed_source_repair","exec"),globals());repair_sources(r,o,cl,bars,q)
 us,_=y.risk_source(r,r/"dot_v2_us_yield_curve_state_20270102",x);F=x.features(adj,us);assert F.state.tolist()==pd.read_csv(r/"dot_v2_us_yield_curve_state_20270102"/"state_calendar.csv").state.tolist()
 data0,adj0,act0,_=old.prepare(r,r/"dot_v2_older_independent_source_20270102");adj0=adj0.loc[adj0.index<="2019-12-31"];u0,_=older.older_us(r,r/"dot_v2_rates_gate_older_independent_20270102",x);F0=x.features(adj0,u0)
 # Identical prior engine modified only to carry explicitly provided planned mask.
 proxy=inspect.getsource(older.simulate).replace("def simulate(p,F,ac,code,cap,off,po,slip):","def simulate(p,F,ac,code,cap,off,po,slip,planned):").replace("first,active=sig(F,code,off,po);","first,active=planned;")
 exec(compile(proxy,"older_daily_proxy","exec"),globals())
 old1=pd.read_csv(r/"dot_v2_yield_gate_all_phase_20270102"/"daily.csv",dtype={"code":str});old2=pd.read_csv(r/"dot_v2_rates_gate_cross_instrument_20270102"/"daily.csv",dtype={"code":str});real=pd.concat([old1[(old1.policy=="rates_only")&(old1.capital==50000)],old2[(old2.policy=="rates")&(old2.capital==50000)]]);del old1,old2
 oldd=pd.read_csv(r/"dot_v2_rates_gate_older_independent_20270102"/"daily.csv",dtype={"code":str});oldg=oldd[(oldd.period=="old_2015_19")&(oldd.capital==50000)&(oldd.slip==.0015)&(oldd.policy=="rates")].copy();del oldd
 S=[];A=[];H=[];counts=dict(accounts=0,rows=0,fills=0,maxerr=0.)
 def record(v,b,era,off,code,policy,shift,reserve,base_ret,base_mask,k,initial_cap):
  met,ret=metrics(v,50000,reserve,data0[code].close if era=="old_proxy" else None);assert ret.index.equals(base_ret.index)
  assert (v.error<1e-6).all() and (v.cash>=-1e-6).all()
  if len(b):assert (b.signal_date<b.date).all() and (b[b.side==1].qty%100==0).all()
  key=dict(era=era,offset=off,code=code,policy=policy,shift=shift,initial_equity=initial_cap,planned_blocks=int(np.sum(k)),planned_switches=transitions(k))
  for window,mask in [("all",np.ones(len(ret),bool)),("later",ret.index>=("2017-01-01" if era=="old_proxy" else "2024-01-01"))]:
   z=ret[mask];g=base_ret[mask];t=np.cumprod(1+z.to_numpy());u=np.cumprod(1+g.to_numpy())
   ld=np.log1p(g)-np.log1p(z);ym=ld.groupby(ld.index.str[:4]).sum();mo=ld.groupby(ld.index.str[:7]).sum();S.append(dict(**key,window=window,net=t[-1]-1,base_net=u[-1]-1,log_diff=float(ld.sum()),trim3=float(mo.sum()-mo.nlargest(min(3,len(mo))).sum()),leave_best_year=float(ym.sum()-ym.max()),years_positive=int((ym>0).sum()),years=len(ym),dd=float(np.min(t/np.maximum.accumulate(np.r_[1.,t])[1:]-1)),full_exposure=met["exposure"],full_active=met["active"]))
  counts["accounts"]+=1;counts["rows"]+=len(v);counts["fills"]+=len(b);counts["maxerr"]=max(counts["maxerr"],float(v.error.max()))
  # Compact reproducible checksum and per-ledger metadata, no huge raw market redistribution.
  H.append(dict(**key,rows=len(v),fills=len(b),daily_sha256=hashlib.sha256(v.to_csv(index=False).encode("utf-8")).hexdigest()))
 for era,FF,g0 in [("actual_2020_26",F,real),("old_proxy",F0,oldg)]:
  for off in range(20):
   first=int(np.flatnonzero(FF.valid)[0])+off;idx=np.arange(first,len(FF)-1,20);mask=(FF.valid&FF.state.ne("bear_flatten")).to_numpy()[idx];cands={p:matched(FF,first,mask,tm,20270102+off+100*int(tm)+1000*(era=="old_proxy")) for p,tm in [("year_exposure_matched",False),("year_trend_matched",True)]}
   assert all(v.sum()==mask.sum() and transitions(v)==transitions(mask) and v[-1]==mask[-1] for cand in cands.values() for _,v in cand)
   exposure_target=sum(int(v)*min(20,len(FF)-1-j) for j,v in zip(idx,mask))/(len(FF)-first-1)
   for code in CODES:
    b0=g0[(g0.offset==off)&(g0.code==code)].copy();br=b0.set_index("date").ret;assert len(br)==len(FF)-first-1
    met,_=metrics(b0,price=data0[code].close if era=="old_proxy" else None)
    for window,win in [("all",np.ones(len(br),bool)),("later",br.index>=("2017-01-01" if era=="old_proxy" else "2024-01-01"))]:
     qv=np.cumprod(1+br[win].to_numpy());A.append(dict(era=era,offset=off,code=code,window=window,base_net=qv[-1]-1,base_dd=float(np.min(qv/np.maximum.accumulate(np.r_[1.,qv])[1:]-1)),base_exposure=met["exposure"],planned_exposure=exposure_target,shifts_year=len(cands["year_exposure_matched"]),shifts_trend=len(cands["year_trend_matched"])))
    for family,cand in cands.items():
     for k,v in cand:
      W=plan(FF,code,first,v)
      if era=="actual_2020_26":z,b=x.execute(cl,W,bars,acts,q,50000,True,step=20)
      else:z,b=simulate(data0[code],FF,act0[code],code,50000,off,"unused",.0015,(first,W.state_target.ne("").to_numpy()))
      record(z,b,era,off,code,family,k,0,br,mask,v,50000)
 S=pd.DataFrame(S);A=pd.DataFrame(A);H=pd.DataFrame(H);P=[]
 for key,z in S.groupby(["era","offset","code","window","policy"]):
  a=A[(A.era==key[0])&(A.offset==key[1])&(A.code==key[2])&(A.window==key[3])].iloc[0]
  P.append(dict(era=key[0],offset=key[1],code=key[2],window=key[3],policy=key[4],base_net=a.base_net,base_dd=a.base_dd,base_exposure=a.base_exposure,matched_median_net=z.net.median(),matched_median_dd=z.dd.median(),matched_median_exposure=z.full_exposure.median(),median_log_diff=z.log_diff.median(),median_trim3=z.trim3.median(),median_leave_year=z.leave_best_year.median(),worst_log_diff=z.log_diff.min(),best_log_diff=z.log_diff.max(),base_beats=float((z.log_diff>0).mean()),base_beats_all=bool((z.log_diff>0).all()),n=len(z)))
 P=pd.DataFrame(P);T=[]
 for key,z in P.groupby(["era","code","window","policy"]):T.append(dict(era=key[0],code=key[1],window=key[2],policy=key[3],phase_count=len(z),base_median_net=z.base_net.median(),matched_median_net=z.matched_median_net.median(),median_log_diff=z.median_log_diff.median(),phases_positive=int((z.median_log_diff>0).sum()),phases_trim_positive=int((z.median_trim3>0).sum()),phases_leave_year_positive=int((z.median_leave_year>0).sum()),median_controls=z.n.median(),median_base_beats=z.base_beats.median(),phases_beats_all=int(z.base_beats_all.sum()),median_base_dd=z.base_dd.median(),median_matched_dd=z.matched_median_dd.median(),median_base_exposure=z.base_exposure.median(),median_matched_exposure=z.matched_median_exposure.median()))
 T=pd.DataFrame(T)
 for n,v in [("control_paths",S),("original_gate",A),("phase_pair",P),("phase_summary",T),("daily_hashes",H)]:v.to_csv(o/(n+".csv"),index=False)
 proof=dict(**counts,all20_phases=True,exact_year_target_days_and_transitions=True,local_trend_matched_secondary=True,shifts_noncausal_diagnostic_only=True,older_daily_proxy_only=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[T.window=="all"].round(4).to_string(index=False))
if __name__=="__main__":main()

