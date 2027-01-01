from pathlib import Path
import sys,json,hashlib,ast,re,math,statistics
from collections import defaultdict
import numpy as np,pandas as pd
R=Path(r"C:\01MyProject\QMT-expert\output\impulse");O=R/"dot_jump_backward_20270101"
sys.path.insert(0,str(R/"lib"));import pyarrow.parquet as pq
SRC=R.parent.parent/"Stragety/Impulse";script=(R/"dot_jump_execution_20270101/replay.py").read_text(encoding="utf8")
s=script.split('p=(ROOT/"dot_dynamic_pool_20270101/screen.py")')[0];exec(compile(s,"exact_execution_functions","exec"),globals())
OUT=O
node=next(x for x in ast.parse(script).body if isinstance(x,ast.FunctionDef) and x.name=="run")
exec(compile(ast.Module(body=[node],type_ignores=[]),"exact_replay","exec"),globals())
event=pd.read_csv(O/"events.csv",dtype={"day":str,"exit":str})
c0=pd.read_csv(O/"signal_calendar.csv",dtype={"day":str})
pd2014=[]
for c in ["000001","600000","600036","600519"]:
 t=pq.ParquetFile(R/"v64/raw"/(c+".pq")).read(columns=["timestamp"])
 ts=pd.DatetimeIndex(t["timestamp"].to_numpy());d=ts[(ts>="2014-01-01")&(ts<"2015-01-01")].normalize().unique();pd2014.append(d);print("2014 calendar",c,len(d),flush=True)
pre=pd2014[0].union(pd2014[1]).union(pd2014[2]).union(pd2014[3]);assert len(pre) in range(240,250)
days=pre.append(pd.DatetimeIndex(pd.to_datetime(c0.day)));assert days.is_monotonic_increasing and days.is_unique
expected=days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit="m")
idxdates={str(d.date()):i for i,d in enumerate(days)}
eindices=[idxdates[d] for d in event.day]
cols=["timestamp","open","high","low","close","volume","turnover"]
audit=[];plans=[];results=[];daily=[];trade_rows=[];issues=[];orders=[];invalid_quotes=[];active_runid="";checkcount=0;listingdates={}
def roll(x,n,kind="sum"):return getattr(pd.Series(x).rolling(n),kind)().shift(1).to_numpy()
def raw_data(code,folder):
 p=folder/"raw"/(code+".pq")
 t=pq.ParquetFile(p).read(columns=cols);ts=pd.DatetimeIndex(t["timestamp"].to_numpy());ix=expected.get_indexer(ts);good=ix>=0
 assert ts.is_unique and ts.is_monotonic_increasing
 z=np.full((len(expected),6),np.nan);z[ix[good]]=np.stack([t[k].to_numpy()[good] for k in cols[1:]],axis=1)
 z=z.reshape(-1,241,6);z[:,:,:4]=z[:,:,:4].round(2)
 complete=np.isfinite(z).all(axis=(1,2));ohlc=((z[:,:,1]>=np.maximum(z[:,:,0],z[:,:,3]))&(z[:,:,2]<=np.minimum(z[:,:,0],z[:,:,3]))&(z[:,:,2]>0)&(z[:,:,4]>=0)&(z[:,:,5]>=0)).all(axis=1)
 close=z[:,-1,3];prev=np.r_[np.nan,close[:-1]];cash=np.zeros(len(days));split=np.ones(len(days));actions={}
 page=(folder/"raw"/(code+".html")).read_bytes().decode("gb18030","replace")
 assert code in page and "\u5206\u7ea2" in page
 for row in re.findall("<tr.*?</tr>",page,re.S):
  items=re.sub("<[^>]+>"," ",row).split()
  if len(items)<7 or items[4]!="\u5b9e\u65bd" or items[5] not in idxdates:continue
  j=idxdates[items[5]]
  # actual payment and listing dates not independently verified; keep locks/receivables if needed
  if j==0 or str(days[j-1].date())!=items[6]:continue
  assert j not in actions
  ca=float(items[3])/10;sp=1+(float(items[1])+float(items[2]))/10
  cash[j]=ca;split[j]=sp;actions[j]=(ca,sp,"9999-12-31" if ca else None)
 ref=(prev-cash)/split
 # Daily reference check when independently available; unmatched data days cannot enter historical lookbacks.
 rawref=json.loads((folder/"raw"/(code+".json")).read_bytes());refclose={r["day"]:float(r["close"]) for r in rawref if r["day"] in idxdates}
 ext=np.array([refclose.get(str(d.date()),np.nan) for d in days]);traded=z[:,:,4].sum(axis=1)>0
 mismatch=np.isfinite(ext)&traded&(np.abs(ext-close)>.0001)
 limit=(abs(close-ref)<=ref*.1+.011)&(ref>0)
 valid=complete&ohlc&~mismatch&limit
 rat=np.where(valid,close/ref,np.nan);log=np.log(rat);amt=np.where(valid,z[:,:,5].sum(axis=1),np.nan)
 liq=roll(amt,20,"median");trade20=roll(np.where(valid,traded.astype(float),np.nan),20)
 # 240-day complete return history, identical lag blocks/long-history availability (at formation)
 # Early screen uses valid past 241 sessions only; no historical missing values forward-filled.
 good=(liq>=1e8)&(prev>3)&(prev<90)&(trade20>=18)&np.isfinite(roll(log,240))&(roll(np.minimum(log,0)**2,120)>0)
 score=pd.Series(log).rolling(10).sum().shift(11).to_numpy()
 ten=z[:,30,3];qual=(liq>=1e8)&(ten>3)&(ten<90)&(z[:,30,4]>0)&(np.abs(ten/ref-1)<.093)&np.isfinite(score)
 return z,ref,actions,valid,good,qual,score,dict(code=code,calendar_days=len(days),complete=int(complete.sum()),valid=int(valid.sum()),mismatch=int(mismatch.sum()),daily_matched=int((np.isfinite(ext)&traded&~mismatch).sum()),daily_reference_n=int((np.isfinite(ext)&traded).sum()),actions=len(actions),first=str(ts.min()),last=str(ts.max()))
# three fixed groups, then strict/half on unchanged opportunities
for group,path,n in [("original","v64",105),("E","v73/E",134),("F","v73/F",123)]:
 folder=R/path;au=pd.read_csv(folder/"data/audit.csv",dtype={"code":str})
 codes=sorted(c for c in au.loc[au.accepted,"code"] if c!="510300");assert len(codes)==n
 D={};rawcache={};need=defaultdict(set)
 for j,c in enumerate(codes):
  try:
   z,ref,actions,valid,good,qual,score,a=raw_data(c,folder);D[c]=(good,qual,score);audit.append(dict(group=group,**a))
  except Exception as ex:
   print("data failure",group,c,type(ex).__name__,str(ex)[:120],flush=True);audit.append(dict(group=group,code=c,error=str(ex)[:160]))
  if (j+1)%30==0:print("feature",group,j+1,flush=True)
 gplans=[]
 for i in eindices:
  # first trading session of event's month, exactly prior-only
  m=days.searchsorted(days[i].replace(day=1))
  candidates=[c for c,(good,qual,score) in D.items() if good[m] and qual[i]]
  picks=sorted(candidates,key=lambda c:(-D[c][2][i],c))[:5]
  p=dict(group=group,variant="top",rep=-1,scope="core",start=str(days[i].date()),formed=str(days[m].date()),eligible=len(candidates),picks=" ".join(picks))
  plans.append(p);gplans.append(p)
  for c in picks:need[c].add(i)
 del D
 for j,(c,evs) in enumerate(sorted(need.items())):
  z,ref,actions,valid,*_=raw_data(c,folder)
  for i in evs:
   last=min(i+15,len(days)-1)
   # if future data is invalid or reference not auditable, stop rather than manufacture fills; all such paths flagged
   bad=np.flatnonzero(~valid[i:last+1]);last=min(last,i+bad[0]-1) if len(bad) else last
   rawcache[c,i]=(z[i:last+1].copy(),ref[i:last+1].copy(),{k-i:v for k,v in actions.items() if i<=k<=last})
  if (j+1)%30==0:print("fixtures",group,j+1,flush=True)
 for p in gplans:
  i=idxdates[p["start"]];names=p["picks"].split()
  L=min([len(rawcache[c,i][0]) for c in names] or [16])
  for c in names:
   z,r,acts=rawcache[c,i];rawcache[c,i]=(z[:L],r[:L],{k:v for k,v in acts.items() if k<L})
  for pressure in ["strict","half"]:
   if len(names)<5 or L<4:
    results.append(dict(**p,pressure=pressure,hold=3,runid=f"{group}/top/-1/{p['start']}/{pressure}/3",settled=False,ret=np.nan,reason="insufficient eligible or verified minute path",available_days=L));continue
   try:results.append(run(p,pressure,3))
   except (AssertionError,ValueError,KeyError) as e:
    print("replay blocked",group,p["start"],pressure,repr(e),flush=True);results.append(dict(**p,pressure=pressure,hold=3,runid=f"{group}/top/-1/{p['start']}/{pressure}/3",settled=False,ret=np.nan,reason="execution guard "+repr(e)))
 print("group complete",group,"data names",len(codes),"rounds",len(results),"unsettled",sum(not r["settled"] for r in results),flush=True)
 for name,rr in [("stock_audit",audit),("stock_plans",plans),("stock_rounds",results),("stock_daily",daily),("stock_fills",trade_rows),("stock_orders",orders),("stock_issues",issues),("stock_invalid_quotes",invalid_quotes)]:pd.DataFrame(rr).to_csv(O/(name+".csv"),index=False)
print("REPLAY COMPLETE",len(results),"fills",len(trade_rows),"orders",len(orders),"unsettled",sum(not r["settled"] for r in results),flush=True)
