"""Study549: official options expiry OI concentration state, no signed dealer exposure."""
from pathlib import Path
import argparse,hashlib,json,io
import pandas as pd,numpy as np
PROD={"IO":"000300","HO":"000016","MO":"000852"}
def expiry(yy):
 y=2000+int(yy[:2]);m=int(yy[2:]);t=pd.Timestamp(y,m,1)
 return t+pd.Timedelta(days=(4-t.weekday())%7+14)
def source(r):
 root=r/"dot_cffex_daily_market_20270102";man=json.loads((root/"source_manifest.json").read_text());assert len(man)==1697
 S=pd.read_csv(r/"dot_cffex_spot_index_source_20270102"/"spot_daily.csv",dtype={"index":str})
 idx={p:S[S["index"]==c].set_index("date").close.sort_index() for p,c in PROD.items()};assert all(len(x)==1697 for x in idx.values())
 # Same study167 total-date quarantine. Do not impute contract-level open interest.
 quarantine={"2020-03-31","2022-12-20"};rows=[];count=0;bad=0
 for a in sorted(man,key=lambda x:x["date"]):
  rawday=a["date"];dt=pd.Timestamp(rawday);day=str(dt.date());b=(root/"raw"/(rawday+".csv")).read_bytes();assert hashlib.sha256(b).hexdigest()==a["sha256"]
  q=pd.read_csv(io.StringIO(b.decode("gb18030")),dtype=str);assert len(q)==a["rows"];q.columns=["contract","open","high","low","volume","amount","oi","oi_change","close","settle","pre_settle","chg1","chg2","delta"]
  q.contract=q.contract.str.strip();q=q[q.contract.str.match(r"^(IO|HO|MO)\d{4}-[CP]-\d+$",na=False)].copy()
  q[["product","month","side","strike"]]=q.contract.str.extract(r"^(IO|HO|MO)(\d{4})-([CP])-(\d+)$")
  q["strike"]=q.strike.astype(float);q["oi"]=pd.to_numeric(q.oi,errors="coerce");assert not q.contract.duplicated().any()
  count+=len(q);bad+=int((~np.isfinite(q.oi)|(q.oi<0)).sum())
  for prod,w in q.groupby("product"):
   month=dt.strftime("%y%m");nom=expiry(month);days=(nom-dt).days
   # Nominal third Friday anchor, not a claim that a holiday-adjusted expiry was known from hindsight.
   if not 3<=days<=7:continue
   W=w[w.month==month];spot=float(idx[prod].loc[day]);valid=(day not in quarantine and len(W)>=10 and np.isfinite(W.oi).all() and (W.oi>=0).all() and W.oi.sum()>0 and {"C","P"}<=set(W.side))
   row=dict(date=day,product=prod,month=month,nominal_expiry=str(nom.date()),days_to_nominal=days,contracts=len(W),valid=valid)
   if valid:
    near=np.abs(W.strike/spot-1)<=.02;row.update(near_oi=float(W.loc[near,"oi"].sum()),total_oi=float(W.oi.sum()),share=float(W.loc[near,"oi"].sum()/W.oi.sum()),strike_count=int(W.strike.nunique()),call_near=float(W.loc[near&(W.side=="C"),"oi"].sum()),put_near=float(W.loc[near&(W.side=="P"),"oi"].sum()))
   rows.append(row)
 return pd.DataFrame(rows),idx,count,bad
def events(D,idx):
 E=[];Q=[]
 for prod,g in D.groupby("product"):
  # First observed session in nominal 3–7 calendar day window, no search forward based on outcomes.
  g=g.sort_values("date").drop_duplicates("month",keep="first").copy()
  x=idx[prod];lr=np.log(x).diff();ew=np.sqrt(lr.pow(2).ewm(alpha=.06,adjust=False,min_periods=60).mean()*244);r20=lr.rolling(20).sum()
  g["history"]=g.share.where(g.valid).shift(1).rolling(12,min_periods=8).median();g["high"]=(g.share>g.history)&g.valid&g.history.notna()
  g["known"]=g.valid&g.history.notna();g["previous_high"]=g.high.shift(1);g["previous_known"]=g.known.shift(1,fill_value=False)
  for a in g.itertuples():
   if not a.known:continue
   i=x.index.get_loc(a.date)
   if i+3>=len(x) or not np.isfinite(ew.iloc[i]):continue
   v=lr.iloc[i+1:i+4].to_numpy();real=float(np.sqrt(np.mean(v**2)*244));cum=float(np.expm1(v.sum()))
   if real<=0:continue
   E.append(dict(product=prod,date=a.date,month=a.month,share=a.share,median=a.history,high=bool(a.high),previous_high=bool(a.previous_high),previous_known=bool(a.previous_known),days_to_nominal=a.days_to_nominal,prior_ewma=float(ew.iloc[i]),prior20_ret=float(r20.iloc[i]),realized3=real,relative_risk=real/float(ew.iloc[i]),forward_return=cum,abs_return=abs(cum),maturity=x.index[i+3]))
 return pd.DataFrame(E)
def summary(E):
 out=[]
 for prod,g in E.groupby("product"):
  for win,d in [("all",g),("early",g[g.date<"2024-01-01"]),("late",g[g.date>="2024-01-01"])]:
   for state,c in [("high",d[d.high]),("low",d[~d.high])]:
    if not len(c):continue
    out.append(dict(product=prod,window=win,state=state,n=len(c),median_share=c.share.median(),median_risk=c.relative_risk.median(),mean_abs=c.abs_return.mean(),median_prior_vol=c.prior_ewma.median(),mean_return=c.forward_return.mean()))
 return pd.DataFrame(out)
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",type=Path,required=True);p.add_argument("--out",type=Path,required=True);a=p.parse_args();D,idx,c,b=source(a.root);E=events(D,idx);S=summary(E)
 assert c==892306 and E.date.is_unique==False # across three overlapping product dates; do not pool as independent.
 # Prefix: deleting future candidate rows cannot change the causal earlier event state.
 cut="2024-01-01";E2=events(D[D.date<cut],idx);pd.testing.assert_frame_equal(E[E.date<cut].reset_index(drop=True),E2.reset_index(drop=True))
 D.to_csv(a.out/"source_local.csv",index=False);E.to_csv(a.out/"events_local.csv",index=False);S.to_csv(a.out/"summary.csv",index=False)
 proof=dict(option_contract_rows=c,invalid_oi_rows=b,candidate_dates=len(D),valid_rows=int(D.valid.sum()),evaluated_events=len(E),products=3,prefix=True,source_quarantine=True,nominal_expiry_not_holiday_adjusted=True,not_signed_gamma=True)
 (a.out/"proof.json").write_text(json.dumps(proof,indent=2));print(proof);print(S.round(5).to_string(index=False))
if __name__=="__main__":main()
