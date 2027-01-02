"""Actual 2026 defensive ETF quality and independent source audit."""
from pathlib import Path
import argparse,json,hashlib
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]
COL=["open","high","low","close","volume","amount"]
CODES=["511010","511260","518880","159934"]
def daily(r,c):
 raw=json.loads((r/"dot_cross_asset_20270102"/(c+"_daily.json")).read_text());d=pd.DataFrame([[v[0],*map(float,v[1:6]),float(v[8])*1e4] for v in raw],columns=["date","open","close","high","low","volume","amount"]).set_index("date");d.volume*=100;return d

def quality(b,d):
 if b is None or b.shape!=(48,6):return dict(regular=False,strict=False,close_error=np.nan,ohlc_error=np.nan,volume_rel=np.nan,amount_rel=np.nan,invalid_bars=48)
 finite=bool(np.isfinite(b).all() and (b[:,:4]>0).all() and (b[:,4:]>=0).all() and (b[:,1]+1e-8>=np.maximum(b[:,0],b[:,3])).all() and (b[:,2]-1e-8<=np.minimum(b[:,0],b[:,3])).all())
 p=np.array([b[0,0],b[:,1].max(),b[:,2].min(),b[-1,3]]);err=abs(p-d[["open","high","low","close"]].to_numpy(float));v=abs(b[:,4].sum()/d.volume-1);a=abs(b[:,5].sum()/d.amount-1)
 good=finite and err[-1]<=.0011 and v<=.01 and a<=.01
 nz=b[:,4]>0;avg=np.divide(b[:,5],b[:,4],out=np.full(48,np.nan),where=nz);valid=nz&(avg>=b[:,2]-.002)&(avg<=b[:,1]+.002)
 return dict(regular=bool(good),strict=bool(good and err.max()<=.0011),close_error=err[-1],ohlc_error=err.max(),volume_rel=v,amount_rel=a,invalid_bars=int((~valid).sum()))

def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 M=json.loads((o/"source_manifest.json").read_text());O=r/"dot_ths_cross_asset_minute_20270102";H={x["code"]:x for x in json.loads((O/"source_manifest.json").read_text())}
 D=list(daily(r,"511010").loc["2026-01-01":].index);N=len(D);A=np.full((N,4,48,6),np.nan);reg=np.zeros((N,4),bool);strict=reg.copy();rows=[];over=[]
 for k,c in enumerate(CODES):
    bs=[]
    for x in M:
      if x["code"][3:]!=c or not x["rows"]:continue
      f=o/"raw"/x["file"];assert hashlib.sha256(f.read_bytes()).hexdigest()==x["sha"]
      q=pd.read_csv(f,dtype={"time":str,"code":str});assert len(q)==x["rows"];bs.append(q)
    b=pd.concat(bs).sort_values(["date","time"]);assert not b.duplicated(["date","time"]).any()
    b["tick"]=b.time.str[8:10].astype(int)*60+b.time.str[10:12].astype(int);B={d:g[COL].to_numpy(float) for d,g in b.groupby("date") if np.array_equal(g.tick.to_numpy(),GRID)}
    f=O/"raw"/(c+".json");raw=f.read_bytes();assert hashlib.sha256(raw).hexdigest()==H[c]["sha256"];j=json.loads(raw);v=j["data"]["quote_data"][0]["value"];t=pd.DataFrame(v,columns=["time"]+COL);t["time"]=pd.to_datetime(t.time,unit="ms",utc=True).dt.tz_convert("Asia/Shanghai").dt.tz_localize(None);t["date"]=t.time.dt.strftime("%Y-%m-%d");t["min"]=t.time.dt.hour*60+t.time.dt.minute
    T={}
    for dt,g in t.groupby("date"):
      assert np.array_equal(g["min"].to_numpy(),np.r_[570:691,781:901]);g=g.copy();mi=g["min"];g["tick"]=np.where(mi<=690,np.maximum(575,570+((mi-570+4)//5)*5),780+((mi-780+4)//5)*5);z=g.groupby("tick").agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("amount","sum"));assert np.array_equal(z.index.to_numpy(),GRID);T[dt]=z.to_numpy(float)
    d=daily(r,c);assert d.loc[D].notna().all().all()
    for i,dt in enumerate(D):
      p=B.get(dt);q=T.get(dt);x=quality(p,d.loc[dt]);y=quality(q,d.loc[dt])
      if p is not None and q is not None:
        er=abs(p[:,:4]-q[:,:4]);over.append(dict(code=c,date=dt,close_match=int((er[:,3]<=.0011).sum()),ohlc_match=int((er.max(1)<=.0011).sum()),max_price_diff=er.max(),volume_match=int((abs(p[:,4]-q[:,4])<=1).sum()),regular_bs=x["regular"],regular_ths=y["regular"]))
      # Preregister fixed source preference, no return comparisons.
      if x["strict"]:src="baostock5m";z=p;w=x
      elif y["strict"]:src="ths1m";z=q;w=y
      elif x["regular"]:src="baostock5m";z=p;w=x
      elif y["regular"]:src="ths1m";z=q;w=y
      else:src="unverified";z=None;w=quality(None,d.loc[dt])
      if z is not None:A[i,k]=z;reg[i,k]=w["regular"];strict[i,k]=w["strict"]
      rows.append(dict(code=c,date=dt,source=src,**w,bs_regular=x["regular"],bs_strict=x["strict"],ths_regular=y["regular"],ths_strict=y["strict"]))
 Q=pd.DataFrame(rows);V=pd.DataFrame(over);Q.to_csv(o/"daily_audit.csv",index=False);V.to_csv(o/"overlap.csv",index=False);np.savez_compressed(o/"defensive_actual_matrices.npz",dates=np.array(D),codes=np.array(CODES),bars=A,regular=reg,strict=strict)
 G=Q.groupby("code").agg(days=("date","size"),regular=("regular","sum"),strict=("strict","sum"),bs_regular=("bs_regular","sum"),bs_strict=("bs_strict","sum"),ths_regular=("ths_regular","sum"),ths_strict=("ths_strict","sum"),invalid_bars=("invalid_bars","sum")).reset_index();G.to_csv(o/"coverage_summary.csv",index=False)
 Z=dict(dates=N,all_four_regular=int(reg.all(1).sum()),all_four_strict=int(strict.all(1).sum()),source_sha=hashlib.sha256((o/"source_manifest.json").read_bytes()).hexdigest(),matrix_sha=hashlib.sha256((o/"defensive_actual_matrices.npz").read_bytes()).hexdigest(),overlap_days=len(V),overlap_close_match=int(V.close_match.sum()),overlap_ohlc_match=int(V.ohlc_match.sum()))
 (o/"proof.json").write_text(json.dumps(Z,indent=2));print(G.to_string(index=False));print(Z);print(Q[~Q.regular].to_string(index=False))
if __name__=="__main__":main()
