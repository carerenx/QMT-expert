from pathlib import Path
import urllib.request,urllib.parse,json,sys,hashlib,time
import numpy as np,pandas as pd
ROOT=Path(r"C:\01MyProject\QMT-expert\output\impulse");OUT=ROOT/"dot_jump_new_sample_20270101"
sys.path.insert(0,str(ROOT/"lib"));import pyarrow.parquet as pq
def fetch(sid,period,fqt,beg,end):
 p=dict(secid=sid,klt=str(period),fqt=str(fqt),beg=beg,end=end,lmt="10000",fields1="f1,f2,f3,f4,f5,f6",fields2="f51,f52,f53,f54,f55,f56,f57,f58,f59,f60,f61",ut="7eea3edcaed734bea9cbfc24409ed989")
 url="https://push2his.eastmoney.com/api/qt/stock/kline/get?"+urllib.parse.urlencode(p)
 req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://quote.eastmoney.com/"})
 for attempt in range(3):
  try:
   with urllib.request.urlopen(req,timeout=15) as f:x=json.load(f)
   break
  except Exception as e:
   print('fetch retry',sid,period,fqt,type(e).__name__,flush=True)
   if attempt==2:raise
   time.sleep(2+attempt*3)
 z=(x.get("data") or {}).get("klines",[]);assert z
 df=pd.DataFrame([row.split(",") for row in z],columns=["time","open","close","high","low","volume","amount","amplitude","pct","change","turnover"])
 df.time=pd.to_datetime(df.time)
 for k in ["open","close","high","low","volume","amount"]:df[k]=pd.to_numeric(df[k])
 df["volume"]=df.volume*100 # provider lots; verified amount/VWAP below
 assert df.time.is_unique and df.time.is_monotonic_increasing and (df[["open","close","high","low"]]>0).all().all()
 assert (df.high>=df[["open","close"]].max(axis=1)-1e-8).all() and (df.low<=df[["open","close"]].min(axis=1)+1e-8).all() and (df.volume>=0).all()
 ratio=df.loc[df.volume>0,"amount"]/df.loc[df.volume>0,"volume"]
 if fqt==0:assert (ratio>=df.loc[df.volume>0,"low"]*.95).mean()>.95 and (ratio<=df.loc[df.volume>0,"high"]*1.05).mean()>.95
 return df
cal=pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
folder=ROOT/"v64/data";t=pq.ParquetFile(folder/"510300.pq").read(columns=["close","volume"])
oldclose,oldv=[t[k].to_numpy().reshape(-1,241) for k in ["close","volume"]]
act=pd.read_csv(folder/"actions.csv",dtype={"code":str},parse_dates=["date"]);cash=np.zeros(len(cal));split=np.ones(len(cal))
for x in act[act.code=="510300"].itertuples():i=cal.get_loc(x.date);cash[i]=x.cash;split[i]=x.split
ref=(np.r_[oldclose[0,-1],oldclose[:-1,-1]]-cash)/split;oldadj=np.cumprod(oldclose[:,-1]/ref);oldten=np.r_[oldadj[0],oldadj[:-1]]/ref*oldclose[:,30]
r3=oldten/pd.Series(oldadj).shift(3).to_numpy()-1;r10=oldten/pd.Series(oldadj).shift(10).to_numpy()-1
raw=(r3>.025)&~(r10<-.04);hist=np.flatnonzero(raw)[-20:];assert len(hist)==20
threshold=float(np.median(r3[hist]));print("frozen strength threshold",threshold,"last prior event",cal[hist[-1]],flush=True)
raw5=fetch("1.510300",5,0,"20260701","20261231");d0=fetch("1.510300",101,0,"20260701","20261231");d2=fetch("1.510300",101,2,"20260701","20261231")
for key,df in [("etf_5m",raw5),("etf_daily_raw",d0),("etf_daily_hfq",d2)]:df.to_csv(OUT/(key+".csv"),index=False)
assert d0.time.equals(d2.time);d0=d0.set_index("time");d2=d2.set_index("time")
oldidx=pd.Series(oldclose[:,-1],index=cal); common=oldidx.index.intersection(d0.index);err=np.abs(oldidx.loc[common]-d0.loc[common,"close"])
print("ETF overlap",len(common),"matched",int((err<.00051).sum()),"max diff",err.max(),flush=True)
assert len(common)>=10 and (err<.0011).mean()>.95
d0["factor"]=d2.close/d0.close
raw5["day"]=raw5.time.dt.normalize()
dates=pd.DatetimeIndex(raw5.day.unique())
for day,z in raw5.groupby("day"):
 assert len(z)==48 and z.time.dt.strftime("%H:%M").tolist()==[f"{m//60:02d}:{m%60:02d}" for m in list(range(575,691,5))+list(range(785,901,5))]
 assert abs(z.close.iloc[-1]-d0.loc[day,"close"])<.0011
raw5["adjclose"]=raw5.close*raw5.day.map(d0.factor);raw5["adjopen"]=raw5.open*raw5.day.map(d0.factor)
ten=raw5[raw5.time.dt.strftime("%H:%M")=="10:00"].set_index("day").adjclose.reindex(d0.index)
et3=ten/d2.close.shift(3)-1;et10=ten/d2.close.shift(10)-1
volume=raw5[raw5.time.dt.hour<10].groupby("day").volume.sum()+raw5[raw5.time.dt.strftime("%H:%M")=="10:00"].groupby("day").volume.sum()
vr=volume/volume.rolling(20).median().shift(1)
# Need initial clock state unknown because gap; propagate all possibilities for all available observations.
states=set(range(12));out=[]
for j,day in enumerate(dates):
    dip=bool(et10.loc[day]<-.04);jump=bool(et3.loc[day]>.025);before=sorted(states)
    fresh=states=={0} and jump and not dip
    possible=0 in states and jump and not dip
    states={x-1 if x>0 else 11 if dip else 2 if jump else 0 for x in states}
    k=dict(day=str(day.date()),et3=float(et3.loc[day]),et10=float(et10.loc[day]),volume_ratio=float(vr.loc[day]) if pd.notna(vr.loc[day]) else None,prior_states=" ".join(map(str,before)),after_states=" ".join(map(str,sorted(states))),raw_dip=dip,raw_jump=jump,fresh_jump=fresh,possible_jump=possible,warmup=j>=20,complete_exit=j+3<len(dates),strength=bool(et3.loc[day]>threshold),low_volume=bool(vr.loc[day]<1))
    out.append(k)
z=pd.DataFrame(out);z.to_csv(OUT/"new_etf_events.csv",index=False)
eligible=z[z.fresh_jump & z.warmup & z.complete_exit].copy()
eligible.to_csv(OUT/"eligible_events.csv",index=False)
res=dict(threshold=threshold,history_dates=[str(cal[x].date()) for x in hist],old_overlap=len(common),old_overlap_match=int((err<.00051).sum()),new_days=len(dates),first=str(dates[0].date()),last=str(dates[-1].date()),raw_jump=int(z.raw_jump.sum()),raw_dip=int(z.raw_dip.sum()),fresh=int(z.fresh_jump.sum()),eligible=len(eligible),signal_dates=eligible.day.tolist(),strength_pass=int(eligible.strength.sum()),volume_pass=int(eligible.low_volume.sum()))
(OUT/"etf_audit.json").write_text(json.dumps(res,indent=2),encoding="utf-8");print(json.dumps(res),flush=True);print(eligible.to_string(index=False),flush=True)

