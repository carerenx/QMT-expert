"""Study464: full all-phase Treasury state as-of ALFRED reconstruction.
Use only latest common observations actually present at conservative vintage date, never substitute later print."""
import argparse,hashlib,json,io,urllib.request,urllib.parse,concurrent.futures,time
from pathlib import Path
import xml.etree.ElementTree as ET
import numpy as np,pandas as pd
def sha(b):return hashlib.sha256(b).hexdigest()
def fred(p,k):
 x=pd.read_csv(p);return pd.Series(pd.to_numeric(x[k],errors="coerce").to_numpy(),index=pd.to_datetime(x.observation_date)).sort_index()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--batch-size",type=int,default=6);p.add_argument("--workers",type=int,default=4);a=p.parse_args();r=a.root;o=a.out;src=r/"dot_v2_us_yield_curve_state_20270102"
 ns={"d":"http://schemas.microsoft.com/ado/2007/08/dataservices","m":"http://schemas.microsoft.com/ado/2007/08/dataservices/metadata"}
 xml=[]
 for year in (2025,2026):
  b=(o/f"treasury_{year}.xml").read_bytes()
  for z in ET.fromstring(b).findall(".//m:properties",ns):
   dt=z.find("d:NEW_DATE",ns).text[:10];s=z.find("d:BC_2YEAR",ns).text;l=z.find("d:BC_10YEAR",ns).text
   if s is not None and l is not None:xml.append(dict(date=dt,treasury2=float(s),treasury10=float(l),year=year))
 X=pd.DataFrame(xml).set_index("date");assert X.index.is_unique
 s=fred(src/"dgs2_fred.csv","DGS2");l=fred(src/"dgs10_fred.csv","DGS10")
 S=pd.concat([s,l],axis=1);S.columns=["fred2","fred10"];S.index=S.index.strftime("%Y-%m-%d")
 I=S.loc[S.index>="2025-01-01"].join(X,how="outer");I["both"]=I[["fred2","fred10","treasury2","treasury10"]].notna().all(axis=1);I["diff2"]=(I.fred2-I.treasury2).abs();I["diff10"]=(I.fred10-I.treasury10).abs();I["equal"]=I.both&(I.diff2<=.0051)&(I.diff10<=.0051);I.to_csv(o/"treasury_xml_crosscheck.csv")
 arc=pd.read_csv(src/"treasury_archive.csv");arc.index=pd.to_datetime(arc.Date,format="%m/%d/%y").dt.strftime("%Y-%m-%d");V=S.join(arc[["2 Yr","10 Yr"]].apply(pd.to_numeric,errors="coerce"),how="left").rename(columns={"2 Yr":"a2","10 Yr":"a10"})
 good=V[["fred2","fred10"]].notna().all(axis=1)&(V.a2.isna()|((V.fred2-V.a2).abs()<=.0051))&(V.a10.isna()|((V.fred10-V.a10).abs()<=.0051));V=V[good].copy()
 idx=V.index.tolist();loc={v:i for i,v in enumerate(idx)}
 F=pd.read_csv(src/"state_calendar.csv",index_col=0);F.index=F.index.astype(str)
 D=pd.read_csv(src/"decisions.csv");dec=set(D.signal_date.astype(str));trans=F.state.ne(F.state.shift(1))&F.state.ne("unknown")
 selected=F.copy();selected=selected[selected.state.ne("unknown")&selected.known_cn_time.notna()&selected.us_date.notna()]
 rows=[]
 for z in selected.itertuples():
  i=loc[z.us_date];assert i>=20 and i+1<len(idx)
  vintage=pd.Timestamp(z.known_cn_time).tz_convert("America/New_York").date().isoformat();assert vintage==idx[i+1]
  rows.append(dict(signal_date=z.Index,observation_date=z.us_date,reference_date=idx[i-20],vintage_date=vintage,state=z.state,decision=z.Index in dec,transition=bool(trans.loc[z.Index])))
 E=pd.DataFrame(rows).drop_duplicates(["observation_date","reference_date","vintage_date"]).sort_values("vintage_date");E.to_csv(o/"vintage_targets.csv",index=False)

 def classify(a0):
  dy=a0[1,0]-a0[0,0];ds=(a0[1,1]-a0[1,0])-(a0[0,1]-a0[0,0])
  return ("bull_steepen" if ds>0 else ("bull_flatten" if ds<0 else "neutral")) if dy<0 else (("bear_flatten" if ds<0 else ("bear_steepen" if ds>0 else "neutral")) if dy>0 else "neutral")
 def result(z,Z,source_sha,url):
  k0=z.vintage_date.replace("-","");cols=[f"DGS2_{k0}",f"DGS10_{k0}"];a=Z.loc[Z.index<=z.observation_date,cols].apply(pd.to_numeric,errors="coerce").dropna().sort_index()
  if len(a)<21:return None
  vals=a.iloc[[-21,-1]].to_numpy(float);dates=a.index[[-21,-1]].tolist();st=classify(vals)
  current=V.loc[[z.reference_date,z.observation_date],["fred2","fred10"]].to_numpy(float)
  same_dates=dates==[z.reference_date,z.observation_date];same_values=same_dates and bool(np.max(abs(vals-current))<=.0051)
  return dict(observation_date=z.observation_date,reference_date=z.reference_date,vintage_date=z.vintage_date,signal_date=z.signal_date,expected=z.state,reconstructed=st,actual_obs=dates[1],actual_ref=dates[0],dates_same=same_dates,all_four_same=same_values,state_same=st==z.state,asof2_ref=vals[0,0],asof10_ref=vals[0,1],asof2=vals[1,0],asof10=vals[1,1],source_sha=source_sha,url=url)
 prev=r/"dot_v2_treasury_vintage_source_20270102";old=pd.read_csv(prev/"vintage_comparison.csv");old=old.set_index(["observation_date","vintage_date"]);raw_old={sha(f.read_bytes()):f for f in (prev/"alfred_raw").glob("*.csv")}
 oldcache={};cached=[];remaining=[]
 for z in E.itertuples():
  key=(z.observation_date,z.vintage_date)
  if key in old.index:
   rec=old.loc[key];s=rec.source_sha
   if s in raw_old:
    if s not in oldcache:oldcache[s]=pd.read_csv(raw_old[s]).set_index("observation_date")
    q=result(z,oldcache[s],s,rec.url)
    if q:cached.append(q);continue
  remaining.append(z)
 E1=pd.DataFrame(remaining,columns=E.reset_index().columns).drop(columns=["index"]) if remaining else E.iloc[:0]
 raw=o/"alfred_raw";raw.mkdir(exist_ok=True);jobs=[E1.iloc[i:i+a.batch_size] for i in range(0,len(E1),a.batch_size)];print("full targets",len(E),"reused exact dated snapshot",len(cached),"new batches",len(jobs),flush=True)
 def job(t):
  vs=t.vintage_date.tolist();dates=list(t.reference_date)+list(t.observation_date);c0=(pd.Timestamp(min(dates))-pd.Timedelta(days=45)).date().isoformat();c1=max(dates);ids=["DGS2","DGS10"]*len(vs)
  params={"id":",".join(ids),"cosd":",".join([c0]*len(ids)),"coed":",".join([c1]*len(ids)),"vintage_date":",".join(v for v in vs for _ in range(2))}
  url="https://alfred.stlouisfed.org/graph/alfredgraph.csv?"+urllib.parse.urlencode(params);f=raw/(vs[0]+"_"+vs[-1]+"_"+str(len(vs))+".csv");err=""
  for k in range(2):
   try:
    if f.exists():b=f.read_bytes()
    else:
     with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=50) as rr:b=rr.read()
    Z=pd.read_csv(io.BytesIO(b)).set_index("observation_date")
    expected={f"{a}_{v.replace('-','')}" for v in vs for a in ("DGS2","DGS10")};assert expected.issubset(Z.columns)
    f.write_bytes(b);ret=[]
    for z in t.itertuples():
     q=result(z,Z,sha(b),url)
     if q:ret.append(q)
    return ret,None
   except Exception as e:err=repr(e);time.sleep(.7)
  return [],dict(first=vs[0],last=vs[-1],url=url,error=err)
 R=list(cached);Err=[]
 with concurrent.futures.ThreadPoolExecutor(max_workers=a.workers) as ex:
  for i,(z,e) in enumerate(ex.map(job,jobs)):
   R+=z
   if e:Err.append(e)
   if (i+1)%5==0:
    pd.DataFrame(R).to_csv(o/"vintage_comparison_partial.csv",index=False);pd.DataFrame(Err).to_csv(o/"vintage_errors_partial.csv",index=False);print("batches",i+1,"of",len(jobs),"checked",len(R),flush=True)
 C=pd.DataFrame(R);C.to_csv(o/"vintage_comparison.csv",index=False);pd.DataFrame(Err).to_csv(o/"vintage_errors.csv",index=False)

 key=C.set_index(["observation_date","vintage_date"]).reconstructed.to_dict() if len(C) else {}
 results=[]
 for z in F.itertuples():
  if z.state=="unknown" or pd.isna(z.known_cn_time) or pd.isna(z.us_date):results.append("unknown");continue
  vin=pd.Timestamp(z.known_cn_time).tz_convert("America/New_York").date().isoformat()
  results.append(key.get((z.us_date,vin),"unknown"))
 F["original_state"]=F.state;F["strict_vintage_state"]=results
 F["changed"]=F.original_state.ne(F.strict_vintage_state);F.to_csv(o/"strict_vintage_calendar.csv")
 proof=dict(target_vintages=len(E),observed_vintages=len(C),reused=len(cached),missing_vintages=len(E)-len(C),dates_same=int(C.dates_same.sum()) if len(C) else 0,four_values_same=int(C.all_four_same.sum()) if len(C) else 0,state_same=int(C.state_same.sum()) if len(C) else 0,china_rows=len(F),changed_rows=int(F.changed.sum()),time_of_day_not_proven=True,scope="all eligible calendar vintages, actual date-level snapshots with earlier-known fallback; no future values")
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof,flush=True);print(C[~C.state_same][["observation_date","vintage_date","expected","reconstructed","actual_obs","actual_ref"]].to_string(index=False))
if __name__=="__main__":main()

