"""Point-in-time broad impulse signal and selection kernel; offline only.
Not a validated replacement for the user's existing strategy. No broker/order calls.
Historical dynamic selection reproduces fixed prior-month member snapshots.
"""
from pathlib import Path
import argparse,json,math,hashlib
from decimal import Decimal
import numpy as np,pandas as pd
GRID=np.r_[575:691:5,785:901:5]

def impulse_mode(etf_10am_adjusted,prior_adjusted_closes):
    """Strict trigger thresholds; prior closes exclude signal date."""
    if len(prior_adjusted_closes)<10:return None
    if etf_10am_adjusted<=0:return None
    p=Decimal(str(etf_10am_adjusted)); low=Decimal(str(prior_adjusted_closes[-10])); high=Decimal(str(prior_adjusted_closes[-3]))
    if low<=0 or high<=0:return None
    if p*25<low*24:return "dip"
    if p*40>high*41:return "jump"
    return None

def rank(mode,codes,close20,ref20,trade20,amount20,current_ref,current_st,prior_members):
    """All 20 return inputs prior to signal date; membership prior session.
    Current ref and ST are known before open, not current close.
    """
    if mode not in ("dip","jump"):raise ValueError(mode)
    q=np.asarray(close20);r=np.asarray(ref20);t=np.asarray(trade20);a=np.asarray(amount20)
    assert q.shape==r.shape==t.shape==a.shape and q.shape[0]==20
    with np.errstate(invalid="ignore",divide="ignore"):
      valid=np.isfinite(q)&np.isfinite(r)&(q>0)&(r>0)&((t==1)|((t==0)&(abs(q/r-1)<1e-7)))
      returns=np.log(q.astype(float)/r.astype(float))
      scores=np.std(returns,axis=0,ddof=1) if mode=="dip" else returns[:10].sum(0)
    board=np.array([c.startswith(("sh.60","sz.00")) for c in codes])
    med=np.full(q.shape[1],np.nan);finite=np.isfinite(a).all(0);med[finite]=np.median(a[:,finite],axis=0)
    ok=valid.all(0)&board&finite&(med>=1e8)&(current_st==0)&np.isfinite(current_ref)&(current_ref>0)&prior_members&np.isfinite(scores)
    ix=sorted(np.flatnonzero(ok),key=lambda i:(-scores[i],codes[i]))
    return [dict(rank=n+1,code=codes[i],score=float(scores[i]),ref=float(current_ref[i]),prior20_amount=float(med[i])) for n,i in enumerate(ix)]

def quote_eligibility(q,ref):
    """Use only first six actual completed bars (through 10am)."""
    if q is None or len(q)<6:return False,"missing",np.nan,np.nan
    r=q.iloc[:6]
    clock=r.time.str[8:10].astype(int)*60+r.time.str[10:12].astype(int)
    if not np.array_equal(clock,GRID[:6]):return False,"bad_signal_grid",np.nan,np.nan
    p=float(r.close.iloc[-1]);v=float(r.volume.iloc[-1])
    if v<=0:return False,"no5mvolume",p,v
    if not 3<p<90 or abs(p/ref-1)>=.093:return False,"price_ineligible",p,v
    return True,"eligible",p,v

def select(ranked,quote_provider,n=5):
    picks=[];observed=[]
    for x in ranked:
        q=quote_provider(x["code"])
        valid,reason,p,v=quote_eligibility(q,x["ref"])
        observed.append(dict(**x,valid=valid,reason=reason,price=p,volume=v))
        if valid:picks.append(x["code"])
        if len(picks)==n:break
    return picks,observed

def state_pool(mode,b5,b20):
    if mode=="dip":return "hs300" if b5[0]<=b5[1] else "zz500"
    if mode=="jump":return "hs300" if b20[0]>=b20[1] else "zz500"
    raise ValueError(mode)

def allocation(mode,cash,prices,commission=.0003,min_fee=5.,impact=.0005,seats=5):
    """Raw order-size plan based on fixed target seats, no redistribution.
    Research approximation only; actual fill requires volume, price limits and T+1.
    """
    budget=cash*(.5 if mode=="dip" else 1.)/seats
    out=[]
    for p in prices:
        n=math.floor(budget/(100*p))*100
        while n>0 and n*p+max(min_fee,n*p*commission)+n*p*impact>budget:n-=100
        out.append(n)
    return out

def self_test():
    assert impulse_mode(95,[100]*10)=="dip"
    assert impulse_mode(104,[100]*10)=="jump"
    assert impulse_mode(96,[100]*10) is None
    assert impulse_mode(102.5,[100]*10) is None
    assert allocation("dip",20000,[30,10])[0]==0
    q=pd.DataFrame(dict(time=[f"20270102{h:02d}{mi:02d}00000" for h,mi in [(9,35),(9,40),(9,45),(9,50),(9,55),(10,0),(10,5)]],close=[10]*7,volume=[1000]*7))
    x=quote_eligibility(q,10);q.loc[6,"close"]=100
    assert quote_eligibility(q,10)==x
    print("SELF_TEST passed",flush=True)

def reproduce(root,out):
    A=np.load(root/"dot_full_daily_actual_market_20270102"/"official_daily_safe.npz")
    M=np.load(root/"dot_actual_index_constituent_audit_20270102"/"membership_safe.npz")
    D=A["dates"].tolist();C=A["codes"].tolist();assert M["dates"].tolist()==D and M["codes"].tolist()==C
    membership=M["membership"];req=M["request"];di={d:j for j,d in enumerate(D)}
    close=A["close"];ref=A["preclose"];trade=A["trade"];st=A["st"];amount=A["amount"]
    input_dir=root/"dot_historical_constituent_target_freeze_20270102";raw_dir=root/"dot_historical_constituent_true_5m_source_20270102"/"raw"
    events=pd.read_csv(input_dir/"events.csv");frozen=pd.read_csv(input_dir/"frozen_targets.csv",dtype={"picks":str});observed=pd.read_csv(input_dir/"observed_rank.csv",dtype={"code":str});old_rank=pd.read_csv(input_dir/"ranks_before_quote.csv",dtype={"code":str})
    manifest=json.loads((input_dir/"signal_only_manifest.json").read_text());known={(x["symbol"],x["start"]):x for x in manifest};out.mkdir(parents=True,exist_ok=True);out_rows=[];rank_count=0;obs_count=0
    for z in events.itertuples():
        j=di[z.date];assert state_pool(z.mode,[z.b5_300,z.b5_500],[z.b20_300,z.b20_500])==z.state_pool
        for g,k in (("hs300",1),("zz500",2)):
            r=rank(z.mode,C,close[j-20:j],ref[j-20:j],trade[j-20:j],amount[j-20:j],ref[j],st[j],membership[j-1,:,k])
            prev=old_rank[(old_rank.date==z.date)&(old_rank.group==g)].sort_values("rank")
            assert [x["code"] for x in r]==prev.symbol.tolist()
            assert np.allclose([x["score"] for x in r],prev.score,rtol=1e-9,atol=1e-12)
            rank_count+=len(r)
            def quotes(c):
                x=known[(c,z.date)];f=raw_dir/x["file"];assert hashlib.sha256(f.read_bytes()).hexdigest()==x["sha"]
                return pd.read_csv(f,dtype={"code":str,"time":str})
            pick,obs=select(r,quotes)
            old=observed[(observed.date==z.date)&(observed.group==g)].sort_values("rank")
            assert [x["code"][3:] for x in obs]==old.code.tolist() and [x["valid"] for x in obs]==old.valid.tolist()
            assert [x["reason"] for x in obs]==old.reason.tolist()
            v=frozen[(frozen.date==z.date)&(frozen.group==g)].iloc[0]
            assert " ".join(c[3:] for c in pick)==v.picks
            assert len(obs)==v.queried and len(pick)==5
            obs_count+=len(obs)
            out_rows.append(dict(date=z.date,mode=z.mode,group=g,state_pool=z.state_pool,hold=z.hold,queried=len(obs),picks=" ".join(c[3:] for c in pick),rank_count=len(r),match=True))
    T=pd.DataFrame(out_rows);T.to_csv(out/"reproduction.csv",index=False)
    result=dict(groups=len(T),events=T.date.nunique(),seats=len(T)*5,rank_rows=rank_count,signal_queries=obs_count,matches=int(T.match.sum()))
    (out/"result.json").write_text(json.dumps(result,indent=2));print(result,flush=True)
def main():
    p=argparse.ArgumentParser(description=__doc__);p.add_argument("--root",type=Path);p.add_argument("--out",type=Path);p.add_argument("--self-test",action="store_true");a=p.parse_args()
    if a.self_test:self_test()
    if a.root is not None:assert a.out is not None;reproduce(a.root,a.out)
if __name__=="__main__":main()


