"""Study497: historical relative corporate earnings improvement breadth, no price outcomes."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 pm=r/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz";pv=r/"dot_baostock_monthly_valuation_20270102"/"monthly_actual.npz";pf=r/"dot_baostock_monthly_valuation_20270102"/"monthly_financial_matched.npz"
 M=np.load(pm);V=np.load(pv);F=np.load(pf);dates=V["dates"];codes=V["codes"];assert np.array_equal(codes,F["codes"]) and np.array_equal(dates,F["dates"])
 ci=pd.Index(M["codes"]).get_indexer(codes);di=pd.Index(M["dates"]).get_indexer(dates);assert (ci>=0).all() and (di>=0).all()
 full=M["membership"][di];mem=full[:,ci,:];requests=M["request"][di];idx=M["indexes"].tolist();earn=F["earnings"];revenue=F["revenue"];book=F["book"];q=V["quality"]
 R=[]
 for j in range(12,len(dates)):
  d=dates[j]
  for nm,num in (("hs300",300),("zz500",500)):
   k=idx.index(nm);request=str(requests[j,k]);assert not request or request<d
   a=mem[j,:,k];n=int(full[j,:,k].sum());valid=a&q[j]&np.isfinite(earn[j])&np.isfinite(earn[j-12])&np.isfinite(revenue[j])&np.isfinite(revenue[j-12])
   count=int(valid.sum());ok=bool(request) and (pd.Timestamp(str(d))-pd.Timestamp(request)).days<=45 and n==num and count>=.8*num and not(nm=="zz500" and request=="2021-09-30")
   row=dict(date=d,index=nm,request=request,expected=num,known=count,coverage=count/num,valid=ok)
   for name,arr in [("profit",earn),("revenue",revenue)]:
    cur=arr[j,valid];prev=arr[j-12,valid]
    row[name+"_improve"]=float(np.mean(cur>prev)) if ok else np.nan
    row[name+"_decline"]=float(np.mean(cur<prev)) if ok else np.nan
   row["both_improve"]=float(np.mean((earn[j,valid]>earn[j-12,valid])&(revenue[j,valid]>revenue[j-12,valid]))) if ok else np.nan
   row["positive_profit"]=float(np.mean(earn[j,valid]>0)) if ok else np.nan
   R.append(row)
 t=pd.DataFrame(R);t.to_csv(o/"source_audit.csv",index=False);w=t.pivot(index="date",columns="index",values=["valid","profit_improve","revenue_improve","both_improve","positive_profit"]);v=pd.DataFrame(index=w.index);v["valid_growth"]=w["valid"].all(axis=1)
 for k in ("profit_improve","revenue_improve","both_improve","positive_profit"):v[k+"_gap"]=(pd.to_numeric(w[k]["zz500"],errors="coerce")-pd.to_numeric(w[k]["hs300"],errors="coerce")).where(v.valid_growth)
 v.to_csv(o/"relative_monthly.csv")
 proof=dict(months=len(v),both_valid80=int(v.valid_growth.sum()),coverage_median={k:float(g.coverage.median()) for k,g in t.groupby("index")},coverage_min={k:float(g.coverage.min()) for k,g in t.groupby("index")},membership_strict_prior_request=True,financial_asof_announcement_lag=True,archive_revision_risk=True,source_sha={p.name:sha(p) for p in (pm,pv,pf)})
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(t.groupby("index")[["coverage","profit_improve","both_improve"]].median())
if __name__=="__main__":main()
