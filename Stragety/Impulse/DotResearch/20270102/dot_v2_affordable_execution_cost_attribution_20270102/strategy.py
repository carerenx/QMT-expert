"""Fixed-order observed-bar price/fee attribution; no claim of attainable fills."""
from pathlib import Path
import argparse,json,hashlib,importlib.util
import numpy as np,pandas as pd
def mod(p):
 s=importlib.util.spec_from_file_location("k",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 z=r/"dot_v2_pulse_affordable_rank_selection_20270102";src=mod(z/"strategy.py");k=mod(z/"execution.py")
 M=pd.read_csv(z/"matrix_manifest.csv");R0=r/"dot_historical_constituent_true_5m_audit_20270102";R2=r/"dot_v2_recovered_official_status_20270102";B=pd.read_csv(R0/"matrix_manifest.csv");G=pd.read_csv(R2/"group_coverage.csv");J=pd.read_csv(R2/"recovered_manifest.csv")
 R=pd.read_csv(z/"results.csv");O=pd.read_csv(z/"orders.csv",dtype={"code":str});D=pd.read_csv(r/"dot_full_daily_actual_market_20270102"/"daily_breadth_aggregate.csv");D=D[D.excluded_group==-1].date.tolist();di={d:i for i,d in enumerate(D)}
 rows=[];trades=[];cache={}
 for e in R[R.settled].itertuples():
  if e.arm=="affordable":
   m=M[(M.date==e.date)&(M.group==e.group)&(M.capital==e.capital)].iloc[0];f=z/"matrices"/m.file;digest=m.sha
  else:
   m=B[(B.date==e.date)&(B.group==e.group)].iloc[0];g=G[(G.date==e.date)&(G.group==e.group)&(G.gate==e.gate)].iloc[0]
   if g.old_clean:f=R0/"matrices"/m.file;digest=m.sha
   else:
    jo=J[(J.date==e.date)&(J.group==e.group)&(J.gate==e.gate)].iloc[0];f=R2/jo.file;digest=jo.sha256
  key=(str(f),digest)
  if key not in cache:
   assert sha(f)==digest
   with np.load(f) as v:cache[key]=(v["dates"].tolist(),v["codes"].tolist(),v["bars"])
  days,codes,bar=cache[key];sel=O[(O.date==e.date)&(O.group==e.group)&(O.capital==e.capital)&(O.scenario==e.scenario)&(O.gate==e.gate)&(O.arm==e.arm)]
  assert len(sel)==e.orders
  fix=vw=best=fees=vwfee=bestfee=0.;notional=0.;drag=0 if e.scenario=="normal" else .001
  for t in sel.itertuples():
   j=days.index(t.day);i=np.where(k.grid==t.bar_end)[0];assert len(i)==1;i=int(i[0]);b=bar[j,i,codes.index(t.code)];assert b[4]>0 and np.isfinite(b).all()
   v=float(b[5]/b[4]);q=float(b[2] if t.side==1 else b[1]);assert b[2]-.011<=v<=b[1]+.011
   p=float(t.price);n=int(t.qty);side=int(t.side);fa=float(t.fee);fb=k.fee(n*v,side,drag);fc=k.fee(n*q,side,drag)
   assert abs(fa-k.fee(n*p,side,drag))<1e-6;assert side*(p-q)>=-.0051
   fix+=-side*n*p-fa;vw+=-side*n*v-fb;best+=-side*n*q-fc;fees+=fa;vwfee+=fb;bestfee+=fc;notional+=n*p
   trades.append(dict(date=e.date,group=e.group,capital=e.capital,scenario=e.scenario,gate=e.gate,arm=e.arm,day=t.day,bar_end=t.bar_end,code=t.code,side=side,qty=n,actual_price=p,bar_vwap=v,favorable_extreme=q,actual_fee=fa,vwap_fee=fb,best_fee=fc,vwap_price_improvement=side*n*(p-v),best_price_improvement=side*n*(p-q)))
  corporate=e.ret*e.capital-fix;assert corporate>=-1e-5 or e.corp>0
  rows.append(dict(date=e.date,group=e.group,capital=e.capital,scenario=e.scenario,gate=e.gate,mode=e.mode,arm=e.arm,changed=e.target_changed,actual=e.ret,fee_free=e.ret+fees/e.capital,vwap=(vw+corporate)/e.capital,vwap_fee_free=(vw+corporate+vwfee)/e.capital,best=(best+corporate)/e.capital,actual_fees=fees/e.capital,price_drag=(vw+vwfee-fix-fees)/e.capital,corporate_residual=corporate,notional=notional))
 P=pd.DataFrame(rows);T=pd.DataFrame(trades);P.to_csv(o/"attribution.csv",index=False);T.to_csv(o/"order_attribution.csv",index=False)
 K=["date","group","capital","scenario","gate","mode","changed"];X=P[P.arm=="affordable"].merge(P[P.arm=="baseline"],on=K,suffixes=("_new","_base"),validate="one_to_one")
 for n in ("actual","fee_free","vwap","vwap_fee_free","best","actual_fees","price_drag"):X[n+"_delta"]=X[n+"_new"]-X[n+"_base"]
 X.to_csv(o/"paired.csv",index=False);S=[]
 for subset,v in [("all",X),("changed",X[X.changed])]:
  for key,g in v.groupby(["gate","capital","scenario","mode"]):
   for pe,q in [("all",g),("2024+",g[g.date>="2024-01-01"])]:
    if not len(q):continue
    d=dict(subset=subset,gate=key[0],capital=key[1],scenario=key[2],mode=key[3],period=pe,dates=len(q))
    for n in ("actual","fee_free","vwap","vwap_fee_free","best","actual_fees","price_drag"):
     for a2 in ("base","new","delta"):d[n+"_"+a2]=q[n+"_"+a2].mean()
    S.append(d)
 U=pd.DataFrame(S);U.to_csv(o/"summary.csv",index=False);proof=dict(paths=len(P),orders=len(T),pairs=len(X),actual_fee_reproduction=True,not_an_execution_claim=True);(o/"proof.json").write_text(json.dumps(proof,indent=2))
 cols=["subset","gate","capital","mode","period","dates","actual_base","actual_new","fee_free_new","vwap_new","vwap_fee_free_new","best_new","actual_fees_new","price_drag_new","actual_delta","vwap_delta"]
 print(U[(U.scenario=="joint")&(U.gate=="regular")][cols].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()
