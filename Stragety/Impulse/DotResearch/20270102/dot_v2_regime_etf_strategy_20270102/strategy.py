"""Offline ETF regime strategy v1, no broker API. Python 3.10+, pandas/numpy/pyarrow.
Usage: python strategy.py --research-root PATH/output/impulse --out PATH --self-test
Inputs: verified pre-existing ETF minute bars, independent daily quotes, corporate actions.
"""
from pathlib import Path
import argparse, json, math, sys, hashlib
import numpy as np
import pandas as pd

CODES = ("510050","510300","510500")
BASE = "510300"
GRID = np.r_[575:691:5,785:901:5]
POLICIES = ("state","trend_only","state_base","passive300","passive500","cash")
def fees(gross, impact):
    return max(5., gross*.0003)+gross*impact

def signals(adj):
    """Decisions at close; index t is never executable until t+1."""
    log = np.log(adj)
    ret60 = log.diff(60)
    ret5 = log.diff(5)
    vol = log.diff().rolling(20).std()
    # Threshold frozen by past observations only, not a full-period quantile.
    high = vol[BASE] > vol[BASE].rolling(252, min_periods=252).median().shift(1)
    breadth = (ret60 > 0).sum(axis=1)
    trend = ret60[BASE] > 0
    label = pd.Series("range",index=adj.index)
    label.loc[trend & (breadth >= 2) & ~high] = "broad_up"
    label.loc[trend & (breadth >= 2) & high] = "volatile_up"
    label.loc[~trend & high] = "stress"
    label.loc[~trend & ~high] = "weak"
    label.loc[~trend & high & (ret5[BASE] > 0) & (ret5 > 0).sum(axis=1).ge(2)] = "repair"
    valid = vol[BASE].rolling(252,min_periods=252).median().shift(1).notna() & ret60.notna().all(axis=1)
    label.loc[~valid] = "warmup"
    best = pd.Series("",index=adj.index); best.loc[valid] = ret60.loc[valid].idxmax(axis=1)
    out = pd.DataFrame({"state":label,"best":best,"trend":trend,"valid":valid,"breadth":breadth,"high_vol":high},index=adj.index)
    out["state_target"] = np.where(label.eq("broad_up"),best,np.where(label.isin(["volatile_up","repair"]),BASE,""))
    out["trend_target"] = np.where(trend,BASE,"")
    out["base_target"] = np.where(label.isin(["broad_up","volatile_up","repair"]),BASE,"")
    return out

def load(root):
    sys.path.insert(0,str(root/"lib"))
    import pyarrow.parquet as pq
    src=root/"dot_etf_expansion_20270102"; late=root/"dot_etf_new_time_20270102"
    bars=root/"dot_baostock_5m_etf_full_20270102"
    ac=pd.read_csv(src/"actions_effective.csv",dtype={"code":str})
    ap=pd.read_csv(src/"actions_parsed.csv",dtype={"code":str})
    dailies={}; mats={}; actions={}; quality={}; audit=[]
    for c in CODES:
        p=src/(c+".parquet")
        v=pq.ParquetFile(p).read(columns=["timestamp","open","high","low","close","volume","turnover"]).to_pandas()
        v=v[(v.timestamp>="2020-01-01")&(v.timestamp<"2026-08-07")].copy()
        v["date"]=v.timestamp.dt.strftime("%Y-%m-%d")
        m=v.timestamp.dt.hour*60+v.timestamp.dt.minute
        v["tick"]=np.where(m<=690,np.maximum(575,570+((m-570+4)//5)*5),780+((m-780+4)//5)*5)
        old=v.groupby(["date","tick"]).agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("turnover","sum")).reset_index()
        t=pd.read_csv(bars/("sh."+c+"_local.csv"),dtype={"time":str})
        t=t[t.date>="2026-08-07"].copy()
        t["tick"]=t.time.str[8:10].astype(int)*60+t.time.str[10:12].astype(int)
        q=pd.concat([old,t[old.columns]]).sort_values(["date","tick"])
        assert q.groupby("date").size().eq(48).all()
        assert np.array_equal(q.tick.to_numpy().reshape(-1,48),np.tile(GRID,(len(q)//48,1)))
        z=q[["open","high","low","close","volume","amount"]].to_numpy(float).reshape(-1,48,6)
        daily=old.groupby("date").agg(open=("open","first"),high=("high","max"),low=("low","min"),close=("close","last"),volume=("volume","sum"),amount=("amount","sum"))
        s=(late/(c+"_tx.json")).read_text(encoding="utf8")
        j=json.loads(s[s.index("{"):].rstrip(";\r\n "))["data"]["sh"+c]["day"]
        independent=pd.DataFrame([[r[0],*map(float,r[1:6]),float(r[8])*1e4] for r in j],columns=["date","open","close","high","low","vol_lot","amount"]).set_index("date")
        overlap=daily.join(independent,lsuffix="_old",rsuffix="_new",how="inner")
        assert (abs(overlap.close_old-overlap.close_new)<=.0011).mean()>=.995
        ext=independent.loc[independent.index>daily.index[-1]].copy()
        ext["volume"]=ext.vol_lot*100
        daily=pd.concat([daily,ext[daily.columns]])
        assert daily.index.tolist()==q.date.drop_duplicates().tolist()
        a={}
        for r in ac[ac.code==c].itertuples():
            pay=ap[(ap.code==c)&(ap.date==r.reported)]
            assert len(pay)==1
            a[str(r.effective)]=(float(r.cash),float(r.split),str(pay.iloc[0].payment))
        for r in ap[(ap.code==c)&(ap.date>"2026-08-20")&(ap.date<="2026-12-31")].itertuples():
            assert r.split==1
            a[str(r.date)]=(float(r.cash),1.,str(r.payment))
        close=daily.close.to_numpy()
        cash=np.array([a.get(dt,(0.,1.,""))[0] for dt in daily.index])
        split=np.array([a.get(dt,(0.,1.,""))[1] for dt in daily.index])
        reference=(np.r_[close[0],close[:-1]]-cash)/split
        assert (reference>0).all()
        daily["adj"]=np.cumprod(close/reference)
        close_err=abs(z[:,-1,3]-close)
        hl_err=np.maximum(abs(z[:,:,1].max(1)-daily.high.to_numpy()),abs(z[:,:,2].min(1)-daily.low.to_numpy()))
        volume_err=abs(z[:,:,4].sum(1)/daily.volume.to_numpy()-1)
        amount_err=abs(z[:,:,5].sum(1)/daily.amount.to_numpy()-1)
        regular=(close_err<=.0011)&(volume_err<=.01)&(amount_err<=.01)
        strict=regular&(hl_err<=.0011)
        quality[c]=strict
        audit.append(dict(code=c,days=len(daily),regular=int(regular.sum()),strict=int(strict.sum()),new_days=len(ext),independent_close_match=float((abs(overlap.close_old-overlap.close_new)<=.0011).mean()),minute_sha256=hashlib.sha256(p.read_bytes()).hexdigest()))
        dailies[c]=daily;mats[c]=z;actions[c]=a
    assert all(dailies[c].index.equals(dailies[BASE].index) for c in CODES)
    close=pd.DataFrame({c:dailies[c].close for c in CODES})
    adj=pd.DataFrame({c:dailies[c].adj for c in CODES})
    return close,adj,mats,actions,quality,audit

def simulate(close, sig, mats, actions, quality, capital, policy, pressure=False, step=5):
    """One long-only ETF, cash or one fund; no same-day sales of new purchases.
    Signals use prior close. Full-day strict source guard is an ex-post data
    quality quarantine, not a trade signal. Buys at bar high/sells at low,
    max 1% of previous and current bar volume, half under pressure.
    """
    flow=.005 if pressure else .01
    impact=.0015 if pressure else .0005
    dates=close.index.tolist()
    start=int(np.flatnonzero(sig.valid.to_numpy())[0])+1
    cash=float(capital);qty=0;pos="";target="";due={};rows=[];orders=[];last=capital
    for i in range(start,len(dates)):
        dt=dates[i]; s=sig.iloc[i-1]
        if pos and dt in actions[pos]:
            div,split,pay=actions[pos][dt]
            if div: due[pay]=due.get(pay,0.)+qty*div
            if split!=1: qty=math.ceil(qty*split-1e-8)
        for pay in list(due):
            if pay<=dt: cash+=due.pop(pay)
        if (i-start)%step==0:
            target={"state":s.state_target,"trend_only":s.trend_target,"state_base":s.base_target,"passive300":BASE,"passive500":"510500","cash":""}[policy]
        opening_pos=pos;opening_qty=qty
        buy_started=False
        for k in range(1,8):
            if pos and pos!=target:
                c=pos; side=-1
            elif target and (not pos or (pos==target and buy_started)):
                c=target;side=1
            else:break
            if not quality[c][i]:continue
            prev,bar=mats[c][i,k-1:k+1]
            if min(prev[4],bar[4])<=0 or not bar[2]-.002<=bar[5]/bar[4]<=bar[1]+.002:continue
            capacity=int(min(prev[4],bar[4])*flow)
            if side<0:
                assert pos==opening_pos
                n=min(qty,opening_qty,capacity)
                if n<qty:n=n//100*100
                px=round(float(bar[2]),3)
            else:
                px=round(float(bar[1]),3)
                n=min(int(cash/(px*100))*100,capacity//100*100)
                while n>0 and n*px+fees(n*px,impact)>cash+1e-8:n-=100
            if n<=0:continue
            gross=n*px;fee=fees(gross,impact)
            if side<0:
                qty-=n;opening_qty-=n;cash+=gross-fee
                if qty==0:pos=""
            else:
                qty+=n;pos=c;cash-=gross+fee;buy_started=True
            orders.append(dict(date=dt,signal_date=dates[i-1],code=c,side=side,qty=n,price=px,fee=fee,cash=cash,minute=int(GRID[k]),capacity=capacity))
            assert cash>=-1e-6 and qty>=0 and n<=capacity
        nav=cash+sum(due.values())+(float(close.iloc[i][pos])*qty if pos else 0.)
        assert nav>0 and ((not pos)==(qty==0))
        rows.append(dict(date=dt,signal_date=dates[i-1],state=s.state,target=target,pos=pos,qty=qty,cash=cash,receivable=sum(due.values()),nav=nav,ret=nav/last-1))
        last=nav
    return pd.DataFrame(rows),pd.DataFrame(orders)

def self_test():
    rng=np.random.default_rng(24)
    dates=pd.date_range("2020-01-01",periods=450).strftime("%Y-%m-%d")
    adj=pd.DataFrame(np.exp(np.cumsum(rng.normal(.0003,.013,(450,3)),axis=0)),index=dates,columns=CODES)
    full=signals(adj)
    # Prefix invariance ensures future observations never change past signals.
    pd.testing.assert_frame_equal(full.iloc[:350],signals(adj.iloc[:350]))
    mutated=adj.copy();mutated.iloc[350:]*=20
    pd.testing.assert_frame_equal(full.iloc[:350],signals(mutated).iloc[:350])
    assert full.iloc[:272].state.eq("warmup").all()
    # Synthetic execution sanity: cash control, round lots, buy before sell, no future date.
    bar=np.array([2.,2.01,1.99,2.,1e7,2e7])
    m={c:np.tile(bar,(450,48,1)) for c in CODES}
    p=pd.DataFrame(2.,index=dates,columns=CODES)
    q={c:np.ones(450,dtype=bool) for c in CODES}
    r,o=simulate(p,full,m,{c:{} for c in CODES},q,20000,"state",True)
    assert (r.cash>=-1e-6).all() and (r.signal_date<r.date).all()
    if len(o):
        assert (o[o.side==1].qty%100==0).all()
        for _,day in o.groupby("date"):
            assert not (day.side.diff()==-2).any()
    cash,oo=simulate(p,full,m,{c:{} for c in CODES},q,20000,"cash")
    assert cash.nav.eq(20000).all() and oo.empty
    print("SELF_TEST passed",flush=True)

def stats(x):
    v=np.r_[1.,np.cumprod(1+x.ret.to_numpy())]
    return dict(days=len(x),annual=v[-1]**(252/len(x))-1,net=v[-1]-1,dd=float((v/np.maximum.accumulate(v)-1).min()),cash_ratio=float((x.cash/x.nav).mean()))

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--research-root",type=Path)
    parser.add_argument("--out",type=Path)
    parser.add_argument("--self-test",action="store_true")
    args=parser.parse_args()
    if args.self_test:self_test()
    if args.research_root is None:return
    assert args.out is not None
    args.out.mkdir(parents=True,exist_ok=True)
    close,adj,mats,actions,quality,audit=load(args.research_root)
    sig=signals(adj)
    sig.to_csv(args.out/"signals.csv")
    pd.DataFrame(audit).to_csv(args.out/"source_audit.csv",index=False)
    rows=[];orders=[];summary=[];paths={}
    for cap in (20000,30000,50000):
        for pressure in (False,True):
            for policy in POLICIES:
                r,o=simulate(close,sig,mats,actions,quality,cap,policy,pressure)
                key=dict(capital=cap,pressure=pressure,policy=policy)
                for k,v in key.items():r[k]=v;o[k]=v
                rows.append(r);orders.append(o);paths[(cap,pressure,policy)]=r.set_index("date").ret
                for period,part in (("all",r),("pre2024",r[r.date<"2024-01-01"]),("2024_to_aug2026",r[(r.date>="2024-01-01")&(r.date<"2026-08-07")]),("late2026",r[r.date>="2026-08-07"])):
                    if len(part):summary.append(dict(**key,period=period,**stats(part)))
    s=pd.DataFrame(summary);s.to_csv(args.out/"summary.csv",index=False)
    pd.concat(rows).to_csv(args.out/"daily.csv",index=False)
    pd.concat(orders).to_csv(args.out/"orders.csv",index=False)
    results=[]
    for cap in (20000,30000,50000):
        for pressure in (False,True):
            for control in ("trend_only","state_base","passive300"):
                z=np.log1p(paths[(cap,pressure,"state")])-np.log1p(paths[(cap,pressure,control)])
                for period,part in (("all",z),("2024+",z[z.index>="2024-01-01"]),("late2026",z[z.index>="2026-08-07"])):
                    mo=part.groupby(part.index.str[:7]).sum().to_numpy();n=len(mo)
                    if n<3:continue
                    rng=np.random.default_rng(20270102)
                    ix=((rng.integers(0,n,size=(5000,math.ceil(n/3)))[:,:,None]+np.arange(3))%n).reshape(5000,-1)[:,:n]
                    bs=mo[ix].sum(1)
                    results.append(dict(capital=cap,pressure=pressure,control=control,period=period,months=n,log_alpha=float(mo.sum()),trim_best3=float(np.sort(mo)[:-3].sum()),lo=float(np.quantile(bs,.025)),hi=float(np.quantile(bs,.975))))
    pd.DataFrame(results).to_csv(args.out/"paired.csv",index=False)
    print(s[(s.capital==50000)&s.pressure].round(4).to_string(index=False),flush=True)
if __name__=="__main__":
    main()


