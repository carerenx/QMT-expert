"""Study502: announcement-lagged earlier TDX TTM accounting panel, independent old period."""
from pathlib import Path
import argparse,hashlib,json,struct,zlib,sys,socket
import numpy as np,pandas as pd
def sha(b):return hashlib.sha256(b).hexdigest()
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();r=a.root;o=a.out
 source=r/"dot_v2_older_tdx_quarterly_finance_20270102";m=json.loads((source/"source_manifest.json").read_text());assert len(m["files"])==36
 f=o/"calendar2012.csv"
 if f.exists():cal12=pd.read_csv(f,dtype=str)
 else:
  sys.path.insert(0,str(r/"dot_baostock_status_20270102"/"lib"));socket.setdefaulttimeout(55);import baostock as bs
  lg=bs.login();assert lg.error_code=="0"
  try:
   rs=bs.query_trade_dates(start_date="2012-01-01",end_date="2012-12-31");rows=[]
   while rs.error_code=="0" and rs.next():rows.append(rs.get_row_data())
   assert rs.error_code=="0";cal12=pd.DataFrame(rows,columns=rs.fields);cal12.to_csv(f,index=False)
  finally:bs.logout()
 cal19=pd.read_csv(r/"dot_v2_older_index_valuation_history_20270102"/"calendar.csv",dtype=str)
 c=pd.concat([cal12,cal19]).drop_duplicates().sort_values("calendar_date");assert c.calendar_date.is_unique
 d=c[c.is_trading_day=="1"].calendar_date;dates=pd.DatetimeIndex(pd.to_datetime(d.groupby(d.str[:7]).max().tolist()));assert len(dates)==96
 fields=[40,238,271,299,308,314,319];R=[];audit=[]
 for fi in m["files"]:
  f=source/"raw"/fi["name"];b=f.read_bytes();assert len(b)==fi["size"] and sha(b)==fi["sha256"] and zlib.crc32(b)&0xffffffff==fi["crc"]
  ver,dt,n,item,sz,last=struct.unpack_from("<hIHIII",b);assert ver==1 and dt==int(f.stem[4:]) and sz%4==0 and sz//4>=max(fields)
  offsets=[];names=[]
  for i in range(n):
   name,flag,off=struct.unpack_from("<6scI",b,20+11*i);names.append(name.decode("ascii"));offsets.append(off)
  assert offsets==list(range(20+11*n,20+11*n+n*sz,sz)) and offsets[-1]+sz==len(b)
  w=np.frombuffer(b,dtype="<f4",count=n*(sz//4),offset=20+11*n).reshape(n,-1);x=pd.DataFrame(w[:,np.array(fields)-1],columns=["FN"+str(k) for k in fields]);x["code6"]=names;x["report"]=pd.Timestamp(str(dt))
  aa=x.FN314.to_numpy(float);good=np.isfinite(aa)&(aa>=110101)&(aa<=201231)&(abs(aa-np.round(aa))<.001);ann=pd.Series(pd.NaT,index=x.index,dtype="datetime64[ns]");ann.loc[good]=pd.to_datetime(pd.Series(aa[good].astype(int)+20000000,index=x.index[good]).astype(str),format="%Y%m%d",errors="coerce");x["announce"]=ann
  du=x.code6.duplicated(keep=False);valid=(x.announce>=x.report)&(x.announce<=pd.Timestamp("2020-12-31"))&(x.FN40>0)&(x.FN238>0)&~du
  R.append(x[valid]);audit.append(dict(file=f.name,rows=n,valid=int(valid.sum()),ambiguous=int(du.sum()),announce_invalid=int((~((x.announce>=x.report)&(x.announce<=pd.Timestamp("2020-12-31")))).sum()),sha256=fi["sha256"]))
 P=pd.concat(R,ignore_index=True);assert not P.duplicated(["code6","report"]).any()
 codes=sorted(P.code6.unique());ci={c:i for i,c in enumerate(codes)};S=(len(dates),len(codes));Z={k:np.full(S,np.nan) for k in ["earnings","revenue","book","shares"]};rep=np.full(S,"",dtype="U10");ann=np.full(S,"",dtype="U10")
 for c,W in P.groupby("code6"):
  k=ci[c]
  for row in W.sort_values("report").itertuples():
   start=dates.searchsorted(row.announce,side="right");end=dates.searchsorted(row.report+pd.Timedelta(days=200),side="right")
   if end<=start:continue
   for key,val in [("earnings",row.FN308*1e4),("revenue",row.FN319*1e4),("book",row.FN271-row.FN299),("shares",row.FN238)]:Z[key][start:end,k]=val
   rep[start:end,k]=str(row.report.date());ann[start:end,k]=str(row.announce.date())
 ds=dates.strftime("%Y-%m-%d").to_numpy(dtype="U10");assert (ann[ann!=""]<np.broadcast_to(ds[:,None],S)[ann!=""]).all()
 np.savez_compressed(o/"financial_asof_monthly.npz",codes=np.array(codes,dtype="U6"),dates=ds,report=rep,announce=ann,**Z)
 pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False)
 proof=dict(raw_files=len(audit),valid_reports=len(P),codes=len(codes),dates=len(ds),known_earnings=int(np.isfinite(Z["earnings"]).sum()),known_revenue=int(np.isfinite(Z["revenue"]).sum()),strict_announcement_before_month_end=True,archive_revision_risk=True,raw_source_manifest_sha=sha((source/"source_manifest.json").read_bytes()),matrix_sha=sha((o/"financial_asof_monthly.npz").read_bytes()))
 (o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof,flush=True)
if __name__=="__main__":main()
