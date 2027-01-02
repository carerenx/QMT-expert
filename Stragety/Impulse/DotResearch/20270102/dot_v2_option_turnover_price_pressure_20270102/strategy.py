"""Study523: option turnover-price pressure and ETF rotation; no brokerage."""
from pathlib import Path
import argparse,hashlib,importlib.util,json
import numpy as np,pandas as pd
P=("mapped","intensity_only","price20","inverse","lagged","momentum","first_hold","second_hold","equal")
STEP=20
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def source(r,o):
 p=r/"dot_sse_option_daily_20270102";man=json.loads((p/"source_manifest.json").read_text());R=[]
 for z in man:
  f=p/"raw"/(z["date"]+".json");assert sha(f)==z["sha256"];t=f.read_text(encoding="utf8");v=json.loads(t[t.index("{"):t.rindex("}")+1])["result"];assert len(v)==z["rows"]
  for x in v:
   assert x["TRADE_DATE"].replace("-","")==z["date"]
   def n(key):return float(x[key].replace(",",""))
   a,b,c,d=(n(k) for k in ("CALL_VOLUME","PUT_VOLUME","LEAVES_CALL_QTY","LEAVES_PUT_QTY"));assert a+b==n("TOTAL_VOLUME") and c+d==n("LEAVES_QTY")
   if a>0 and x["CP_RATE"] not in ("-",""):assert abs(100*b/a-n("CP_RATE"))<=.0051
   R.append(dict(date=x["TRADE_DATE"],code=x["SECURITY_CODE"],call_volume=a,put_volume=b,call_oi=c,put_oi=d,pcr=b/a if a>0 else np.nan,oi_pcr=d/c if c>0 else np.nan))
 V=pd.DataFrame(R);assert not V.duplicated(["date","code"]).any()
 old=r/"dot_option_risk_forecast_20270102"/"source_aggregate.csv";q=pd.read_csv(old,dtype={"code":str})
 cols=list(V.columns);pd.testing.assert_frame_equal(V.sort_values(["date","code"])[cols].reset_index(drop=True),q.sort_values(["date","code"])[cols].reset_index(drop=True),check_dtype=False,rtol=1e-12,atol=1e-12)
 W=V[V.code.isin(("510050","510300","510500"))].sort_values(["date","code"]);W.to_csv(o/"option_aggregate.csv",index=False)
 A=dict(dates=len(man),rows=len(V),three_codes=len(W),exact_prior_rows=len(V),source_sha=sha(p/"source_manifest.json"),aggregate_sha=sha(o/"option_aggregate.csv"));return W,A
def features(A,V,codes):
 V=V.copy();V["intensity"]=(V.call_volume+V.put_volume)/(V.call_oi+V.put_oi).groupby(V.code).shift(1)
 W=V.pivot(index="date",columns="code",values="intensity").reindex(A.index)[list(codes)]
 Z=np.log(W.where(W>0));z=(Z.rolling(5,min_periods=5).median()-Z.shift(5).rolling(60,min_periods=60).median()).shift(1)
 vol=z[codes[0]]-z[codes[1]];price=np.log(A[codes[0]]/A[codes[0]].shift(20))-np.log(A[codes[1]]/A[codes[1]].shift(20))
 F=pd.DataFrame(dict(volume=vol,oi=price,known_date=pd.Series(A.index,index=A.index).shift(1),valid=vol.notna()&price.notna()&A[list(codes)].shift(60).notna().all(axis=1)),index=A.index)
 return F
def plans(A,F,codes,off):
 a,b=codes;first=int(np.flatnonzero(F.valid)[0])+off;valid=np.arange(len(F))>=first;cur={p:a for p in ("mapped","intensity_only","price20","momentum")};cur["inverse"]=b;previous=a;D=[];all_targets={p:pd.Series(a,index=A.index) for p in P if p!="equal"}
 for i in range(first,len(F)-1,STEP):
  row=F.iloc[i];label="unknown_hold"
  if row.valid:
   if row.volume>0 and row.oi<0:cur["mapped"]=b;cur["inverse"]=a;label="first_pressure"
   elif row.volume<0 and row.oi>0:cur["mapped"]=a;cur["inverse"]=b;label="second_pressure"
   else:label="mixed_hold"
   if row.volume>0:cur["intensity_only"]=b
   elif row.volume<0:cur["intensity_only"]=a
   if row.oi>0:cur["price20"]=a
   elif row.oi<0:cur["price20"]=b
  cur["momentum"]=A[list(codes)].pct_change(60).iloc[i].idxmax()
  targets=dict(**cur,lagged=previous,first_hold=a,second_hold=b);previous=cur["mapped"]
  for p,t in targets.items():all_targets[p].iloc[i]=t
  assert row.known_date<A.index[i]
  D.append(dict(signal_date=A.index[i],source_date=row.known_date,relative_option_intensity=row.volume,relative_price20=row.oi,state=label,**targets))
 # Targets are consumed only at fixed 20-session decisions, never the intervening rows.
 F0=pd.DataFrame(D);out={p:pd.DataFrame(dict(state="scheduled",state_target=t,valid=valid),index=A.index) for p,t in all_targets.items()}
 return out,F0
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 x=module(r/"dot_v2_global_vol_curve_regime_20270102"/"strategy.py");m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");base=module(r/"dot_v2_m2_stable_rising_older_independent_20270102"/"strategy.py");z=module(r/"dot_v2_rates_gate_older_independent_20270102"/"strategy.py");style=module(r/"dot_v2_chinabond_credit_style_rotation_20270102"/"strategy.py")
 V,proof=source(r,o);cl,A,bars,ac,q,_=m.load(r);x.CODES=("510050","510300","510500");x.repair_sources(r,o,cl,bars,q)
 R=[];O=[];S=[];K=[];D=[]
 for sample,codes,lo,hi,split in (("transfer_50_300",("510050","510300"),"2020-01-01","2022-09-16","2021-07-01"),("main_300_500",("510300","510500"),"2022-09-19","2026-12-31","2025-01-01")):
  mask=(A.index>=lo)&(A.index<=hi);B=A.loc[mask,list(codes)];C=cl.loc[mask,list(codes)];M={c:bars[c][mask] for c in codes};Q={c:q[c][mask] for c in codes}
  F=features(B,V,codes);cut=len(B)//2;pd.testing.assert_frame_equal(F.iloc[:cut],features(B.iloc[:cut],V,codes));v=V.copy();v.loc[v.date>B.index[cut-1],["call_volume","put_volume"]]*=100;pd.testing.assert_frame_equal(F.iloc[:cut],features(B,v,codes).iloc[:cut])
  for off in range(STEP):
   W,d=plans(B,F,codes,off);d["sample"]=sample;d["offset"]=off;D.append(d)
   WW,_=plans(B.iloc[:cut],F.iloc[:cut],codes,off)
   for p in WW:pd.testing.assert_frame_equal(WW[p].iloc[:-STEP],W[p].iloc[:cut-STEP])
   for cap in (30000,50000):
    for pressure in (False,True):
     paths={}
     def run(w,c):return x.execute(C,w,M,ac,Q,c,pressure,step=STEP)
     for p in P:
      if p=="equal":
       a1,b1=run(W["first_hold"],cap//2);a2,b2=run(W["second_hold"],cap-cap//2);u=style.equal(a1,a2,cap);b=pd.concat([b1,b2],ignore_index=True)
      else:u,b=run(W[p],cap)
      key=dict(sample=sample,offset=off,capital=cap,pressure=pressure,policy=p);paths[p]=u.set_index("date").ret
      for k,v0 in key.items():u[k]=v0;b[k]=v0
      R.append(u);O.append(b)
      for win,msk in (("all",np.ones(len(u),bool)),("early",u.date<split),("late",u.date>=split)):
       w=u[msk];S.append(dict(**key,window=win,**base.stats(w,cap),turnover=w.gross_turn.sum()/cap))
     for p in P[1:]:
      aa=paths["mapped"];bb=paths[p];assert aa.index.equals(bb.index)
      for win,msk in (("all",np.ones(len(aa),bool)),("early",aa.index<split),("late",aa.index>=split)):
       K.append(dict(sample=sample,offset=off,capital=cap,pressure=pressure,window=win,control=p,**z.pair(aa[msk],bb[msk])))
  print(sample,len(R),flush=True)
 R=pd.concat(R,ignore_index=True);O=pd.concat(O,ignore_index=True);S=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.concat(D,ignore_index=True);T=[]
 assert (R.cash>=-1e-6).all() and (R.error<1e-6).all() and (O.signal_date<O.date).all() and (O[O.side==1].qty%100==0).all()
 for key,f in S.groupby(["sample","capital","pressure","window","policy"]):T.append(dict(zip(["sample","capital","pressure","window","policy"],key))|dict(kind="absolute",median=f.net.median(),best=f.net.max(),worst=f.net.min(),active=f.active.median(),dd=f.dd.median(),fees=f.fees.median(),turnover=f.turnover.median()))
 for key,f in K.groupby(["sample","capital","pressure","window","control"]):T.append(dict(zip(["sample","capital","pressure","window","policy"],key))|dict(kind="relative",median=f.log_alpha.median(),best=f.log_alpha.max(),worst=f.log_alpha.min(),positive=int((f.log_alpha>0).sum()),ci_positive=int((f.lo>0).sum()),trim_positive=int((f.trim3>0).sum())))
 T=pd.DataFrame(T)
 for name,f in (("daily",R),("orders",O),("summary",S),("paired",K),("decisions",D),("phase_summary",T)):f.to_csv(o/(name+".csv"),index=False)
 proof.update(accounts=len(S[S.window=="all"]),daily=len(R),fills=len(O),maxerr=float(R.error.max()),prefix_future_mutation=True,strict_previous_option_session=True,distinct_nonoverlapping_period_pair_transfer=True,not_identical_asset_independent_sample=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(T[(T.capital==50000)&(T.pressure==True)&(T.window=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

