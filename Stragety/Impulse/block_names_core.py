"""Offline V235 attribution by code. Accounting starts flat and must end flat."""
from collections import defaultdict
from math import floor,fsum
import pandas as pd
from block_reset_core import CAPITAL
from listing_core import release

PARTS = ("original_only","alternative_only","shared_original","shared_alternative","both")


def group(code,left,right,base,target):
    assert base<=left and target<=right and code in base|target
    if code not in left:
        return "alternative_only"
    if code not in right:
        return "original_only"
    if code not in target:
        return "shared_original"
    if code not in base:
        return "shared_alternative"
    return "both"


def account(m,directory,item,calendar,*,capital=CAPITAL):
    def read(label):
        return pd.read_csv(directory/(label+".csv"),keep_default_na=False,dtype={"code":str},float_precision="round_trip")
    log = read("minutes").set_index("day")
    daily = read("daily").set_index("day")
    trades = read("fills")
    assert daily.index.equals(log.index) and len(daily)==item.days
    assert daily.index[0]==item.first and daily.index[-1]==item.end
    assert len(trades)==item.fills and abs(trades.fee.sum()-item.cost)<1e-6
    legs = {d:list(g.itertuples()) for d,g in trades.groupby("date")}
    positions = {}
    blocked = {}
    assert capital > 0
    cash = capital
    dividends = defaultdict(float)
    records = {}
    for row in daily.itertuples():
        day = row.Index
        i = m.days.get_loc(day)
        targets = log.at[day,"picks"].split()
        assert len(set(targets))==len(targets)==row.targets
        for c in targets:
            records.setdefault(c,dict(bought=0,sold=0,buy=0.,sale=0.,fees=0.,income=0.,extra=0,last_exit=""))
        blocked = {c:state for c,state in blocked.items() if day<state[0]}
        for c,shares in list(positions.items()):
            j = m.codes.index(c)
            income = float(m.div[i,j])*shares
            records[c]["income"] += income
            if income:
                dividends[i+5] += income
            ratio = float(m.split[i,j])
            if ratio!=1:
                release_day,added = release(c,day,ratio,shares,calendar)
                assert shares+added==floor(shares*ratio+1e-8) and c not in blocked
                positions[c] += added
                records[c]["extra"] += added
                if release_day>day:
                    blocked[c] = (release_day,added)
        cash += dividends.pop(i,0.)
        sellable = {c:n-blocked.get(c,(None,0))[1] for c,n in positions.items()}
        for leg in legs.pop(day,[]):
            code = leg.code
            stat = records[code]
            assert leg.qty and leg.price>0 and leg.fee>=0 and leg.detail==leg.minute+2
            value = leg.price*leg.qty
            if leg.qty>0:
                assert code in targets
                stat["bought"] += leg.qty
                stat["buy"] += value
            else:
                assert code not in targets and sellable.get(code,0)>=-leg.qty
                sellable[code] += leg.qty
                stat["sold"] -= leg.qty
                stat["sale"] -= value
                stat["last_exit"] = day
            stat["fees"] += leg.fee
            cash -= value+leg.fee
            positions[code] = positions.get(code,0)+leg.qty
            assert cash>=-1e-5 and positions[code]>=0
            if not positions[code]:
                del positions[code]
        assert abs(cash-row.cash)<1e-6 and abs(fsum(dividends.values())-row.due)<1e-6
        stock = fsum(n*m.close[i,m.codes.index(c)] for c,n in positions.items())
        assert abs(cash+stock+row.due-row.nav)<1e-6
        assert row.missing==len(set(targets)-positions.keys()) and row.stranded==len(positions.keys()-set(targets))
    assert not legs and not positions and not blocked and not dividends
    for record in records.values():
        assert record["bought"]+record["extra"]==record["sold"]
        record["pnl"] = record["sale"]-record["buy"]-record["fees"]+record["income"]
    total = fsum(r["pnl"] for r in records.values())
    assert abs(total-item.pnl)<1e-6 and abs(cash-capital-total)<1e-6
    return records


def summarize(part):
    assert set(part.index)<=set(PARTS)
    values = {key:float(part.get(key,0.)) for key in PARTS}
    distinct = values["original_only"]+values["alternative_only"]
    shared = values["shared_original"]+values["shared_alternative"]
    net = distinct+shared+values["both"]
    share = distinct/net if net>1e-8 else None
    return dict(**values,distinct=distinct,shared=shared,net=net,share=share,
                majority=bool(share is not None and share>.5))
