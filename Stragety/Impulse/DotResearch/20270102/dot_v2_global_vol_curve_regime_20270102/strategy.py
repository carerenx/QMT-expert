
"""Study 448. Global option-implied volatility curve and domestic market regimes.
Executable long-only ETF allocations, prior-close decisions, actual historical bars."""
from pathlib import Path
import argparse,importlib.util,hashlib,json,math
import numpy as np,pandas as pd
CODES=("510300","510500")
POLICIES=("mapped","same300","same500","same_momentum","same_reversal","inverse","local_trend","curve_only","passive300","passive500")
GRID=np.r_[575:691:5,785:901:5]
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def module(p):
 s=importlib.util.spec_from_file_location("base",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def cboe(p):
 x=pd.read_csv(p);return pd.Series(x.CLOSE.to_numpy(float),index=pd.to_datetime(x.DATE,format="%m/%d/%Y")).sort_index()
def fred(p,col):
 x=pd.read_csv(p);return pd.Series(pd.to_numeric(x[col],errors="coerce").to_numpy(),index=pd.to_datetime(x.observation_date)).sort_index()
def curve(r,o):
 src=r/"dot_v2_global_overnight_shock_20270102"
 P=[o/"vix9d_cboe.csv",src/"vix_cboe.csv",o/"vix3m_cboe.csv",src/"vix_fred.csv",o/"vix3m_fred.csv"]
 V=pd.concat([cboe(P[0]),cboe(P[1]),cboe(P[2]),fred(P[3],"VIXCLS"),fred(P[4],"VXVCLS")],axis=1);V.columns=["nine","thirty","ninety","f30","f90"];V=V.loc["2019-01-01":"2026-12-31"]
 valid=V[["nine","thirty","ninety"]].notna().all(axis=1)
 # Both duplicate FRED dimensions must agree when published; official CBOE prices primary.
 p30=V.thirty.notna()&V.f30.notna();p90=V.ninety.notna()&V.f90.notna();a30=abs(V.thirty-V.f30)<=.011;a90=abs(V.ninety-V.f90)<=.011
 valid&=(~p30|a30)&(~p90|a90)
 v=V.loc[valid].copy()
 v["front"]=np.log(v.nine/v.thirty).rolling(5,min_periods=5).median();v["back"]=np.log(v.thirty/v.ninety).rolling(5,min_periods=5).median()
 state=np.where(v.back>0,"systemic",np.where(v.front>0,"front_spike","calm"));state=np.where(v.front.notna()&v.back.notna(),state,"unknown")
 ts=(v.index+pd.Timedelta(hours=19)).tz_localize("America/New_York").tz_convert("Asia/Shanghai")
 z=pd.DataFrame(dict(state=state,us_date=v.index.strftime("%Y-%m-%d")),index=ts)
 q=dict(sessions=len(v),vix30_match=int((p30&a30).sum()),vix30_pairs=int(p30.sum()),vix90_match=int((p90&a90).sum()),vix90_pairs=int(p90.sum()),source_sha={p.name:sha(p) for p in P})
 return z,q
def features(adj,us):
 t=(pd.to_datetime(adj.index)+pd.Timedelta(hours=15)).tz_localize("Asia/Shanghai");ix=us.index.searchsorted(t,side="left")-1
 vals=[]
 for i,j in enumerate(ix):
  if j<0 or (t[i]-us.index[j]).total_seconds()>96*3600:vals.append(("unknown","",""));continue
  vals.append((us.state.iloc[j],us.us_date.iloc[j],str(us.index[j])))
 F=pd.DataFrame(vals,columns=["state","us_date","known_cn_time"],index=adj.index)
 F["local_trend"]=np.log(adj[list(CODES)]/adj[list(CODES)].shift(60)).mean(axis=1)>0
 F["valid"]=adj[list(CODES)].shift(60).notna().all(axis=1)&F.state.ne("unknown")
 return F
def plan(adj,F,policy,offset):
 s=F.state;start=int(np.flatnonzero(F.valid)[0])+offset
 valid=pd.Series(True,index=adj.index);valid.iloc[:start]=False
 mom=adj[list(CODES)].pct_change(20).fillna(0).idxmax(axis=1);rev=adj[list(CODES)].pct_change(5).fillna(0).idxmin(axis=1)
 active=valid&F.valid&((s=="calm")|(s=="front_spike")|((s=="systemic")&F.local_trend))
 t=pd.Series("",index=adj.index)
 if policy=="mapped":
  t.loc[active]=np.where(s[active]=="calm",mom[active],np.where(s[active]=="front_spike",rev[active],"510300"))
 elif policy=="inverse":
  t.loc[active]=np.where(s[active]=="calm",rev[active],np.where(s[active]=="front_spike",mom[active],"510300"))
 elif policy=="same300":t.loc[active]="510300"
 elif policy=="same500":t.loc[active]="510500"
 elif policy=="same_momentum":t.loc[active]=mom[active]
 elif policy=="same_reversal":t.loc[active]=rev[active]
 elif policy=="local_trend":t.loc[valid&F.local_trend]="510300"
 elif policy=="curve_only":t.loc[valid&F.valid&s.isin(["calm","front_spike"])]="510300"
 elif policy=="passive300":t.loc[valid]="510300"
 elif policy=="passive500":t.loc[valid]="510500"
 else:raise ValueError(policy)
 return pd.DataFrame(dict(state=s.where(valid,"warmup"),state_target=t,valid=valid),index=adj.index)

def repair_sources(r,o,cl,bars,q):
 src=r/"dot_ths_native_late_minute_20270102";M=json.loads((src/"source_manifest.json").read_text());man={x["code"]:x for x in M};D=cl.index.tolist();rows=[];meta={}
 for c in CODES:
  p=src/"raw"/(c+".json");assert sha(p)==man[c]["sha256"]
  z=json.loads(p.read_bytes())["data"]["quote_data"][0]["value"];T=pd.DataFrame(z,columns=["time","open","high","low","close","volume","amount"]);T.time=pd.to_datetime(T.time,unit="ms",utc=True).dt.tz_convert("Asia/Shanghai").dt.tz_localize(None);T["date"]=T.time.dt.strftime("%Y-%m-%d");T["tick0"]=T.time.dt.hour*60+T.time.dt.minute
  f=r/"dot_etf_new_time_20270102"/(c+"_tx.json");raw=f.read_text(encoding="utf8");daily=pd.DataFrame([[x[0],*map(float,x[1:6]),float(x[8])*1e4] for x in json.loads(raw[raw.index("{"):].rstrip(";\r\n "))["data"]["sh"+c]["day"]],columns=["date","open","close","high","low","vol_lot","amount"]).set_index("date");daily["volume"]=daily.vol_lot*100
  orig=bars[c].copy();origq=q[c].copy();changed=[]
  for dt,g0 in T.groupby("date"):
   if dt not in D:continue
   j=D.index(dt);g=g0.copy();assert np.array_equal(g.tick0.to_numpy(),np.r_[570:691,781:901]);mx=g.tick0
   g["tick"]=np.where(mx<=690,np.maximum(575,570+((mx-570+4)//5)*5),780+((mx-780+4)//5)*5)
   v=g.groupby("tick").agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("amount","sum"));assert np.array_equal(v.index.to_numpy(),GRID);x=v.to_numpy(float)
   d=daily.loc[dt];p0=np.array([x[0,0],x[:,1].max(),x[:,2].min(),x[-1,3]]);err=float(abs(p0-d[["open","high","low","close"]].to_numpy(float)).max());ve=abs(x[:,4].sum()/d.volume-1);ae=abs(x[:,5].sum()/d.amount-1);bad=np.any((x[:,4]>0)&((x[:,5]/np.maximum(x[:,4],1)<x[:,2]-.002)|(x[:,5]/np.maximum(x[:,4],1)>x[:,1]+.002)))
   ok=err<=.0011 and ve<=.01 and ae<=.01 and np.isfinite(x).all() and not bad
   new=not q[c][j] and ok
   if new:bars[c][j]=x;q[c][j]=True;changed.append(j)
   rows.append(dict(code=c,date=dt,old_strict=bool(origq[j]),ths_strict=bool(ok),recovered=bool(new),ohlc_error=err,volume_rel=ve,amount_rel=ae,invalid_avg=bool(bad)))
  assert np.array_equal(bars[c][origq],orig[origq]);outside=np.ones(len(D),bool);outside[changed]=False;assert np.array_equal(bars[c][outside],orig[outside]) and np.array_equal(q[c][outside],origq[outside])
  meta[c]=dict(ths_sha=sha(p),daily_sha=sha(f),recovered=len(changed),old_strict=int(origq.sum()),new_strict=int(q[c].sum()))
  np.savez_compressed(o/(c+"_repair_matrix.npz"),dates=np.array([D[j] for j in changed]),bars=bars[c][changed]);meta[c]["recovered_matrix_sha"]=sha(o/(c+"_repair_matrix.npz"))
 pd.DataFrame(rows).to_csv(o/"source_recovery.csv",index=False);(o/"source_recovery_proof.json").write_text(json.dumps(meta,indent=2));return meta

def execute(close,sig,mats,actions,quality,capital,pressure,step=10):
 """Exact previous decision date carried for late fills; ask no brokerage."""
 flow=.005 if pressure else .01;impact=.0015 if pressure else .0005
 dates=close.index.tolist();start=int(np.flatnonzero(sig.valid.to_numpy())[0])+1
 cash=float(capital);qty=0;pos="";target="";due={};rows=[];orders=[];last=capital;signal_date="";state="";maxerr=0.
 fee=lambda g:max(5.,g*.0003)+g*impact
 for i in range(start,len(dates)):
  dt=dates[i];s=sig.iloc[i-1]
  if pos and dt in actions[pos]:
   div,split,pay=actions[pos][dt]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for pay in list(due):
   if pay<=dt:cash+=due.pop(pay)
  if (i-start)%step==0:target=s.state_target;signal_date=dates[i-1];state=s.state
  before_cash=cash;before_qty=qty;opening_pos=pos;opening_qty=qty;buy_started=False;today=[]
  for k in range(1,8):
   if pos and pos!=target:c=pos;side=-1
   elif target and (not pos or (pos==target and buy_started)):c=target;side=1
   else:break
   if not quality[c][i]:continue
   prev,bar=mats[c][i,k-1:k+1]
   if min(prev[4],bar[4])<=0 or not bar[2]-.002<=bar[5]/bar[4]<=bar[1]+.002:continue
   capacity=int(min(prev[4],bar[4])*flow)
   if side<0:
    assert pos==opening_pos;n=min(qty,opening_qty,capacity)
    if n<qty:n=n//100*100
    px=round(float(bar[2]),3)
   else:
    px=round(float(bar[1]),3);n=min(int(cash/(px*100))*100,capacity//100*100)
    while n>0 and n*px+fee(n*px)>cash+1e-8:n-=100
   if n<=0:continue
   f=fee(n*px)
   if side<0:
    qty-=n;opening_qty-=n;cash+=n*px-f
    if qty==0:pos=""
   else:qty+=n;pos=c;cash-=n*px+f;buy_started=True
   x=dict(date=dt,signal_date=signal_date,state=state,code=c,side=side,qty=n,price=px,fee=f,cash=cash,minute=int(GRID[k]),capacity=capacity)
   orders.append(x);today.append(x);assert cash>=-1e-6 and qty>=0 and n<=capacity and signal_date<dt
  err=max(abs(before_cash+sum(-x["side"]*x["qty"]*x["price"]-x["fee"] for x in today)-cash),abs(before_qty+sum(x["side"]*x["qty"] for x in today)-qty));assert err<1e-6;maxerr=max(maxerr,err)
  nav=cash+sum(due.values())+(float(close.iloc[i][pos])*qty if pos else 0.);assert nav>0 and ((not pos)==(qty==0))
  rows.append(dict(date=dt,signal_date=signal_date,state=state,target=target,pos=pos,qty=qty,cash=cash,receivable=sum(due.values()),nav=nav,ret=nav/last-1,error=err,gross_turn=sum(x["qty"]*x["price"] for x in today),fees=sum(x["fee"] for x in today)));last=nav
 return pd.DataFrame(rows),pd.DataFrame(orders)

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,acts,q,_=m.load(r);meta=repair_sources(r,o,cl,bars,q);u,source=curve(r,o);F=features(adj,u)
 cut=1000;pd.testing.assert_frame_equal(F.iloc[:cut],features(adj.iloc[:cut],u));u2=u.copy();u2.loc[u2.index>pd.Timestamp(adj.index[cut-1]).tz_localize("Asia/Shanghai")+pd.Timedelta(hours=15),"state"]="systemic";pd.testing.assert_frame_equal(F.iloc[:cut],features(adj,u2).iloc[:cut])
 F.to_csv(o/"state_calendar.csv");S=[];R=[];O=[];K=[];D=[]
 for offset in (0,5):
  W={p:plan(adj,F,p,offset) for p in POLICIES};start=int(np.flatnonzero(W["mapped"].valid)[0])
  for p in POLICIES:
   pd.testing.assert_frame_equal(W[p].iloc[:cut],plan(adj.iloc[:cut],F.iloc[:cut],p,offset))
  for p in POLICIES[1:6]:assert W[p].state_target.ne("").equals(W["mapped"].state_target.ne(""))
  for i in range(start,len(adj)-1,10):D.append(dict(signal_date=adj.index[i],offset=offset,state=F.state.iloc[i],us_date=F.us_date.iloc[i],**{p:W[p].state_target.iloc[i] for p in POLICIES}))
  for capital in (30000,50000):
   for pressure in (False,True):
    paths={}
    for p in POLICIES:
     v,b=execute(cl,W[p],bars,acts,q,capital,pressure);k=dict(offset=offset,capital=capital,pressure=pressure,policy=p);paths[p]=v.set_index("date").ret
     for n,x in k.items():v[n]=x;b[n]=x
     R.append(v);O.append(b)
     for period,z in [("all",v),("pre2024",v[v.date<"2024-01-01"]),("2024+",v[v.date>="2024-01-01"]),("2026",v[v.date>="2026-01-01"])]:
      S.append(dict(**k,period=period,**m.stats(z),turnover=z.gross_turn.sum()/capital,fees=z.fees.sum()/capital,active=(z.qty>0).mean(),initial_target=z.target.iloc[0]))
    for p in POLICIES[1:]:
     d=np.log1p(paths["mapped"])-np.log1p(paths[p])
     for period,z in [("all",d),("pre2024",d[d.index<"2024-01-01"]),("2024+",d[d.index>="2024-01-01"]),("2026",d[d.index>="2026-01-01"])]:
      v=z.groupby(z.index.str[:7]).sum().to_numpy();n=len(v);rng=np.random.default_rng(20270102);ix=((rng.integers(0,n,(10000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(10000,-1)[:,:n];a0=v[ix].sum(1)
      K.append(dict(offset=offset,capital=capital,pressure=pressure,period=period,control=p,months=n,log_alpha=v.sum(),trim3=np.sort(v)[:-3].sum(),lo=np.quantile(a0,.025),hi=np.quantile(a0,.975)))
 A=pd.concat(R);B=pd.concat(O);C=pd.DataFrame(S);K=pd.DataFrame(K);D=pd.DataFrame(D)
 assert (A.cash>=-1e-6).all() and (B.signal_date<B.date).all() and (B[B.side==1].qty%100==0).all() and (A.error<1e-6).all()
 # Verify exact decision clock linkage including delayed fills.
 for offset,z in B.groupby("offset"):assert set(z.signal_date).issubset(set(D[D.offset==offset].signal_date))
 for name,v in [("daily",A),("orders",B),("summary",C),("paired",K),("decisions",D)]:v.to_csv(o/(name+".csv"),index=False)
 proof=dict(source=source,states=F.state.value_counts().to_dict(),accounts=len(R),days=len(A),fills=len(B),max_cash_err=float(A.error.max()),decisions=len(D),prefix=True,source_recovery=meta,exact_decision_clock=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(C[(C.capital==50000)&C.pressure&(C.period.isin(["all","2024+"]))].round(4).to_string(index=False));print(K[(K.capital==50000)&K.pressure&(K.period=="all")].round(4).to_string(index=False))
if __name__=="__main__":main()

