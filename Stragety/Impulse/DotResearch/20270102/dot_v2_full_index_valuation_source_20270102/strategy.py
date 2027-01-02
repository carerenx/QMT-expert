"""Study495: extend source to all historical constituent names, not fixed 4422."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def sha(p):
 h=hashlib.sha256()
 with p.open("rb") as f:
  for b in iter(lambda:f.read(1<<20),b""):h.update(b)
 return h.hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 pm=r/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz";pv=r/"dot_baostock_monthly_valuation_20270102"/"monthly_actual.npz";pf=r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz"
 M=np.load(pm);V=np.load(pv);F=np.load(pf);dates=V["dates"];codes=V["codes"];assert np.array_equal(M["codes"],F["codes"]) and np.array_equal(M["dates"],F["dates"])
 ci=pd.Index(F["codes"]).get_indexer(codes);di=pd.Index(F["dates"]).get_indexer(dates);assert (ci>=0).all() and (di>=0).all()
 membership=M["membership"][di];requests=M["request"][di];idx=M["indexes"].tolist()
 trade=F["trade"][di]==1;pb=F["pbMRQ"][di].astype(float);pe=F["peTTM"][di].astype(float);pclose=F["close"][di].astype(float);q=trade&np.isfinite(pclose)&(pclose>0);book=np.divide(1,pb,out=np.full(pb.shape,np.nan),where=pb>0);earn=np.divide(1,pe,out=np.full(pe.shape,np.nan),where=pe!=0)
 for x,y in [(pb,V["pb"]),(pe,V["pe"])]:
  u=x[:,ci];m=V["quality"]&np.isfinite(u)&np.isfinite(y);assert np.allclose(u[m],y[m],rtol=1e-6,atol=1e-5)
 R=[];sub=np.zeros(len(F["codes"]),bool);sub[ci]=True
 for j,d in enumerate(dates):
  for nm,k0 in (("hs300",300),("zz500",500)):
   k=idx.index(nm);request=str(requests[j,k]);assert not request or request<d
   mem=membership[j,:,k];count=int(mem.sum());valid_mem=mem&q[j]&np.isfinite(book[j])&np.isfinite(earn[j]);known=int(valid_mem.sum());req_ok=bool(request) and (pd.Timestamp(str(d))-pd.Timestamp(request)).days<=45 and count==k0 and not(nm=="zz500" and request=="2021-09-30")
   valid=req_ok and known>=.9*k0
   rr=dict(date=d,index=nm,request=request,membership_count=count,known=known,coverage=known/k0,valid=valid,extra_codes=int((valid_mem&~sub).sum()),fixed_known=int((valid_mem&sub).sum()))
   for name,z in [("book",book),("earn",earn)]:
    rr[name+"_full"]=np.median(z[j,valid_mem]) if valid else np.nan
    rr[name+"_fixed"]=np.median(z[j,valid_mem&sub]) if valid and (valid_mem&sub).sum()>=.8*k0 else np.nan
   R.append(rr)
 t=pd.DataFrame(R);t.to_csv(o/"source_audit.csv",index=False)
 w=t.pivot(index="date",columns="index",values=["valid","book_full","book_fixed","earn_full","earn_fixed"]);v=pd.DataFrame(index=w.index);v["valid"]=w["valid"].all(axis=1)
 for k in ("book_full","book_fixed","earn_full","earn_fixed"):v[k+"_gap"]=(pd.to_numeric(w[k]["zz500"],errors="coerce")-pd.to_numeric(w[k]["hs300"],errors="coerce")).where(v.valid)
 v.to_csv(o/"relative_monthly.csv")
 n=int(v.valid.sum());proof=dict(months=len(v),both_valid90=n,coverage_median={k:float(g.coverage.median()) for k,g in t.groupby("index")},coverage_min={k:float(g.coverage.min()) for k,g in t.groupby("index")},extra_member_months=int(t.extra_codes.sum()),same_provider_monthly_ratios_agree=True,source_sha={p.name:sha(p) for p in (pm,pv,pf)},not_official_index_valuation=True,not_realtime_archive_vintage=True)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(t.groupby("index")[["coverage","extra_codes"]].agg(["median","max"]))
if __name__=="__main__":main()
