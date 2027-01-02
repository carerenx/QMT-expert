"""Study494: point-in-time membership and matched monthly valuation source."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 pm=r/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz";pv=r/"dot_baostock_monthly_valuation_20270102"/"monthly_actual.npz";pf=r/"dot_baostock_monthly_valuation_20270102"/"monthly_financial_matched.npz"
 M=np.load(pm);V=np.load(pv);F=np.load(pf);dates=V["dates"];codes=V["codes"];assert np.array_equal(codes,F["codes"]) and np.array_equal(dates,F["dates"]) and len(dates)==84
 ci=pd.Index(M["codes"]).get_indexer(codes);di=pd.Index(M["dates"]).get_indexer(dates);assert (ci>=0).all() and (di>=0).all()
 members=M["membership"][di][:,ci,:];all_members=M["membership"][di];requests=M["request"][di];idx=M["indexes"].tolist()
 quality=V["quality"];pb=V["pb"];pe=V["pe"];cap=V["close"]*F["shares"];book=F["book"];earn=F["earnings"]
 b0=np.divide(1,pb,out=np.full(pb.shape,np.nan),where=pb>0);b1=np.divide(book,cap,out=np.full(pb.shape,np.nan),where=(book>0)&(cap>0))
 e0=np.divide(1,pe,out=np.full(pe.shape,np.nan),where=pe!=0);e1=np.divide(earn,cap,out=np.full(pe.shape,np.nan),where=cap>0)
 R=[]
 for j,d in enumerate(dates):
  for nm,k0 in (("hs300",300),("zz500",500)):
   k=idx.index(nm);request=str(requests[j,k]);assert not request or request<d
   mem=members[j,:,k];count=int(all_members[j,:,k].sum());bm=mem&quality[j]&np.isfinite(b0[j])&np.isfinite(b1[j]);em=mem&quality[j]&np.isfinite(e0[j])&np.isfinite(e1[j])
   common=bm&em;known=int(common.sum());req_ok=bool(request) and (pd.Timestamp(str(d))-pd.Timestamp(request)).days<=45 and count==k0 and not(nm=="zz500" and request=="2021-09-30")
   valid=req_ok and known>=.8*k0
   rr=dict(date=d,index=nm,request=request,membership_count=count,fixed_list_count=int(mem.sum()),book_pair=int(bm.sum()),earn_pair=int(em.sum()),common_count=known,coverage=known/k0,valid=valid,valid90=req_ok and known>=.9*k0)
   for field,x,y in [("book",b0,b1),("earn",e0,e1)]:
    if valid:
     u=x[j,common];v=y[j,common];rr[field+"_bao"]=np.median(u);rr[field+"_tdx"]=np.median(v);rr[field+"_relative_median_error"]=np.median(np.abs(u-v)/np.maximum(abs(u),1e-6));rr[field+"_sign_agree"]=np.mean(np.sign(u)==np.sign(v))
    else:
     for n in ("bao","tdx","relative_median_error","sign_agree"):rr[field+"_"+n]=np.nan
   R.append(rr)
 t=pd.DataFrame(R);t.to_csv(o/"source_audit.csv",index=False)
 w=t.pivot(index="date",columns="index",values=["valid","valid90","book_bao","book_tdx","earn_bao","earn_tdx"])
 v=pd.DataFrame(index=w.index);v["valid"]=w["valid"].all(axis=1);v["valid90"]=w["valid90"].all(axis=1)
 for c in ("book_bao","book_tdx","earn_bao","earn_tdx"):
  v[c+"_gap"]=pd.to_numeric(w[c]["zz500"],errors="coerce")-pd.to_numeric(w[c]["hs300"],errors="coerce")
  v[c+"_gap"]=v[c+"_gap"].where(v.valid)
 v.to_csv(o/"relative_monthly.csv")
 proof=dict(months=len(v),both_valid80=int(v.valid.sum()),both_valid90=int(v.valid90.sum()),coverage_min={k:float(g.coverage.min()) for k,g in t.groupby("index")},coverage_median={k:float(g.coverage.median()) for k,g in t.groupby("index")},membership_prior_request=True,month_end_source_causal_availability_assumed_next_session=True,source_sha={p.name:sha(p) for p in (pm,pv,pf)},official_index_valuation=False,original_archive_vintage=False)
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(t.groupby("index")[["coverage","book_relative_median_error","earn_relative_median_error"]].median())
if __name__=="__main__":main()

