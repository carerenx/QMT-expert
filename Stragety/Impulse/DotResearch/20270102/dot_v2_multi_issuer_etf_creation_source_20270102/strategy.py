"""Study510: additional same-index ETF issuers, share change source and split exclusion."""
from pathlib import Path
import argparse,hashlib,json,re,urllib.request,io,time
import numpy as np,pandas as pd
CODES=("510300","510310","510330","510500","510510","510580")
G={"large":CODES[:3],"small":CODES[3:]}
OFFICIAL={"510500":{"2015-04","2022-08"},"510310":{"2024-09"},"510580":{"2015-09","2021-07","2024-08"}}
def sha(b):return hashlib.sha256(b).hexdigest()
def decode(b):
 t=b.decode("utf-8");return json.loads(t[t.find("{"):t.rfind("}")+1])
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out;(o/"split_raw").mkdir(parents=True,exist_ok=True)
 root=r/"dot_v2_sse_etf_monthly_share_flow_source_20270102";proof=json.loads((root/"proof.json").read_text());assert proof["dates"]==145
 prior=pd.read_csv(root/"shares_monthly.csv",dtype={"code":str});dates=sorted(prior.date.unique());R=[];audit=[];events=[]
 for d in dates:
  found={}
  for f in sorted((root/"raw").glob(d+"_*_100.json")):
   b=f.read_bytes();v=decode(b)["result"];assert all(x["STAT_DATE"]==d for x in v)
   for x in v:
    c=x["SEC_CODE"]
    if c in CODES:
     assert c not in found;found[c]=float(x["TOT_VOL"])
   audit.append(dict(date=d,file=f.name,sha256=sha(b),rows=len(v)))
  for c in CODES:R.append(dict(date=d,code=c,shares_10k=found.get(c,np.nan)))
 s=pd.DataFrame(R);j=s[s.code.isin(["510300","510500"])].merge(prior,on=["date","code"],validate="one_to_one",suffixes=("_new","_prior"));assert len(j)==290 and np.array_equal(j.shares_10k_new,j.shares_10k_prior)
 splits={}
 for c in CODES:
  url=f"https://fundf10.eastmoney.com/fhsp_{c}.html";p=o/"split_raw"/(c+".html")
  if p.exists():b=p.read_bytes()
  else:
   with urllib.request.urlopen(urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"}),timeout=30) as f:assert f.status==200;b=f.read()
   p.write_bytes(b);time.sleep(.8)
  tables=pd.read_html(io.StringIO(b.decode("utf-8")));q=[z for z in tables if "\u62c6\u5206\u6298\u7b97\u65e5" in z.columns];assert len(q)==1
  q=q[0];dcol="\u62c6\u5206\u6298\u7b97\u65e5";rcol="\u62c6\u5206\u6298\u7b97\u6bd4\u4f8b";months=set()
  for x in q.to_dict("records"):
   d=str(x[dcol])
   if re.fullmatch(r"\d{4}-\d{2}-\d{2}",d):
    months.add(d[:7]);events.append(dict(code=c,date=d,ratio=x[rcol],source=url,sha256=sha(b),official_confirmed_month=d[:7] in OFFICIAL.get(c,set())))
  # Known officially documented months remain excluded even if third-party table omits them.
  for month in OFFICIAL.get(c,set())-months:events.append(dict(code=c,date=month,ratio="unknown",source="official notice",sha256="",official_confirmed_month=True))
  splits[c]=months|OFFICIAL.get(c,set())
  print(c,sorted(splits[c]),flush=True)
 w=s.pivot(index="date",columns="code",values="shares_10k").sort_index();raw=np.log(w/w.shift(1));f=raw.copy();flags=[]
 for c in CODES:
  bad=w[c].isna()|w[c].shift(1).isna()|(w[c]<=0)|(w[c].shift(1)<=0);known=w.index.str[:7].isin(splits[c]);extreme=raw[c].abs()>np.log(2)
  for d in w.index[known|extreme]:
   flags.append(dict(date=d,code=c,raw_logchange=raw.at[d,c],documented_split=bool(known[w.index.get_loc(d)]),extreme_change=bool(extreme.at[d])))
  f.loc[bad|known|extreme,c]=np.nan
 o1=pd.DataFrame(index=w.index)
 for label,c in G.items():
  n=f[list(c)].notna().sum(axis=1);o1[label+"_n"]=n;o1[label+"_median"]=f[list(c)].median(axis=1).where(n>=2);o1[label+"_creation_breadth"]=(f[list(c)]>0).sum(axis=1).div(n).where(n>=2)
  rest=list(c)[1:];n2=f[rest].notna().sum(axis=1);o1[label+"_other_median"]=f[rest].median(axis=1).where(n2>=1);o1[label+"_other_n"]=n2
 o1["valid"]=(o1.large_n>=2)&(o1.small_n>=2)
 for name,v in [("shares_monthly",s),("source_audit",pd.DataFrame(audit)),("split_events",pd.DataFrame(events)),("excluded_flows",pd.DataFrame(flags))]:v.to_csv(o/(name+".csv"),index=False)
 f.to_csv(o/"per_fund_flow.csv");o1.to_csv(o/"group_flow.csv")
 proof=dict(dates=len(w),codes=len(CODES),same_primary_values_exact=len(j),both_group_min2_valid=int(o1.valid.sum()),excluded_known_or_extreme=len(flags),source_sha=sha((o/"group_flow.csv").read_bytes()),split_vendor_not_independent_public_source=True,group_equal_issuer_median_not_aum_flow=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(w.notna().sum().to_dict());print(o1[["large_n","small_n"]].value_counts())
if __name__=="__main__":main()
