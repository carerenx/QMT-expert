# 离线检查 python Stragety/Impulse/Impulse_v214_budget.py。无实盘入口，见V214.md。
# 十点510300十日跌超4%优先高波动五股、三日涨超2.5%滞后动量五股。3至90元、有量、涨跌绝对值
# 低于9.3%、20日成交额中位至少1亿元。急跌先半预算，每只不超25%。前夜与十点对照10:09一手成本。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from capital_window_core import CAPITALS
from formation_window_core import market
from journal_replay_core import quote
from lot_affordability_core import evaluate,lot,prior_cases
from main_data import ROOT
from minute_checkpoint import begin,advance
from omission_core import load
from order_guard import start
from priority_core import rankings

OUT = ROOT/"v214"
TESTS = ["night","maximum","ten","bound","snapshot"]


def actual(m,i,mode,names,capital):
    day = str(m.days[i].date())
    state = start(day,capital,{},names,True)
    state.update(sealed=False,mode=mode,remaining=11 if mode=="dip" else 2,budget_policy="limited",
                 paired=True,morning_reference=m.reference[i].tolist())
    begin(state)
    for t in (40,41):
        quotes = {c:quote(m,i,t,c) for c in names}
        state,orders = advance(state,m.codes,str(t),minute=t,reports=[],quotes=quotes)
        assert not state["halt"] and (t==41 or not orders)
    sent = {r[1] for r in orders}
    short = []
    thin = []
    empty = []
    for c,q in quotes.items():
        amount = lot(q["reference"],q["close"])
        if state["initial_budget"][c]<float(amount["cost"])-1e-8:
            short.append(c)
        if q["volume"]<10000:
            thin.append(c)
        if not q["volume"]:
            empty.append(c)
    assert sent==set(names)-set(short)-set(thin)
    return dict(short=bool(short),insufficient=" ".join(short),thin=" ".join(thin),
                empty=bool(empty),count=len(sent),absent=len(short))


def evaluate_day(m,i,mode,names,capital,lists,previous):
    cases = {k:prior_cases(k,capital,lists[k],previous) for k in ("dip","jump")}
    preview = cases[mode]
    day = str(m.days[i].date())
    ref = dict(zip(m.codes,m.reference[i].tolist(),strict=True))
    prices = dict(zip(m.codes,m.bars[i,30,:,3].tolist(),strict=True))
    valid = [c for c in lists[mode] if 3<prices[c]<90 and abs(prices[c]/ref[c]-1)<.093 and m.bars[i,30,m.codes.index(c),4]>0]
    assert names==valid[:5]
    estimates = dict(night=preview["estimate"],maximum=preview["ceiling"],
                     ten=evaluate(mode,capital,names,ref,prices),bound=evaluate(mode,capital,names,ref))
    p = {c:quote(m,i,41,c)["close"] for c in names}
    estimates["snapshot"] = evaluate(mode,capital,names,ref,p)
    row = dict(day=day,pool=m.pool,mode=mode,capital=capital,picks=" ".join(names),
               adjusted=any(ref[c]!=previous[c] for c in lists[mode]),**actual(m,i,mode,names,capital))
    for k,item in estimates.items():
        row[k] = item is None or item["check"]
        row[k+"_threshold"] = None if item is None else item["threshold"]
    row["night_picks"] = "" if preview["estimate"] is None else " ".join(preview["estimate"]["codes"])
    row["changed"] = row["picks"]!=row["night_picks"]
    row["prior_upper"] = "" if preview["ceiling"] is None else " ".join(preview["ceiling"]["codes"])
    assert row["bound_threshold"]>=row["snapshot_threshold"]
    if not row["adjusted"] and preview["ceiling"] is not None:
        assert row["maximum_threshold"]>=row["bound_threshold"]
    return row


def run(pool):
    if pool=="turnover":
        (OUT/pool).mkdir(exist_ok=True,parents=True)
        m = market(pool,OUT)[0]
        path = ROOT/"v211"/pool/"strict"
    else:
        m = load(pool,OUT).market
        path = ROOT/"v193"/pool/"strict"
    log = pd.read_csv(path/"minutes.csv",keep_default_na=False)
    fresh = ((log["mode"]=="jump")&(log.left==2))|((log["mode"]=="dip")&(log.left==11))
    assert fresh.sum()==(44 if pool=="turnover" else 60)
    rows = []
    for item in log[fresh].itertuples():
        i = m.days.get_loc(item.day)
        prior = slice(i-20,i)
        lists = rankings(dict(codes=m.codes,close=m.close[prior],reference=m.reference[prior],
                              turnover=m.amount.iloc[prior].to_numpy()))
        previous = dict(zip(m.codes,m.close[i-1].tolist(),strict=True))
        for capital in CAPITALS:
            rows.append(evaluate_day(m,i,item.mode,item.picks.split(),capital,lists,previous))
    return rows


def compare(table):
    rows = []
    for (pool,capital),g in table.groupby(["pool","capital"]):
        for k in TESTS:
            warning = g[k]
            y = g.short
            rows.append(dict(pool=pool,capital=capital,kind=k,n=len(g),actual=y.sum(),flag=warning.sum(),
                             detected=(warning&y).sum(),missed=(~warning&y).sum(),false_alarm=(warning&~y).sum(),
                             positive_volume_miss=(~warning&y&~g["empty"]).sum()))
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=3) as workers:
        frame = pd.DataFrame([r for batch in workers.map(run,POOLS+["turnover"]) for r in batch])
    assert len(frame)==1032 and not frame.duplicated(["day","pool","capital"]).any()
    stats = compare(frame)
    frame.to_csv(OUT/"events.csv",index=False)
    stats.to_csv(OUT/"checks.csv",index=False)
    print(stats.groupby("kind")[["actual","flag","detected","missed","false_alarm","positive_volume_miss"]].sum())
