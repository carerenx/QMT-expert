# 离线归因 python Stragety/Impulse/check_absent161.py。在check_launch161之后运行。只核验未持有目标的整轮，见 V161.md。
from math import floor
import pandas as pd
from main_data import ROOT
from selection_core import market_cache

OUT = ROOT/"v161"


def verify():
    failures = pd.read_csv(OUT/"absent.csv",dtype={"start":str})
    tasks = []
    codes = set()
    for row in failures.itertuples():
        table = pd.read_csv(OUT/row.pool/(row.start+"_targets.csv"),index_col=0,dtype=str)
        targets = table.loc[row.day].tolist()
        assert len(set(targets))==5 and "cash" not in targets
        flat = OUT/"latest" if row.latest else OUT
        folder = flat/row.start/str(row.capital)/"confirmed"/row.pool/"1_long"
        trades = pd.read_csv(folder/"orders.csv",dtype={"code":str})
        daily = pd.read_csv(folder/"daily.csv",index_col="day")
        event = pd.read_csv(ROOT/"v157"/(row.pool+"_decisions.csv"),index_col="day")
        codes.update(targets)
        tasks.append((row,targets,trades,daily,event))
    codes.add("002743")
    dest = OUT/"absent"
    dest.mkdir(exist_ok=True,parents=True)
    cache,days = market_cache(codes,dest)
    output = []
    for row,targets,trades,daily,event in tasks:
        idx = daily.index.get_loc(row.day)
        dates = daily.index[idx:idx+row.days]
        for day in dates:
            i = days.get_loc(day)
            session = daily.loc[day]
            assert session.missing==5
            orders = trades[trades.date==day]
            quiet = []
            slot = 0.
            smallest = 0.
            if session.blocked:
                reason = "stranded"
                if row.pool=="F" and row.day=="2024-12-10":
                    assert cache["002743"]["bars"][i,:,4].sum()==0
            elif session.skipped:
                reason = "pending"
            elif (orders.side==1).any():
                reason = "unfilled"
            else:
                assert session.stranded==0 and orders.qty.le(0).all()
                short = row.day in event.index
                if short and event.loc[row.day,"confirmed"] and day>=event.loc[row.day,"refill"]:
                    short = False
                slot = session.cash*(.5 if short else 1.)/5
                snap = 58 if len(orders) else 39
                costs = []
                for code in targets:
                    bars = cache[code]["bars"][i,snap:snap+20]
                    live = bars[bars[:,4]>0]
                    if not len(live):
                        quiet.append(code)
                        continue
                    quote = live[0]
                    ref = cache[code]["reference"][i]
                    gross = floor(100*min(quote[3]*1.01,ref*1.095)+1e-8)
                    costs.append(gross*1.00152+max(5.,gross*.0003))
                smallest = min(costs) if costs else 0.
                reason = "lot" if smallest>slot+1e-5 else "review"
                if quiet:
                    reason = "quiet_"+reason
            output.append(dict(pool=row.pool,capital=row.capital,start=row.start,event=row.day,day=day,reason=reason,
                               no_volume=" ".join(quiet),slot=slot,min_cost=smallest))
    result = pd.DataFrame(output)
    assert len(result)==failures.days.sum()
    result.to_csv(dest/"days.csv",index=False)
    summary = result.groupby(["pool","capital","start","event"]).reason.agg(lambda v:" ".join(sorted(set(v))))
    summary.to_csv(dest/"rounds.csv")
    print(summary.value_counts())


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    verify()
