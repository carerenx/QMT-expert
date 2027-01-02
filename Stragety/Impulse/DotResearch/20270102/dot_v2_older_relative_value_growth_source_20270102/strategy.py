"""Study503: independent old membership-matched relative valuation and earnings breadth source."""
from pathlib import Path
import argparse,hashlib,json
import numpy as np,pandas as pd
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);p.add_argument("--partial",action="store_true");a=p.parse_args();r=a.root;o=a.out
 src=r/"dot_v2_older_index_valuation_history_20270102";fp=r/"dot_v2_older_finance_announcement_panel_20270102"/"financial_asof_monthly.npz";cal=pd.read_csv(src/"calendar.csv",dtype=str);dates=cal[cal.is_trading_day=="1"].calendar_date;ds=dates.groupby(dates.str[:7]).max().tolist();assert len(ds)==85
 if not a.partial:assert (src/"proof.json").exists()
 audit=pd.read_csv(src/"source_audit.csv",dtype={"type":str,"date":str});assert not audit.duplicated(["type","date"]).any();raw=src/"raw"
 F=np.load(fp);fi=pd.Index(F["codes"]);fd=pd.Index(F["dates"]);profit=F["earnings"];revenue=F["revenue"]
 R=[]
 for j in range(1,len(ds)):
  dt=ds[j];req=ds[j-1]
  if not all((raw/f).exists() for f in [f"valuation_{dt}.csv",f"hs300_{req}.csv",f"zz500_{req}.csv"]):
   if a.partial:break
   raise ValueError(dt)
  v=pd.read_csv(raw/f"valuation_{dt}.csv",dtype={"code":str,"tradestatus":str,"adjustflag":str});assert v.code.is_unique and v.date.nunique()==1 and v.date.iloc[0]==dt
  for f,t,d in [(raw/f"valuation_{dt}.csv","valuation",dt),(raw/f"hs300_{req}.csv","hs300",req),(raw/f"zz500_{req}.csv","zz500",req)]:
   z=audit[(audit.type==t)&(audit.date==d)];assert len(z)==1 and sha(f)==z.sha256.iloc[0]
  v=v.set_index("code");T=fd.get_loc(dt);assert T>=12
  for nm,n in [("hs300",300),("zz500",500)]:
   m=pd.read_csv(raw/f"{nm}_{req}.csv",dtype=str);assert m.code.is_unique and m.updateDate.nunique()==1 and m.updateDate.iloc[0]<=req and req<dt
   count=len(m);req_ok=count==n and (pd.Timestamp(dt)-pd.Timestamp(req)).days<=45
   codes=m.code.to_numpy();code6=m.code.str[3:].to_numpy();assert len(set(code6))==len(code6);p0=v.reindex(codes)
   close=pd.to_numeric(p0.close,errors="coerce").to_numpy(float);pb=pd.to_numeric(p0.pbMRQ,errors="coerce").to_numpy(float);pe=pd.to_numeric(p0.peTTM,errors="coerce").to_numpy(float)
   good=(p0.tradestatus=="1").to_numpy()&(p0.adjustflag=="3").to_numpy()&np.isfinite(close)&(close>0)
   vv=good&np.isfinite(pb)&(pb>0)&np.isfinite(pe)&(pe!=0);valok=req_ok and vv.sum()>=.9*n
   ix=fi.get_indexer(code6);hit=ix>=0;safe=np.maximum(ix,0)
   e=profit[T,safe];ep=profit[T-12,safe];s=revenue[T,safe];sp=revenue[T-12,safe]
   gg=good&hit&np.isfinite(e)&np.isfinite(ep)&np.isfinite(s)&np.isfinite(sp);growthok=req_ok and gg.sum()>=.8*n
   row=dict(date=dt,index=nm,request=req,count=count,valuation_known=int(vv.sum()),valuation_coverage=vv.sum()/n,valid=valok,growth_known=int(gg.sum()),growth_coverage=gg.sum()/n,valid_growth=growthok)
   row["book_full"]=np.median(1/pb[vv]) if valok else np.nan;row["earn_full"]=np.median(1/pe[vv]) if valok else np.nan
   row["profit_improve"]=np.mean(e[gg]>ep[gg]) if growthok else np.nan;row["revenue_improve"]=np.mean(s[gg]>sp[gg]) if growthok else np.nan;row["both_improve"]=np.mean((e[gg]>ep[gg])&(s[gg]>sp[gg])) if growthok else np.nan;row["positive_profit"]=np.mean(e[gg]>0) if growthok else np.nan
   R.append(row)
 t=pd.DataFrame(R);assert len(t)>0
 if not a.partial:assert len(t)==168
 w=t.pivot(index="date",columns="index",values=["valid","valid_growth","book_full","earn_full","profit_improve","revenue_improve","both_improve","positive_profit"]);v=pd.DataFrame(index=w.index);v["valid"]=w["valid"].all(axis=1);v["valid_growth"]=w["valid_growth"].all(axis=1)
 for k in ("book_full","earn_full","profit_improve","revenue_improve","both_improve","positive_profit"):
  valid=v.valid if k in ("book_full","earn_full") else v.valid_growth
  v[k+"_gap"]=(pd.to_numeric(w[k]["zz500"],errors="coerce")-pd.to_numeric(w[k]["hs300"],errors="coerce")).where(valid)
 tag="_partial" if a.partial else ""
 t.to_csv(o/("source_audit"+tag+".csv"),index=False);v.to_csv(o/("relative_monthly"+tag+".csv"));proof=dict(months=len(v),both_valid_valuation90=int(v.valid.sum()),both_valid_growth80=int(v.valid_growth.sum()),coverage_median=t.groupby("index")[["valuation_coverage","growth_coverage"]].median().to_dict(),partial=a.partial,source_sha=sha(fp),historical_request_strict_prior=True,financial_announcement_strict_prior=True,historical_provider_not_original_vintage=True,all_historical_names=True,no_independent_old_stock_price_crosscheck=True)
 (o/("proof"+tag+".json")).write_text(json.dumps(proof,indent=2));print(proof)
if __name__=="__main__":main()
