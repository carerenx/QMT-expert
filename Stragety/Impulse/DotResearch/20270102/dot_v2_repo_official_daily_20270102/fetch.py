"""Study484 public official FR/FDR historical fixing data and same-day Shibor fallback audit."""
from pathlib import Path
import argparse,urllib.request,time,json,hashlib
import numpy as np,pandas as pd
HOSTS=("https://www.chinamoney.com.cn","https://www.chinamoney.org.cn")
F=["FR001","FR007","FR014","FDR001","FDR007","FDR014"]
def get(host,year,path):
 if path.exists():b=path.read_bytes()
 else:
  u=host+f"/ags/ms/cm-u-bk-currency/FrrHis?lang=CN&startDate={year}-01-01&endDate={year}-12-31&t="+str(int(time.time()*1000))
  H={"User-Agent":"Mozilla/5.0","Referer":host+"/r/cms/chinese/chinamoney/html/currency/frr-fdr-his-cn.html","X-Requested-With":"XMLHttpRequest"}
  with urllib.request.urlopen(urllib.request.Request(u,data=b"",headers=H),timeout=25) as r:b=r.read()
  path.write_bytes(b)
 d=json.loads(b);assert d["head"]["rep_code"]=="200" and not d.get("data",{}).get("message")
 R=[]
 for z in d["records"]:
  m=z["frValueMap"];assert z["lfiProducDate"]==m["date"];R.append({k:m.get(k) for k in ["date"]+F})
 v=pd.DataFrame(R).sort_values("date").reset_index(drop=True);assert v.date.is_unique and len(v)>238 and v.date.min().startswith(str(year)) and v.date.max().startswith(str(year))
 for k in F:v[k]=pd.to_numeric(v[k],errors="coerce")
 return v,hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();o=a.out;raw=o/"raw";raw.mkdir(exist_ok=True,parents=True)
 frames=[];audit=[];alias_errors=[]
 for y in range(2014,2027):
  z,h=get(HOSTS[0],y,raw/f"repo_{y}_0.json");frames.append(z);audit.append(dict(year=y,host=HOSTS[0],rows=len(z),sha256=h))
  try:
   z1,h1=get(HOSTS[1],y,raw/f"repo_{y}_1.json");pd.testing.assert_frame_equal(z,z1);audit.append(dict(year=y,host=HOSTS[1],rows=len(z1),sha256=h1));print(y,len(z),"alias exact",flush=True)
  except Exception as e:alias_errors.append(dict(year=y,error=str(e)));print(y,len(z),"alias unavailable/mismatch",str(e)[:150],flush=True)
 A=pd.concat(frames,ignore_index=True);assert A.date.is_unique
 # FDR publicly launched 2017-05-31. Do not use any earlier values, even if API backfills.
 pre=A.date<"2017-05-31";pre_count=int(A.loc[pre,F[3:]].notna().sum().sum());A.loc[pre,F[3:]]=np.nan
 assert A.loc[~pre,F].notna().all().all() and (A[F].dropna()>=0).all().all()
 A.to_csv(o/"daily_repo.csv",index=False)
 sh=pd.read_csv(a.root/"dot_v2_shibor_official_daily_20270102"/"daily_shibor.csv");Z=A.merge(sh,on="date",how="outer",validate="one_to_one",indicator=True);assert Z._merge.eq("both").all();Z=Z.drop(columns="_merge")
 # no-trade fallback CFETS rule uses Shibor *365/360 where available, cannot identify exact fallback vs coincidence from rate equality.
 for m,k in (("001","ON"),("007","1W"),("014","2W")):
  Z["fr_fdr_"+m]=Z["FR"+m]-Z["FDR"+m];Z["unsecured_secured_"+m]=Z[k]*365/360-Z["FDR"+m]
  for pre in ("FR","FDR"):
   Z[pre+"_possible_fallback_"+m]=(Z[pre+m]-Z[k]*365/360).abs()<=.00005001
 Z.to_csv(o/"joint_funding.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);pd.DataFrame(alias_errors).to_csv(o/"alias_errors.csv",index=False)
 counts=Z.loc[Z.date>="2017-05-31",[c for c in Z if "possible_fallback" in c]].sum().to_dict()
 proof=dict(rows=len(A),matched_shibor_dates=len(Z),fdr_public_start="2017-05-31",pre_public_nonmissing_excluded=pre_count,full_fdr_rows=int(A.FDR001.notna().sum()),alias_errors=len(alias_errors),alias_exact_years=13-len(alias_errors),potential_fallback_counts=counts,vintage_sha=hashlib.sha256((o/"joint_funding.csv").read_bytes()).hexdigest(),time="FR and FDR 11:30; Shibor 11:00. Public latest historical fixes, not original realtime archive; possible fallback equality not definite flag.")
 (o/"proof.json").write_text(json.dumps(proof,indent=2),encoding="utf8");print(proof)
if __name__=="__main__":main()
