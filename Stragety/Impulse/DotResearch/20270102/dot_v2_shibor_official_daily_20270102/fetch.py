"""Study482 public official daily SHIBOR benchmark history, alias equality and panel reconstruction."""
from pathlib import Path
import argparse,urllib.request,urllib.parse,json,time,hashlib
import pandas as pd,numpy as np
HOSTS=("https://www.shibor.sh.cn","https://www.chinamoney.com.cn")
FIELDS=["ON","1W","2W","1M","3M","6M","9M","1Y"]
def request(host,path,raw,params=None):
 if raw.exists():b=raw.read_bytes()
 else:
  data=urllib.parse.urlencode(params).encode() if params else b""
  H={"User-Agent":"Mozilla/5.0","Referer":host+"/r/cms/shibor/chinamoney/html/shiborOrg/shibor-def-down-iframe.html","X-Requested-With":"XMLHttpRequest"}
  with urllib.request.urlopen(urllib.request.Request(host+path,data=data,headers=H),timeout=30) as r:b=r.read()
  raw.write_bytes(b)
 return json.loads(b),hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True)
 frames=[];audit=[];Q=[];errs=[]
 for y in range(2014,2027):
  f=[]
  for h,host in enumerate(HOSTS):
   q=f"/ags/ms/cm-u-bk-shibor/ShiborHis?lang=cn&startDate={y}-01-01&endDate={y}-12-31&t="+str(int(time.time()*1000))
   d,sha=request(host,q,raw/f"fix_{y}_{h}.json");assert d["head"]["rep_code"]=="200" and not d["data"]["message"],d.get("data",{}).get("message")
   z=pd.DataFrame(d["records"])[["showDateCN"]+FIELDS].rename(columns={"showDateCN":"date"}).sort_values("date").reset_index(drop=True);assert z.date.is_unique and len(z)>238 and z.date.min().startswith(str(y)) and z.date.max().startswith(str(y))
   for c in FIELDS:z[c]=pd.to_numeric(z[c],errors="raise")
   assert not z[FIELDS].isna().any().any() and (z[FIELDS]>=0).all().all()
   f.append(z);audit.append(dict(year=y,host=host,rows=len(z),first=z.date.min(),last=z.date.max(),sha256=sha,path=raw.name+f"/fix_{y}_{h}.json"))
  pd.testing.assert_frame_equal(f[0],f[1]);frames.append(f[0]);print(y,len(f[0]),"alias exact",flush=True)
 A=pd.concat(frames).sort_values("date").reset_index(drop=True);assert A.date.is_unique;A.to_csv(o/"daily_shibor.csv",index=False)
 # Current public member list from the exact historical quote UI; may omit previous panel members.
 j,sha=request(HOSTS[0],"/r/cms/www/chinamoney/data//shibor/shibor-pnl-bk.json",raw/"panel_members.json");rr=j["records"]
 params=dict(memCode="".join("|"+x["memCode"] for x in rr),instnCnNm="".join("|"+x["cname"]+("|汇丰中国" if x["cname"]=="汇丰银行" else "") for x in rr),instnEnNm="".join("|"+x["ename"] for x in rr),lang="cn")
 for y in range(2014,2027):
  # full-year query if permitted, without auth; endpoint may cap range and we preserve error
  try:
   d,h=request(HOSTS[0],"/ags/ms/cm-u-bk-shibor/ShiborPriHis?t="+str(int(time.time()*1000)),raw/f"quotes_{y}.json",dict(params,startDate=f"{y}-01-01",endDate=f"{y}-12-31"))
   if d.get("data",{}).get("message"):raise ValueError(d["data"]["message"])
   z=pd.DataFrame(d["records"])[["showDateCN","abbrname"]+FIELDS].rename(columns={"showDateCN":"date","abbrname":"bank"})
   for c in FIELDS:z[c]=pd.to_numeric(z[c],errors="coerce")
   assert len(z)>0 and not z.duplicated(["date","bank"]).any()
   Q.append(z);audit.append(dict(year=y,host="quote_panel_current_members",rows=len(z),first=z.date.min(),last=z.date.max(),sha256=h,path=raw.name+f"/quotes_{y}.json"));print(y,len(z),"quotes",flush=True)
  except Exception as e:errs.append(dict(year=y,error=str(e)));print("quotes error",y,e,flush=True)
 pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);pd.DataFrame(errs).to_csv(o/"quote_errors.csv",index=False)
 if Q:
  Q=pd.concat(Q,ignore_index=True);R=[];fix=A.set_index("date")
  for dt,g in Q.groupby("date"):
   if dt not in fix.index:continue
   for field in FIELDS:
    v=np.sort(g[field].dropna().to_numpy());n=len(v)
    if n<=8:continue
    mean4=float(v[4:-4].mean());mean2=float(v[2:-2].mean());f=float(fix.loc[dt,field]);R.append(dict(date=dt,field=field,count=n,official=f,trim4=mean4,delta4=abs(f-mean4),trim2=mean2,delta2=abs(f-mean2)))
  R=pd.DataFrame(R);R.to_csv(o/"quote_reconstruction.csv",index=False)
  # Rule current 4 high/low trimmed; keep historical mismatch rather than substituting quotes.
  T=R.assign(year=R.date.str[:4],match4=R.delta4<=.00005001,match2=R.delta2<=.00005001).groupby("year").agg(rows=("date","size"),n_min=("count","min"),n_max=("count","max"),match4=("match4","sum"),match2=("match2","sum"),maxdelta4=("delta4","max")).reset_index()
  T.to_csv(o/"quote_summary.csv",index=False);print(T.to_string(index=False));print("rows",len(A),"quote days",Q.date.nunique())
 proof=dict(fix_rows=len(A),alias_exact_fields=len(A)*len(FIELDS),year_ranges=13,raw_source="CFETS public historic UI",quote_reconstruction_only="current 18 member roster, historical changes possible",date_time="published 11:00 per rule public page, strategy close or later; no vintage archive proof",vintage_sha=hashlib.sha256((o/"daily_shibor.csv").read_bytes()).hexdigest())
 (o/"proof.json").write_text(json.dumps(proof,indent=2),encoding="utf8");print(proof)
if __name__=="__main__":main()
