"""Study486 public CFETS central parity and intraday reference rate, ordinary pagination only."""
from pathlib import Path
import argparse,urllib.request,urllib.parse,json,time,hashlib,concurrent.futures
import numpy as np,pandas as pd
HOST="https://www.chinamoney.com.cn";ALIAS="https://www.shibor.sh.cn"
def req(host,path,q,f,referer):
 if f.exists():b=f.read_bytes()
 else:
  u=host+path+"?"+urllib.parse.urlencode(q)
  H={"User-Agent":"Mozilla/5.0","Referer":host+referer,"X-Requested-With":"XMLHttpRequest"}
  for i in range(3):
   try:
    with urllib.request.urlopen(urllib.request.Request(u,data=b"",headers=H),timeout=20) as r:b=r.read()
    f.write_bytes(b);break
   except Exception:
    if i==2:raise
    time.sleep(.5*(i+1))
 d=json.loads(b);assert d["head"]["rep_code"]=="200";return d,hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True)
 audits=[];R=[];C=[];alias=[]
 for y in range(2015,2027):
  s=f"{y}-01-01" if y>2015 else "2015-08-24";e=f"{y}-12-31";sr=pd.Timestamp(s).strftime("%d %b %Y");er=pd.Timestamp(e).strftime("%d %b %Y")
  params=dict(lang="cn",startDateTool=sr,endDateTool=er,currencyCode="USD.CNY");d,h=req(HOST,"/ags/ms/cm-u-bk-fx/RefRateHis",params,raw/f"reference_{y}.json","/chinese/homefxrrm/")
  assert not d["data"].get("message");z=pd.DataFrame(d["records"]);assert z.ccyPair.eq("USD/CNY").all();z=z[["dealDate","rateOf10hour","rateOf11hour","rateOf14hour","rateOf15hour"]].rename(columns={"dealDate":"date","rateOf10hour":"rate10","rateOf11hour":"rate11","rateOf14hour":"rate14","rateOf15hour":"rate15"});assert z.date.is_unique and z.date.min()>=s and z.date.max()<=e;R.append(z)
  audits.append(dict(year=y,kind="reference",page=0,rows=len(z),sha256=h))
  try:
   da,ha=req(ALIAS,"/ags/ms/cm-u-bk-fx/RefRateHis",params,raw/f"reference_alias_{y}.json","/chinese/homefxrrm/")
   assert d["records"]==da["records"];alias.append(dict(year=y,kind="reference",rows=len(z),sha256=ha,status="exact"))
  except Exception as ex:alias.append(dict(year=y,kind="reference",status=str(ex)))
  # Official UI uses pageSize 10; follow normal pagination, do not use restricted Excel endpoint.
  def page(k,host=HOST,label=""):
   q=dict(startDate=s,endDate=e,currency="USD/CNY",pageNum=k,pageSize=10)
   return req(host,"/ags/ms/cm-u-bk-ccpr/CcprHisNew",q,raw/f"parity{label}_{y}_{k:02}.json","/chinese/bkccpr/")
  p1,h1=page(1);total=int(p1["data"]["total"]);pages=int(p1["data"]["pageTotal"]);assert p1["data"]["searchlist"]==["USD/CNY"] and not p1["data"]["flagMessage"]
  allp=[(1,p1,h1)]
  with concurrent.futures.ThreadPoolExecutor(max_workers=3) as ex:
   for k,(d,h) in zip(range(2,pages+1),ex.map(page,range(2,pages+1))):allp.append((k,d,h))
  zz=[]
  for k,d,h in allp:
   assert int(d["data"]["pageNum"])==k and int(d["data"]["total"])==total and d["data"]["searchlist"]==["USD/CNY"]
   for q in d["records"]:assert len(q["values"])==1;zz.append(dict(date=q["date"],fix=q["values"][0]))
   audits.append(dict(year=y,kind="parity",page=k,rows=len(d["records"]),sha256=h))
  w=pd.DataFrame(zz);assert len(w)==total and w.date.is_unique and w.date.min()>=s and w.date.max()<=e;C.append(w)
  try:
   da,ha=page(1,ALIAS,"_alias");assert p1["records"]==da["records"];alias.append(dict(year=y,kind="parity_first_page",rows=len(da["records"]),sha256=ha,status="exact"))
  except Exception as ex:alias.append(dict(year=y,kind="parity_first_page",status=str(ex)))
  print(y,"reference",len(z),"parity",len(w),"pages",pages,flush=True)
 R=pd.concat(R).sort_values("date").reset_index(drop=True);C=pd.concat(C).sort_values("date").reset_index(drop=True);assert R.date.is_unique and C.date.is_unique
 A=C.merge(R,on="date",how="outer",validate="one_to_one",indicator=True);A["calendar_join"]=A.pop("_merge")
 for k in ("fix","rate10","rate11","rate14","rate15"):A[k]=pd.to_numeric(A[k],errors="coerce")
 # rate15 timestamp not used as close signal; keep only 10,11,14 signals for future strategies.
 for k in ("rate10","rate11","rate14"):A["premium_"+k]=np.log(A[k]/A.fix)
 A.to_csv(o/"daily_usdcny.csv",index=False);pd.DataFrame(audits).to_csv(o/"source_audit.csv",index=False);pd.DataFrame(alias).to_csv(o/"alias_audit.csv",index=False)
 proof=dict(rows=len(A),join=A.calendar_join.value_counts().to_dict(),nonnull=A[["fix","rate10","rate11","rate14","rate15"]].notna().sum().to_dict(),alias_exact=pd.DataFrame(alias).status.eq("exact").sum().item(),alias_checks=len(alias),public_page_size=10,excel_403_not_bypassed=True,source_sha=hashlib.sha256((o/"daily_usdcny.csv").read_bytes()).hexdigest(),known_time="fix 09:15; spot references prior 30 sec at 10/11/14:00, use equity close or later; 15:00 excluded from decision")
 (o/"proof.json").write_text(json.dumps(proof,indent=2),encoding="utf8");print(proof)
if __name__=="__main__":main()
