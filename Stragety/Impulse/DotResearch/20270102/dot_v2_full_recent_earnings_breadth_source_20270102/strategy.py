"""Study505: extend recent announcement-lagged finance to full historical constituents."""
from pathlib import Path
import argparse,hashlib,json,struct,zlib
import numpy as np,pandas as pd
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 source=r/"dot_tdx_fundamental_20270102";man=json.loads((source/"financial_source.json").read_text());files=[f for f in man["files"] if f["name"].endswith(".dat")];assert len(files)==31
 pm=r/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz";pv=r/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz";pf=r/"dot_baostock_monthly_valuation_20270102"/"monthly_financial_matched.npz"
 M=np.load(pm);V=np.load(pv);F=np.load(pf);assert np.array_equal(M["codes"],V["codes"]) and np.array_equal(M["dates"],V["dates"]);dates=pd.DatetimeIndex(pd.to_datetime(F["dates"]));assert len(dates)==84
 fields=[40,238,271,299,308,314,319];R=[];audit=[]
 for fi in files:
  f=source/fi["name"];b=f.read_bytes();assert len(b)==fi["size"] and sha(b)==fi["sha256"] and zlib.crc32(b)&0xffffffff==fi["crc"]
  ver,dt,n,item,sz,last=struct.unpack_from("<hIHIII",b);assert ver==1 and dt==int(f.stem[4:]) and sz%4==0 and sz//4>=max(fields)
  offsets=[];names=[]
  for i in range(n):
   name,flag,off=struct.unpack_from("<6scI",b,20+11*i);names.append(name.decode("ascii"));offsets.append(off)
  assert offsets==list(range(20+11*n,20+11*n+n*sz,sz)) and offsets[-1]+sz==len(b)
  w=np.frombuffer(b,dtype="<f4",count=n*(sz//4),offset=20+11*n).reshape(n,-1);x=pd.DataFrame(w[:,np.array(fields)-1],columns=["FN"+str(k) for k in fields]);x["code6"]=names;x["report"]=pd.Timestamp(str(dt))
  aa=x.FN314.to_numpy(float);good=np.isfinite(aa)&(aa>=190101)&(aa<=261231)&(abs(aa-np.round(aa))<.001);ann=pd.Series(pd.NaT,index=x.index,dtype="datetime64[ns]");ann.loc[good]=pd.to_datetime(pd.Series(aa[good].astype(int)+20000000,index=x.index[good]).astype(str),format="%Y%m%d",errors="coerce");x["announce"]=ann
  du=x.code6.duplicated(keep=False);valid=(x.announce>=x.report)&(x.announce<=pd.Timestamp("2026-12-31"))&(x.FN40>0)&(x.FN238>0)&~du
  R.append(x[valid]);audit.append(dict(file=f.name,rows=n,valid=int(valid.sum()),ambiguous=int(du.sum()),sha256=fi["sha256"]))
 P=pd.concat(R,ignore_index=True);assert not P.duplicated(["code6","report"]).any()
 codes=sorted(P.code6.unique());ci={c:i for i,c in enumerate(codes)};S=(len(dates),len(codes));Z={k:np.full(S,np.nan) for k in ["earnings","revenue","book","shares"]};ann=np.full(S,"",dtype="U10")
 for c,W in P.groupby("code6"):
  k=ci[c]
  for row in W.sort_values("report").itertuples():
   start=dates.searchsorted(row.announce,side="right");end=dates.searchsorted(row.report+pd.Timedelta(days=200),side="right")
   if end<=start:continue
   for key,val in [("earnings",row.FN308*1e4),("revenue",row.FN319*1e4),("book",row.FN271-row.FN299),("shares",row.FN238)]:Z[key][start:end,k]=val
   ann[start:end,k]=str(row.announce.date())
 ds=dates.strftime("%Y-%m-%d").to_numpy(dtype="U10");assert (ann[ann!=""]<np.broadcast_to(ds[:,None],S)[ann!=""]).all()
 oldcodes=pd.Index([str(c)[3:] for c in F["codes"]]);ix=pd.Index(codes).get_indexer(oldcodes);known=ix>=0;checks={}
 for k in Z:
  a=Z[k][:,ix[known]];b=F[k][:,known];np.testing.assert_allclose(a,b,equal_nan=True,rtol=0,atol=0);assert np.isnan(F[k][:,~known]).all();checks[k]=int(np.isfinite(a).sum())
 di=pd.Index(V["dates"]).get_indexer(ds);assert (di>=0).all();members=M["membership"][di];requests=M["request"][di];idx=M["indexes"].tolist();allcodes=V["codes"];mi=pd.Index(codes).get_indexer([str(c)[3:] for c in allcodes]);safe=np.maximum(mi,0);hit=mi>=0
 price=V["close"][di];q=(V["trade"][di]==1)&np.isfinite(price)&(price>0);profit=Z["earnings"];rev=Z["revenue"];T=[]
 for j in range(12,len(ds)):
  d=ds[j]
  for nm,n in (("hs300",300),("zz500",500)):
   k=idx.index(nm);request=str(requests[j,k]);assert not request or request<d;mem=members[j,:,k];count=int(mem.sum())
   e=profit[j,safe];ep=profit[j-12,safe];rr=rev[j,safe];rp=rev[j-12,safe];good=mem&q[j]&hit&np.isfinite(e)&np.isfinite(ep)&np.isfinite(rr)&np.isfinite(rp);known=int(good.sum())
   valid=bool(request) and (pd.Timestamp(str(d))-pd.Timestamp(request)).days<=45 and count==n and known>=.8*n and not(nm=="zz500" and request=="2021-09-30")
   row=dict(date=d,index=nm,request=request,count=count,known=known,coverage=known/n,valid=valid)
   row["profit_improve"]=np.mean(e[good]>ep[good]) if valid else np.nan;row["revenue_improve"]=np.mean(rr[good]>rp[good]) if valid else np.nan;row["both_improve"]=np.mean((e[good]>ep[good])&(rr[good]>rp[good])) if valid else np.nan;row["positive_profit"]=np.mean(e[good]>0) if valid else np.nan;T.append(row)
 t=pd.DataFrame(T);w=t.pivot(index="date",columns="index",values=["valid","profit_improve","revenue_improve","both_improve","positive_profit"]);v=pd.DataFrame(index=w.index);v["valid_growth"]=w["valid"].all(axis=1)
 for k in ("profit_improve","revenue_improve","both_improve","positive_profit"):v[k+"_gap"]=(pd.to_numeric(w[k]["zz500"],errors="coerce")-pd.to_numeric(w[k]["hs300"],errors="coerce")).where(v.valid_growth)
 v.to_csv(o/"relative_monthly.csv");t.to_csv(o/"source_audit.csv",index=False);pd.DataFrame(audit).to_csv(o/"finance_audit.csv",index=False)
 proof=dict(files=len(files),valid_reports=len(P),all_codes=len(codes),common_fixed_exact_values=checks,months=len(v),both_valid80=int(v.valid_growth.sum()),coverage_median=t.groupby("index").coverage.median().to_dict(),coverage_min=t.groupby("index").coverage.min().to_dict(),strict_announcement_before_month_end=True,archive_revision_risk=True,source_manifest_sha=sha((source/"financial_source.json").read_bytes()))
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()
