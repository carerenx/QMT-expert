# 离线诊断 python Stragety/Impulse/Impulse_v190_precision.py。无交易入口，见V190.md。
# 10点ETF十日严格跌超4%优先高波动五股12日，三日严格涨超2.5%滞后动量五股3日。3至90元、涨跌绝对值
# 低于9.3%、有量、20日成交额中位至少1亿元。核对实际价与相邻假设格点，不更改持有时钟。
from concurrent.futures import ProcessPoolExecutor
import math
import numpy as np
import pandas as pd

from capital_core import POOLS
from main_data import ROOT
from observation_core import VERSION,observe
from omission_core import load
from paired_replay_core import quotes_at
from priority_core import rankings
from watch_review_core import direction,exact,limits

OUT = ROOT/"v190"
COLUMNS = ["pool","day","code","price","reference","boundary","legacy","precise","trigger","qualified"]


def float_mode(price,ref,prior):
    ratio = prior["close"][:,0]/prior["reference"][:,0]
    long_move = float(np.prod(ratio[-9:])*(price/ref)-1)
    short_move = float(np.prod(ratio[-2:])*(price/ref)-1)
    return "dip" if long_move<-.04 else "jump" if short_move>.025 else "cash"


def grid(prior,ref,cut):
    left = math.ceil(1000*cut[0])-1
    right = math.floor(1000*cut[1])+1
    probes = sorted({left,left+1,right-1,right})
    errors = []
    ties = []
    for tick in probes:
        price = tick/1000
        if abs(price/ref-1)>=.12:
            continue
        if exact(price) in cut:
            ties.append(str(price))
        old = float_mode(price,ref,prior)
        new = direction(price,cut)
        if old!=new:
            errors.append(f"{price} {old}->{new}")
    return "|".join(ties),"|".join(errors)


def stock(c,price,ref):
    old = 3<price<90 and abs(price/ref-1)<.093
    value = exact(price)
    base = exact(ref)
    precise = 3<value<90 and 1000*abs(value-base)<93*base
    boundary = ""
    if value in (3,90):
        boundary = str(value)
    elif 1000*abs(value-base)==93*base:
        boundary = "9.3%" if value>base else "-9.3%"
    return old,precise,boundary


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    dest = OUT/"checks"/pool
    amount = m.amount.to_numpy()
    days = m.days.strftime("%Y-%m-%d").tolist()
    start = days.index("2021-01-06")
    prior_state = dict(codes=m.codes,version=VERSION,targets=[],date=days[start-1],mode="cash",remaining=0)
    daily = []
    cases = []
    for i in range(start,len(days)):
        day = days[i]
        quote = quotes_at(m,i)["minute"]
        prior = dict(codes=m.codes,dates=days[i-20:i],close=m.close[i-20:i],reference=m.reference[i-20:i],
                     turnover=amount[i-20:i])
        observed = observe(m.codes,days[i-20:i+1],prior,prior_state,quote)
        fresh = observed["action"]=="evaluate"
        fired = day in inputs.ranking
        state = observed["state"]
        assert fired==(fresh and bool(state["targets"]))
        close = quote["close"][0]
        ref = quote["reference"][0]
        yesterday = float(m.close[i-1,0])
        pre = limits(prior)
        cut = tuple(x*exact(ref)/exact(yesterday) for x in pre)
        pre_ties,pre_errors = grid(prior,yesterday,pre)
        ties,errors = grid(prior,ref,cut)
        assert max(abs(value-round(value,3)) for value in (ref,yesterday,close))<1e-12
        snapped = dict(prior,close=prior["close"].copy(),reference=prior["reference"].copy())
        for k in ("close","reference"):
            raw = snapped[k][:,0]
            assert np.max(np.abs(raw-raw.round(3)))<1e-12
            raw[:] = raw.round(3)
        normal_pre = limits(snapped)
        normal_cut = tuple(x*exact(round(ref,3))/exact(round(yesterday,3)) for x in normal_pre)
        snapped_ties,snapped_errors = grid(snapped,round(yesterday,3),normal_pre)
        normal_float = float_mode(round(close,3),round(ref,3),snapped)
        normal_exact = direction(round(close,3),normal_cut)
        original = float_mode(close,ref,prior)
        precise = direction(close,cut)
        assert original==("dip" if observed["long_move"]<-.04 else "jump" if observed["short_move"]>.025 else "cash")
        valid = set()
        old_valid = set()
        volume = quote["volume"]
        liquidity = np.median(amount[i-20:i],axis=0)
        conflicts = []
        for j,c in enumerate(m.codes[1:],1):
            price = quote["close"][j]
            reference = quote["reference"][j]
            old,new,boundary = stock(c,price,reference)
            allowed = liquidity[j]>=1e8 and volume[j]>0
            if allowed and new:
                valid.add(c)
            if allowed and old:
                old_valid.add(c)
            if old!=new or boundary:
                cases.append([pool,day,c,price,reference,boundary,old,new,fired,bool(allowed)])
            if old!=new:
                conflicts.append(c)
        assert len(old_valid)==observed["eligible"]
        picks = list(prior_state["targets"])
        if fresh:
            picks = []
            if precise!="cash":
                picks = [c for c in rankings(prior)[precise] if c in valid][:5]
        if fired:
            assert inputs.ranking[day][:5]==state["targets"]
        daily.append(dict(pool=pool,day=day,fresh=fresh,fired=fired,ex_date=ref!=yesterday,ref=ref,prior=yesterday,
                          close=close,legacy=original,precise=precise,pre_ties=pre_ties,pre_errors=pre_errors,
                          snapped_ties=snapped_ties,snapped_errors=snapped_errors,normal_float=normal_float,normal_exact=normal_exact,
                          ties=ties,errors=errors,conflicts=" ".join(conflicts),affected=len(valid^old_valid),
                          targets_changed=(picks!=state["targets"]),count=len(m.codes)-1))
        prior_state = state
    frame = pd.DataFrame(daily)
    assert len(frame)==1353 and frame.fresh.sum()==1031 and frame.fired.sum()==60
    frame.to_csv(dest/"daily.csv",index=False)
    pd.DataFrame(cases,columns=COLUMNS).to_csv(dest/"boundaries.csv",index=False)
    print(pool,len(cases),flush=True)
    return pool


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        assert list(workers.map(run,POOLS))==POOLS
    groups = [pd.read_csv(OUT/"checks"/p/"daily.csv",keep_default_na=False,float_precision="round_trip") for p in POOLS]
    keys = "day fresh fired ex_date ref prior close legacy precise pre_ties pre_errors ties errors snapped_ties snapped_errors normal_float normal_exact".split()
    for group in groups:
        pd.testing.assert_frame_equal(groups[0][keys],group[keys])
    etf = groups[0][keys]
    etf.to_csv(OUT/"etf.csv",index=False)
    data = pd.concat(groups,ignore_index=True)
    boundaries = pd.concat([pd.read_csv(OUT/"checks"/p/"boundaries.csv",keep_default_na=False,float_precision="round_trip",dtype={"code":str})
                            for p in POOLS],ignore_index=True)
    boundaries.to_csv(OUT/"stocks.csv",index=False)
    data.to_csv(OUT/"decisions.csv",index=False)
    for subset in (etf,etf[etf.fresh]):
        print(len(subset),subset.ex_date.sum(),(subset.legacy!=subset.precise).sum(),
              subset[["pre_ties","pre_errors","ties","errors"]].ne("").sum().to_dict())
    print(data.groupby("pool")[["count","affected","targets_changed"]].sum().to_string())
