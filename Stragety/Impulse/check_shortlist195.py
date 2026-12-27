# 离线核验 python Stragety/Impulse/check_shortlist195.py。复算递补顺序、逐轮净贡献、可卖和旧仓，见V195.md。
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from math import floor
import pandas as pd
from capital_core import POOLS
from main_data import ROOT
from omission_core import CASH,load

OUT = ROOT/"v195"


def original(plans,pool):
    weeks = pd.read_csv(ROOT/"v186/weekly.csv",keep_default_na=False)
    weeks = weeks[weeks.pool==pool].set_index("asof")
    order = pd.read_csv(ROOT/"v168/checks"/pool/"orders.csv",index_col="day").order.str.split()
    assert list(order.index)==list(plans.day)
    schedule = {}
    for event in plans.itertuples():
        plan = weeks.loc[event.asof]
        assert event.asof<plan.week_start<=event.day<=plan["last"]
        available = order.at[event.day]
        if event.variant in ("week",event.mode+"_only"):
            available = [c for c in available if c in plan.week.split()]
        elif event.variant=="control":
            available = [c for c in available if c in plan.control.split()]
        target = available[:5]
        full = order.at[event.day][:5]
        assert len(available)==event.eligible and target==event.picks.split()
        assert event.lost.split()==[c for c in full if c not in target]
        assert event.added.split()==[c for c in target if c not in full]
        schedule[event.day] = event
    return schedule


def reconstruct(m,events,folder):
    orders = pd.read_csv(folder/"orders.csv",dtype={"code":str})
    fills = pd.read_csv(folder/"fills.csv",dtype={"code":str})
    daily = pd.read_csv(folder/"daily.csv")
    assert len(daily)==1355 and set(orders.side).issubset({1,-1})
    legs = {d:list(g.itertuples()) for d,g in fills.groupby("date")}
    sales = {d:list(g.itertuples()) for d,g in orders[orders.side<0].groupby("date")}
    previous = float(CASH)
    cash = previous
    pending = defaultdict(float)
    owner = {}
    pos = {}
    pnl = defaultdict(float)
    buys = defaultdict(float)
    release_count = 0
    remaining = 0
    for r in daily.itertuples():
        day = r.day
        i = m.days.get_loc(day)
        if day in events:
            assert not remaining
            e = events[day]
            remaining = 12 if e.mode=="dip" else 3
            assert e.end==str(m.days[min(i+remaining-1,len(m.days)-1)].date())
            target = e.picks.split()
            for c in target:
                owner[c] = (day,c)
                pnl[day,c] += 0.
        if not remaining:
            target = []
        remaining = max(remaining-1,0)
        assert len(target)==r.targets
        sellable = {}
        changes = defaultdict(float)
        for c,n in pos.items():
            j = m.codes.index(c)
            net = m.div[i,j]*n
            pending[i+5] += net
            changes[c] += net-n*m.close[i-1,j]
            pos[c] = floor(n*m.split[i,j]+1e-8)
            sellable[c] = pos[c]
            if pos[c]!=n:
                release_count += 1
                if (c,day)==("600570","2022-08-18"):
                    assert pos[c]*10==n*13
                    sellable[c] = n
                else:
                    assert (c,day) in (("002030","2021-05-19"),("002881","2022-06-10"))
        cash += pending.pop(i,0.)
        for order in sales.pop(day,[]):
            assert order.code not in target and 0<=-order.qty<=order.submit<=sellable[order.code]
            sellable[order.code] += order.qty
        for f in legs.pop(day,[]):
            c = f.code
            assert (f.qty>0)==(c in target)
            pos[c] = pos.get(c,0)+f.qty
            assert pos[c]>=0 and (f.qty>0 or pos[c]>=sellable[c])
            if not pos[c]:
                del pos[c]
            changes[c] -= f.qty*f.price+f.fee
            cash -= f.qty*f.price+f.fee
            if f.qty>0:
                buys[owner[c]] += f.qty*f.price
        for c,n in pos.items():
            changes[c] += n*m.close[i,m.codes.index(c)]
        for c,value in changes.items():
            pnl[owner[c]] += value
        assert abs(sum(pending.values())-r.due)<1e-5 and abs(cash-r.cash)<1e-5
        assert abs(sum(changes.values())-r.nav+previous)<1e-5
        assert r.missing==len(set(target)-set(pos)) and r.stranded==len(set(pos)-set(target))
        previous = r.nav
    assert not legs and not sales and len(pnl)==300 and abs(sum(pnl.values())-previous+CASH)<1e-5
    return pnl,buys,release_count


def run(pool):
    m = load(pool,OUT/"review").market
    signals = pd.read_csv(OUT/"targets.csv",keep_default_na=False)
    signals = signals[signals.pool==pool]
    seats = pd.read_csv(ROOT/"v194/seats.csv",dtype={"code":str})
    stats = pd.read_csv(OUT/"summary.csv")
    results = []
    for variant,g in signals.groupby("variant",sort=False):
        events = original(g,pool)
        for rule in ("strict","sell"):
            pnl,buys,rights = reconstruct(m,events,OUT/pool/variant/rule)
            base = seats[(seats.pool==pool)&(seats.rule==rule)].set_index(["day","code"]).pnl.to_dict()
            expected = stats[(stats.pool==pool)&(stats.rule==rule)&(stats.variant==variant)].iloc[0]
            assert abs(CASH+sum(pnl.values())-expected.nav)<1e-5
            if variant=="full":
                assert pnl.keys()==base.keys() and all(abs(pnl[k]-base[k])<1e-5 for k in pnl)
            for event in events.values():
                d = event.day
                added = [(d,c) for c in event.added.split()]
                lost = [(d,c) for c in event.lost.split()]
                common = [(d,c) for c in event.picks.split() if (d,c) in base]
                assert len(added)==len(lost)==5-len(common)
                results.append(dict(pool=pool,rule=rule,variant=variant,day=d,mode=event.mode,
                                    removed=event.lost,added=event.added,added_buy=sum(buys[k] for k in added),
                                    removed_pnl=sum(base[k] for k in lost),added_pnl=sum(pnl[k] for k in added),
                                    shared_delta=sum(pnl[k]-base[k] for k in common),rights=rights))
    return results


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        rows = pd.DataFrame([r for part in workers.map(run,POOLS) for r in part])
    assert len(rows)==3000 and not rows.duplicated(["pool","rule","variant","day"]).any()
    keys = ["pool","rule","variant"]
    fields = ["removed_pnl","added_pnl","shared_delta"]
    changes = rows.groupby(keys)[fields].sum()
    summary = pd.read_csv(OUT/"summary.csv")
    full = summary[summary.variant=="full"].set_index(keys[:2]).nav
    changes["delta"] = changes.added_pnl-changes.removed_pnl+changes.shared_delta
    for r in summary.itertuples():
        assert abs(r.nav-full.at[(r.pool,r.rule)]-changes.at[(r.pool,r.rule,r.variant),"delta"])<1e-5
    rows.to_csv(OUT/"contributions.csv",index=False)
    changes.to_csv(OUT/"decomposition.csv")
    print(changes.loc["original"].round(2))
