"""Exact FIFO independent dip stock P&L attribution."""
from pathlib import Path
import argparse,hashlib,json,importlib.util,collections
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def mod(p):
 s=importlib.util.spec_from_file_location("etf",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 A=np.load(r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz");D=A["dates"].tolist();C=A["codes"].tolist();di={d:i for i,d in enumerate(D)};ci={c:i for i,c in enumerate(C)}
 close=A["close"];ref=A["preclose"];trade=A["trade"];st=A["st"]
 L=mod(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,act,q,audit=L.load(r);assert cl.index.tolist()==D
 older_src=r/"dot_v2_older_independent_source_20270102";Q=mod(older_src/"daily_proxy.py");d0,older,ac0,aa=Q.prepare(r,older_src);warm=r/"dot_v2_market_synchrony_warmup_source_20270102";pre=sorted(json.loads((warm/"build_source_manifest.json").read_text()),key=lambda x:x["date"])[-60:];hist=[]
 for z in pre:
  f=warm/"raw"/(z["date"]+".csv");assert sha(f)==z["sha"];hist.append(pd.read_csv(f,dtype={"code":str}).set_index("code").reindex(C))
 def arr(k,col):return np.concatenate([np.asarray([pd.to_numeric(x[col],errors="coerce").to_numpy(float) for x in hist]),k],axis=0)
 close,ref,trade,st=arr(close,"close"),arr(ref,"preclose"),arr(trade,"tradestatus"),arr(st,"isST");allD=[z["date"] for z in pre]+D;assert len(allD)==len(close)
 (o/"warmup_manifest.json").write_text(json.dumps(pre,indent=2));aa.to_csv(o/"etf_daily_audit.csv",index=False)
 action=json.loads((r/"dot_historical_constituent_action_audit_20270102"/"issuer_proof.json").read_text(encoding="utf-8-sig"))+json.loads((r/"dot_v2_pulse_affordable_rank_selection_20270102"/"additional_issuer_proof.json").read_text())
 for name in ("dot_v2_novel_mid_jump_affordable_20270102","dot_v2_novel_large_jump_etf_validation_20270102","dot_v2_recent_cross_jump_coverage_20270102","dot_v2_novel_dip_asset_validation_20270102"):action+=json.loads((r/name/"issuer_proof.json").read_text(encoding="utf-8-sig"))
 actions={(x["code"],x["ex"]):x for x in action}
 sets=[("novel_dip","dot_v2_novel_dip_asset_validation_20270102","dot_v2_novel_dip_asset_validation_20270102")]
 rows=[];out=[];errors=[];beta_rows=[]
 for family,path,source in sets:
  d=r/path;src=r/source;M=pd.read_csv(src/"matrix_manifest.csv");M=M[M.arm=="baseline"];paths=pd.read_csv(d/"stock_paths.csv");paths=paths[paths.capital.isin([30000,50000])&paths.settled];orders=pd.read_csv(d/"stock_orders.csv",dtype={"code":str})
  for e in M.itertuples():
   f=src/"matrices"/e.file;assert sha(f)==e.sha
   with np.load(f) as F:days=F["dates"].tolist();codes=F["codes"].tolist();b=F["bars"];price=F["price"];reference=F["reference"]
   etf=codes[0];j0=di[e.date];family=pd.read_csv(src/"event_freeze.csv").set_index("date").loc[e.date,"cohort"];pd0=allD[j0:j0+60];er=np.log(older[etf]).diff().reindex(pd0).to_numpy() if j0<60 else np.log(adj[etf]).diff().reindex(pd0).to_numpy();assert len(er)==60 and np.isfinite(er).all()
   beta={}
   for c in codes[1:]:
    sym=("sh." if c.startswith("6") else "sz.")+c;k=ci[sym];u=close[j0:j0+60,k];v=ref[j0:j0+60,k];g=np.isfinite(u)&np.isfinite(v)&(u>0)&(v>0)&(trade[j0:j0+60,k]==1)&(st[j0:j0+60,k]==0)
    z=np.log(u[g]/v[g]);x=er[g];be=float(np.cov(z,x,ddof=1)[0,1]/np.var(x,ddof=1)) if len(x)>=40 and np.var(x)>0 else np.nan;beta[c]=be;beta_rows.append(dict(date=e.date,code=c,beta=be,observations=len(x),trigger=etf))
   assert np.isfinite(list(beta.values())).all()
   E=np.cumprod(price[:,0]/reference[:,0]);idxday={d:i for i,d in enumerate(days)};idxcode={c:i for i,c in enumerate(codes)};idxbar={n:i for i,n in enumerate(GRID)}
   def mark(code,day,bar):
    i=idxday[day];j=idxbar[bar];s=float(b[i,j,idxcode[code],3]);m=float(E[i]*b[i,j,0,3]/price[i,0]);assert s>0 and m>0 and np.isfinite(s) and np.isfinite(m);return s,m
   for p0 in paths[paths.date==e.date].itertuples():
    w=orders[(orders.date==e.date)&(orders.gate==p0.gate)&(orders.capital==p0.capital)&(orders.scenario==p0.scenario)].copy().sort_values(["day","bar_end","side"],kind="stable")
    lots={c:collections.deque() for c in codes[1:]};block=[]
    for z in w.itertuples():
     s,m=mark(z.code,z.day,z.bar_end)
     if z.side>0:lots[z.code].append(dict(qty=z.qty,price=z.price,s=s,m=m,day=z.day,bar=z.bar_end,fee_per=z.fee/z.qty));continue
     n=z.qty
     while n:
      assert lots[z.code];x=lots[z.code][0];a0=min(n,x["qty"]);n-=a0;x["qty"]-=a0
      entitlement=0.
      for (c,day),v in actions.items():
       if c==z.code and x["day"]<day<=z.day:
        assert v["split"]==1.;entitlement+=a0*(v["gross"]*.8-v.get("bonus_tax",0.))
      gross=a0*(z.price-x["price"]);stock_mark=a0*(s-x["s"]);execution=gross-stock_mark;market=a0*x["s"]*(m/x["m"]-1);market_beta=market*beta[z.code];residual=stock_mark+entitlement-market_beta;fees=a0*(x["fee_per"]+z.fee/z.qty)
      block.append(dict(date=e.date,family=family,gate=p0.gate,capital=p0.capital,scenario=p0.scenario,code=z.code,buy_day=x["day"],sell_day=z.day,buy_bar=x["bar"],sell_bar=z.bar_end,qty=a0,gross=gross,stock_mark=stock_mark,execution_drag=execution,market_beta1=market,market_beta=market_beta,idio_residual=residual,net_dividend=entitlement,fees=fees,net=gross+entitlement-fees))
      if x["qty"]==0:lots[z.code].popleft()
    assert not any(lots.values())
    z=pd.DataFrame(block);actual=float(p0.ret*p0.capital);net=z.net.sum();assert abs(net-actual)<0.01,(e.date,p0.gate,p0.capital,p0.scenario,net,actual)
    v={n:float(z[n].sum()/p0.capital) for n in ("gross","stock_mark","execution_drag","market_beta1","market_beta","idio_residual","net_dividend","fees","net")};assert abs(v["net"]-(v["market_beta"]+v["idio_residual"]+v["execution_drag"]-v["fees"]))<1e-9
    rows.append(dict(date=e.date,family=family,gate=p0.gate,capital=p0.capital,scenario=p0.scenario,fit_beta=float(np.mean(list(beta.values()))),actual_ret=p0.ret,ledger_error=net-actual,**v));out.extend(block)
 P=pd.DataFrame(rows);O=pd.DataFrame(out);B=pd.DataFrame(beta_rows);P.to_csv(o/"path_attribution.csv",index=False);O.to_csv(o/"fifo_lots.csv",index=False);B.to_csv(o/"prior_beta.csv",index=False)
 S=[]
 for k,w in P.groupby(["gate","capital","scenario"]):
  for family,g in [("all",w),*list(w.groupby("family"))]:
   a0={n:g[n].mean() for n in ("actual_ret","market_beta1","market_beta","idio_residual","execution_drag","fees","net_dividend","fit_beta")};x=g.idio_residual.to_numpy();bl=pd.DataFrame(dict(block=[di[d]//60 for d in g.date],x=x)).groupby("block").x.agg(["sum","count"]).to_numpy();rng=np.random.default_rng(20270102);z=bl[rng.integers(0,len(bl),(10000,len(bl)))].sum(1);z=z[:,0]/z[:,1]
   S.append(dict(gate=k[0],capital=k[1],scenario=k[2],family=family,dates=g.date.nunique(),idio_lo=np.quantile(z,.025),idio_hi=np.quantile(z,.975),**a0))
 S=pd.DataFrame(S);S.to_csv(o/"summary.csv",index=False);proof=dict(paths=len(P),fifo_lots=len(O),dates=P.date.nunique(),beta_observations=len(B),max_ledger_error=float(P.ledger_error.abs().max()));(o/"proof.json").write_text(json.dumps(proof,indent=2));print(S[(S.capital==30000)&(S.scenario=="joint")].round(5).to_string(index=False));print(proof)
if __name__=="__main__":main()


