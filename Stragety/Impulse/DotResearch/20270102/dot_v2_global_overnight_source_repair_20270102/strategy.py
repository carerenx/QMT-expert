
"""US overnight market shock x domestic confirmation: actual China ETF strategy.
Offline research, no brokerage. Vendor raw index levels are local only."""
import argparse,hashlib,json,importlib.util,math
from pathlib import Path
import numpy as np,pandas as pd
CODES=("510300","510500")
GRID=np.r_[575:691:5,785:901:5]
HOLD=3;LOCK=8
def module(p):
 s=importlib.util.spec_from_file_location("verified_etf",p);m=importlib.util.module_from_spec(s);s.loader.exec_module(m);return m
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def fred(o,f,col):
 x=pd.read_csv(o/(f+".csv"));return pd.Series(pd.to_numeric(x[col],errors="coerce").to_numpy(),index=pd.to_datetime(x.observation_date),name=col).sort_index()
def us_data(o):
 S=fred(o,"sp500_fred","SP500").dropna();N=fred(o,"nasdaq_fred","NASDAQCOM");V=fred(o,"vix_fred","VIXCLS")
 C=pd.read_csv(o/"vix_cboe.csv");C=pd.Series(C.CLOSE.to_numpy(float),index=pd.to_datetime(C.DATE,format="%m/%d/%Y")).sort_index()
 assert S.index.is_unique and C.index.is_unique and N.index.is_unique and V.index.is_unique
 v=C.reindex(S.index);vf=V.reindex(S.index);both=v.notna()&vf.notna();agree=(v-vf).abs()<=.011
 # Fail closed for disagreement; require independent matching where VIX FRED present.
 valid=v.notna() & (~vf.notna()|agree)
 s=np.log(S).diff();n=np.log(N.dropna()).diff().reindex(S.index)
 zs=s/s.rolling(60,min_periods=60).std().shift(1);zn=n/n.rolling(60,min_periods=60).std().shift(1)
 vd=v.diff();p=(zs>=1.5)&(vd<0);m=(zs<=-1.5)&(vd>0)
 state=pd.Series(np.where(valid & valid.shift(1,fill_value=False),np.where(p,"global_up",np.where(m,"global_down","neutral")),"unknown"),index=S.index)
 state.loc[zs.isna()|vd.isna()]="unknown"
 # 19 ET conservatively after both index closes, before following mainland morning.
 stamp=(S.index+pd.Timedelta(hours=19)).tz_localize("America/New_York").tz_convert("Asia/Shanghai")
 q=pd.DataFrame(dict(us_date=S.index.strftime("%Y-%m-%d"),state=state.to_numpy(),strict_macro=(both&agree&both.shift(1,fill_value=False)&agree.shift(1,fill_value=False)).to_numpy(),nas_confirm=((p&(zn>=1.))|(m&(zn<=-1.))).to_numpy()),index=stamp)
 return q,dict(sp_sessions=len(S),vix_paired=int(both.sum()),vix_agree=int((both&agree).sum()),vix_disagree=int((both&~agree).sum()),nas_sessions=int(N.notna().sum()),sp_first=str(S.index[0].date()),sp_last=str(S.index[-1].date()),source_sha={f:sha(o/(f+".csv")) for f in ("sp500_fred","nasdaq_fred","vix_fred","vix_cboe")})
def bar_ok(x):
 return np.isfinite(x).all() and x[4]>0 and (x[:4]>0).all() and x[2]-.002<=x[5]/x[4]<=x[1]+.002 and x[2]<=min(x[0],x[3])+1e-8 and x[1]+1e-8>=max(x[0],x[3])
def ref(c,act,D,j):
 div,split,pay=act.get(D[j],(0.,1.,None));return (c[j-1]-div)/split
def features(cl,adj,bars,acts,quality,us):
 D=cl.index.tolist();t=(pd.to_datetime(D)+pd.Timedelta(hours=10)).tz_localize("Asia/Shanghai")
 rows=[];p0=cl[CODES[0]].to_numpy();p1=cl[CODES[1]].to_numpy();prevloc=-1
 for j,d in enumerate(D):
  cut=t[j];ind=us.index.searchsorted(cut,side="left")-1
  macro=us.iloc[ind] if ind>=0 else None
  if j==0:prevloc=ind;continue
  # Exactly one new US close since previous mainland decision; skip multi-session CN holidays or no new US session.
  n=ind-prevloc;prevloc=ind
  if macro is None or n!=1 or (cut-us.index[ind]).total_seconds()>72*3600:continue
  if j<60 or j+LOCK>=len(D) or not all(quality[c][j] and bar_ok(bars[c][j,5]) for c in CODES):continue
  r=[]
  for c,p in zip(CODES,[p0,p1]):r.append(math.log(bars[c][j,5,3]/ref(p,acts[c],D,j)))
  cn="local_up" if np.mean(r)>0 else "local_down" if np.mean(r)<0 else "flat"
  prior="prior_up" if np.log(adj[list(CODES)].iloc[j-1]/adj[list(CODES)].iloc[j-60]).mean()>0 else "prior_down"
  if macro.state not in ["global_up","global_down","neutral"] or cn=="flat":continue
  st=str(macro.state)+"_"+cn
  rows.append(dict(date=d,j=j,us_date=macro.us_date,known_cn_time=str(us.index[ind]),state=st,global_state=macro.state,local_state=cn,prior_trend=prior,strict_macro=bool(macro.strict_macro),nas_confirm=bool(macro.nas_confirm)))
 return pd.DataFrame(rows)
def choose(F,blocked):
 """Select disjoint shock calendars causally, controls only research matched without outcomes."""
 E=[];lock=-1
 for e in F[F.global_state!="neutral"].itertuples():
  if e.j<=lock:continue
  lock=e.j+LOCK;row=e._asdict();row.pop("Index",None);row["prior_pulse_overlap"]=bool(blocked[e.j:e.j+LOCK+1].any());E.append(row)
 E=pd.DataFrame(E);occupied=np.zeros(len(blocked),bool)
 for e in E.itertuples():occupied[e.j:e.j+LOCK+1]=True
 controls=[]
 for e in E.itertuples():
  cand=F[(F.global_state=="neutral")&(F.local_state==e.local_state)&(F.prior_trend==e.prior_trend)&(F.date.str[:4]==e.date[:4])].copy()
  cand["dist"]=(cand.j-e.j).abs();cand=cand[cand.dist<=60].sort_values(["dist","date"])
  for x in cand.itertuples():
   if occupied[x.j:x.j+LOCK+1].any():continue
   # Same degree of prior pulse overlap classification by design.
   if bool(blocked[x.j:x.j+LOCK+1].any())!=e.prior_pulse_overlap:continue
   occupied[x.j:x.j+LOCK+1]=True
   controls.append(dict(shock_date=e.date,shock_state=e.state,control_date=x.date,j=x.j,local_state=x.local_state,prior_trend=x.prior_trend,distance=x.dist,prior_pulse_overlap=e.prior_pulse_overlap));break
 return E,pd.DataFrame(controls)

def blocked_old(r,D):
 di={d:i for i,d in enumerate(D)};blocked=np.zeros(len(D),bool)
 for f in [r/"dot_v2_isolated_index_pulse_state_20270102"/"frozen_events.csv",r/"dot_historical_constituent_true_5m_source_20270102"/"frozen_targets.csv"]:
  v=pd.read_csv(f)[["date","hold"]].drop_duplicates()
  for e in v.itertuples():
   if e.date in di and e.hold>0:blocked[di[e.date]:min(len(D),di[e.date]+int(e.hold)+6)]=True
 return blocked

def freeze(r,o,cl,adj,bars,acts,quality):
 u,a=us_data(o);D=cl.index.tolist();F=features(cl,adj,bars,acts,quality,u);blocked=blocked_old(r,D);E,M=choose(F,blocked)
 cut=1000
 # Feature prefix tests: truncate Chinese data and separately US close data prior to cutoff.
 k=F[F.j<cut-LOCK].reset_index(drop=True)
 q=features(cl.iloc[:cut],adj.iloc[:cut],{c:x[:cut] for c,x in bars.items()},acts,{c:x[:cut] for c,x in quality.items()},u)
 pd.testing.assert_frame_equal(k,q.reset_index(drop=True))
 # A later US or China price mutation cannot affect prior state.
 u2=u.copy();u2.loc[u2.index>pd.Timestamp(D[cut-1]).tz_localize("Asia/Shanghai")+pd.Timedelta(hours=10),"state"]="global_down"
 q2=features(cl,adj,bars,acts,quality,u2);pd.testing.assert_frame_equal(F[F.j<cut].reset_index(drop=True),q2[q2.j<cut].reset_index(drop=True))
 e2,_=choose(F[F.j<cut],blocked);pd.testing.assert_frame_equal(E[E.j<cut].reset_index(drop=True),e2.reset_index(drop=True))
 F.to_csv(o/"state_calendar.csv",index=False);E.to_csv(o/"frozen_events.csv",index=False);M.to_csv(o/"frozen_controls.csv",index=False)
 a.update(states=len(F),shock_events=len(E),matched_controls=len(M),disjoint=int((~E.prior_pulse_overlap).sum()),strict_macro=int(E.strict_macro.sum()),nas_confirmation=int(E.nas_confirm.sum()),calendar_sha=sha(o/"state_calendar.csv"),events_sha=sha(o/"frozen_events.csv"),controls_sha=sha(o/"frozen_controls.csv"),prefix=True)
 (o/"freeze_proof.json").write_text(json.dumps(a,indent=2));print(a);print(E.groupby(["state","prior_pulse_overlap"]).size().to_string())

def replay(e,code,capital,stress,cl,bars,acts,quality):
 D=cl.index.tolist();j0=int(e.j);price=cl[code].to_numpy();z=bars[code];ac=acts[code];q=quality[code]
 cash=float(capital);qty=0;due={};curve=[cash];orders=[];flow=.005 if stress else .01;impact=.0015 if stress else .0005;delay=1 if stress else 0
 fee=lambda g:max(5.,g*.0003)+g*impact
 first=0;maxerr=0.;exposure=0.;last=capital
 for j in range(j0,min(j0+LOCK+1,len(D))):
  day=D[j];rel=j-j0
  if rel>0 and qty and day in ac:
   div,split,pay=ac[day]
   if div:due[pay]=due.get(pay,0.)+qty*div
   if split!=1:qty=math.ceil(qty*split-1e-8)
  for pay in list(due):
   if pay<=day:cash+=due.pop(pay)
  before=cash;qa=qty;sellable=qty;today=[]
  for k in range(48):
   if 6+delay<=k<=22 and q[j] and bar_ok(z[j,k-1]) and bar_ok(z[j,k]):
    prev,bar=z[j,k-1:k+1];cap=int(min(prev[4],bar[4])*flow);n=0;px=0.;side=0
    if rel==0: # entry permission expires on signal day; no chased fills on later days.
     side=1;px=round(float(bar[1]),3);limit=min(prev[3]*1.01,ref(price,ac,D,j)*1.095)
     if px<=limit+1e-9:
      n=min(cap//100*100,int(cash/(100*px))*100)
      while n>0 and n*px+fee(n*px)>cash+1e-8:n-=100
    elif rel>=HOLD:
     side=-1;px=round(float(bar[2]),3);limit=max(prev[3]*.99,ref(price,ac,D,j)*.905)
     if px>=limit-1e-9:
      n=min(sellable,cap)
      if n!=qty:n=n//100*100
    if n>0:
     f=fee(n*px);assert n<=cap and bar[2]-.0011<=px<=bar[1]+.0011
     if side<0:assert rel>=HOLD and n<=sellable;sellable-=n
     else:assert rel==0 and n%100==0
     cash-=side*n*px+f;qty+=side*n;assert cash>=-1e-6 and qty>=0
     x=dict(event_date=e.date,date=day,signal_time="10:00",bar_end=int(GRID[k]),code=code,side=side,qty=n,price=px,fee=f,cash_after=cash);orders.append(x);today.append(x)
   mark=z[j,k,3] if np.isfinite(z[j,k,3]) else price[j];curve.append(cash+sum(due.values())+qty*mark)
  err=max(abs(before+sum(-x["side"]*x["qty"]*x["price"]-x["fee"] for x in today)-cash),abs(qa+sum(x["side"]*x["qty"] for x in today)-qty));assert err<1e-6;maxerr=max(maxerr,err)
  last=cash+sum(due.values())+qty*price[j];exposure+=qty*price[j]/last
  if rel==0:first=qty
  if rel>=HOLD and qty==0 and not due:break
 settlement_date=day
 # No extension of fill permission: a receivable on flat position remains nonspendable until actual pay.
 if qty==0 and due and max(due)<=D[-1]:
  settlement_date=max(due);cash+=sum(due.values());due.clear();assert abs(last-cash)<1e-6;curve.append(cash)
 settled=qty==0 and not due
 return dict(ret=last/capital-1 if settled else np.nan,settled=settled,settlement_date=settlement_date,first_qty=first,fees=sum(x["fee"] for x in orders),exposure_days=exposure,orders=len(orders),maxerr=maxerr),orders,np.asarray(curve)
def blocks(v,dates):
 q=pd.DataFrame(dict(v=v,month=pd.Series(dates).str[:7])).groupby("month").v.agg(["sum","count"]).to_numpy();n=len(q);rng=np.random.default_rng(20270102)
 ix=((rng.integers(0,n,(8000,int(np.ceil(n/3))))[:,:,None]+np.arange(3))%n).reshape(8000,-1)[:,:n];x=q[ix].sum(1);means=x[:,0]/x[:,1]
 return np.quantile(means,.025),np.quantile(means,.975)
def run(r,o,cl,bars,acts,quality):
 z=json.loads((o/"freeze_proof.json").read_text());assert sha(o/"frozen_events.csv")==z["events_sha"] and sha(o/"frozen_controls.csv")==z["controls_sha"]
 E=pd.read_csv(o/"frozen_events.csv");M=pd.read_csv(o/"frozen_controls.csv");R=[];O=[];S=[];K=[]
 from types import SimpleNamespace
 # Continuous accounts are separate policies; same date schedule, no overlap.
 scopes={"all":np.ones(len(E),bool),"positive_local":E.local_state=="local_up","negative_local":E.local_state=="local_down","global_up":E.global_state=="global_up","global_down":E.global_state=="global_down","repair":E.state=="global_down_local_up","confirmation":E.state=="global_up_local_up","disjoint_positive":(~E.prior_pulse_overlap)&(E.local_state=="local_up"),"macro_confirm_positive":E.nas_confirm&E.strict_macro&(E.local_state=="local_up")}
 for cap in (30000,50000):
  for stress in (False,True):
   for code in CODES:
    # Reset paths on all events and matched controls, to assess state and matched difference without capital drift.
    for e in E.itertuples():
     x,b,_=replay(e,code,cap,stress,cl,bars,acts,quality);R.append(dict(date=e.date,j=e.j,state=e.state,kind="shock",shock_date=e.date,code=code,capital=cap,stress=stress,disjoint=not e.prior_pulse_overlap,**x))
     for t in b:O.append(dict(**t,kind="shock_reset",capital=cap,stress=stress))
    for e in M.itertuples():
     ev=SimpleNamespace(date=e.control_date,j=e.j)
     x,b,_=replay(ev,code,cap,stress,cl,bars,acts,quality);R.append(dict(date=e.control_date,j=e.j,state=e.shock_state,kind="control",shock_date=e.shock_date,code=code,capital=cap,stress=stress,disjoint=not e.prior_pulse_overlap,**x))
     for t in b:O.append(dict(**t,kind="control_reset",capital=cap,stress=stress))
    for scope,mask in scopes.items():
     cash=float(cap);peak=cash;dd=0.;p=[];fees=0.;unsettled=0;prior_settlement=""
     for e in E[mask].itertuples():
      assert not prior_settlement or e.date>prior_settlement,("overlap before receipt",e.date,prior_settlement)
      x,b,c=replay(e,code,cash,stress,cl,bars,acts,quality)
      if not x["settled"]:unsettled+=1;break
      prior_settlement=x["settlement_date"];p.append(x["ret"]);fees+=x["fees"];cash*=1+x["ret"];peak0=np.maximum.accumulate(np.r_[peak,c]);dd=min(dd,float((np.r_[peak,c]/peak0-1).min()));peak=max(peak,float(c.max()))
      for t in b:O.append(dict(**t,kind=scope+"_continuous",capital=cap,stress=stress))
     S.append(dict(code=code,capital=cap,stress=stress,scope=scope,dates=int(np.asarray(mask).sum()),settled=len(p),unsettled=unsettled,net=cash/cap-1 if not unsettled else np.nan,dd=dd,fees=fees,trim3=float(np.prod(1+np.sort(p)[:-3])-1) if len(p)>3 else np.nan))
 A=pd.DataFrame(R);B=pd.DataFrame(O);C=pd.DataFrame(S);Z=[]
 for (code,cap,stress),g in A.groupby(["code","capital","stress"]):
  p=g[g.kind=="shock"];q=g[g.kind=="control"];pair=p.merge(q,on="shock_date",suffixes=("_shock","_control"),validate="one_to_one")
  for period,pp,qq in [("all",p,pair),("pre2024",p[p.date<"2024-01-01"],pair[pair.date_shock<"2024-01-01"]),("2024+",p[p.date>="2024-01-01"],pair[pair.date_shock>="2024-01-01"]),("disjoint",p[p.disjoint],pair[pair.disjoint_shock])]:
   for state in ("all","global_up_local_up","global_up_local_down","global_down_local_up","global_down_local_down","positive_local"):
    if state=="all":x=pp;y=qq
    elif state=="positive_local":x=pp[pp.state.str.endswith("local_up")];y=qq[qq.state_shock.str.endswith("local_up")]
    else:x=pp[pp.state==state];y=qq[qq.state_shock==state]
    xx=x[x.settled].copy();yy=y[y.settled_shock&y.settled_control].copy()
    if len(xx):
     f=np.log1p(xx.ret.to_numpy());lo,hi=blocks(f,xx.date.tolist());A0=dict(code=code,capital=cap,stress=stress,period=period,state=state,dates=len(x),settled=len(xx),mean=xx.ret.mean(),net_reset=np.prod(1+xx.ret)-1,trim3=np.sort(f)[:-3].mean() if len(f)>3 else np.nan,lo=lo,hi=hi,zero_fills=int((xx.first_qty==0).sum()))
     if len(yy):
      h=np.log1p(yy.ret_shock.to_numpy())-np.log1p(yy.ret_control.to_numpy());l,h0=blocks(h,yy.date_shock.tolist());A0.update(matched=len(yy),matched_shock=yy.ret_shock.mean(),matched_control=yy.ret_control.mean(),delta=h.mean(),delta_trim3=np.sort(h)[:-3].mean() if len(h)>3 else np.nan,delta_lo=l,delta_hi=h0)
     Z.append(A0)
 T=pd.DataFrame(Z)
 for n,v in [("event_paths",A),("orders",B),("continuous",C),("summary",T)]:v.to_csv(o/(n+".csv"),index=False)
 assert (B.cash_after>=-1e-6).all() and (B[B.side==1].qty%100==0).all() and (B[B.side==1].date==B[B.side==1].event_date).all() and (B[B.side==1].bar_end>600).all()
 proof=dict(reset_paths=len(A),settled=int(A.settled.sum()),continuous_accounts=len(C),continuous_unsettled=int(C.unsettled.sum()),fills=len(B),maxerr=float(A.maxerr.max()),events_sha=z["events_sha"],controls_sha=z["controls_sha"])
 (o/"result_proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(C[(C.capital==30000)&C.stress].round(4).to_string(index=False));print(T[(T.capital==30000)&T.stress&(T.period.isin(["all","disjoint"]))].round(4).to_string(index=False))
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--phase",choices=["freeze","run"],required=True);a=p.parse_args();r=a.root;o=a.out
 m=module(r/"dot_v2_regime_etf_strategy_20270102"/"strategy.py");cl,adj,bars,acts,q,audit=m.load(r)
 if a.phase=="freeze":freeze(r,o,cl,adj,bars,acts,q)
 else:run(r,o,cl,bars,acts,q)
if __name__=="__main__":main()

