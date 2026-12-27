# 离线拆分 python Stragety/Impulse/Impulse_v205_attribution.py。无交易入口，见V205.md。
# 沿用V193十点510300十日跌超4%优先高波动五股、三日涨超2.5%滞后动量五股。仅取新触发前已结清日。
# 急跌先半预算，单股上限25%，买价上浮1%受参考价上限9.5%约束。首分钟1%容量，固定原账现金和目标，
# 对比早一根的价格、量及共同变化，仅观察第一批指令和当根压力撮合。
from concurrent.futures import ProcessPoolExecutor
import pandas as pd
from capital_core import POOLS
from delayed_core import match
from journal_replay_core import quote
from main_data import ROOT
from minute_checkpoint import advance,begin
from omission_core import CASH,load
from order_guard import start

OUT = ROOT/"v205"


def explain(base,price,volume,both):
    if both==base:
        return "offset" if base!=price or base!=volume else "same"
    if both==price and both==volume:
        return "either"
    if both==price and base==volume:
        return "price"
    if both==volume and base==price:
        return "volume"
    return "joint"


def propose_batch(m,i,cash,plan,kind):
    day = plan.day
    names = plan.picks.split()
    assert len(names)==5 and set(names)<=set(m.codes)
    state = start(day,float(cash),{},names,True)
    age = 3 if kind=="both" else 2
    state.update(sealed=False,mode=plan.mode,remaining=int(plan.left),budget_policy="limited",
                 quote_age=age,paired=True,morning_reference=m.reference[i].tolist())
    begin(state)
    for t in (40,41):
        data = {c:quote(m,i,t,c,age=age) for c in names}
        if kind in ("price","volume"):
            field = "close" if kind=="price" else "volume"
            for c,item in data.items():
                item[field] = quote(m,i,t,c,age=3)[field]
        state,orders = advance(state,m.codes,str(t),minute=t,reports=[],quotes=data)
        assert not state["halt"] and (t==41 or not orders)
    return {o[1]:o for o in orders}


def assess(m,i,c,rule,order):
    if order is None:
        return dict(qty=0,limit=0.,fill=0,short=False)
    j = m.codes.index(c)
    qty,price,fee = match(order,m.bars[i,41,j],m.reference[i,j],m.sell_tax[i],True,rule)
    assert order[2]==1 and 0<=qty<=order[3] and qty%100==0 and price>=0 and fee>=0
    return dict(qty=order[3],limit=order[4],fill=qty,short=qty<order[3])


def run(pool):
    inputs = load(pool,OUT)
    m = inputs.market
    labels = ("base","price","volume","both")
    rows = []
    omitted = []
    for rule in ("strict","sell"):
        path = ROOT/"v193"/pool/rule
        ledger = pd.read_csv(path/"daily.csv")
        log = pd.read_csv(path/"minutes.csv",keep_default_na=False)
        orders = pd.read_csv(path/"orders.csv",dtype={"code":str})
        fills = pd.read_csv(path/"fills.csv",dtype={"code":str})
        assert log.day.equals(ledger.day) and len(log)==1353
        fresh = ((log["mode"]=="dip")&(log.left==11))|((log["mode"]=="jump")&(log.left==2))
        assert fresh.sum()==60
        for signal in log.loc[fresh].itertuples():
            day = signal.day
            i = m.days.get_loc(day)
            key = dict(day=day,pool=pool,rule=rule,mode=signal.mode)
            cash = CASH
            if signal.Index:
                previous = ledger.iloc[signal.Index-1]
                if previous.targets or previous.stranded or previous.due:
                    omitted.append(dict(**key,targets=previous.targets,stranded=previous.stranded,due=previous.due))
                    continue
                assert abs(previous.cash-previous.nav)<1e-6
                cash = previous.cash
            names = signal.picks.split()
            assert names==inputs.ranking[day][:5]
            jobs = {kind:propose_batch(m,i,cash,signal,kind) for kind in labels}
            old = orders[(orders.date==day)&(orders.minute==41)]
            actual = fills[(fills.date==day)&(fills.minute==41)]
            assert set(jobs["base"])==set(old.code) and old.code.is_unique and set(actual.code)<=set(old.code)
            for o in old.itertuples():
                assert jobs["base"][o.code]==("41/"+o.code,o.code,o.side,o.submit,o.limit)
            for c in names:
                result = {k:assess(m,i,c,rule,jobs[k].get(c)) for k in labels}
                assert result["base"]["fill"]==actual[actual.code==c].qty.sum()
                row = dict(**key,code=c,cash=cash)
                for k,values in result.items():
                    row.update({k+"_"+column:v for column,v in values.items()})
                for field in ("qty","fill"):
                    row[field+"_cause"] = explain(*(result[k][field] for k in labels))
                rows.append(row)
    return rows,omitted


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    with ProcessPoolExecutor(max_workers=5) as workers:
        tables = list(workers.map(run,POOLS))
    sample = pd.DataFrame([r for rows,_ in tables for r in rows])
    excluded = pd.DataFrame([r for _,missing in tables for r in missing])
    assert len(sample)+len(excluded)*5==3000 and not sample.duplicated(["pool","rule","day","code"]).any()
    sample.to_csv(OUT/"batches.csv",index=False)
    excluded.to_csv(OUT/"excluded.csv",index=False)
    for column in ("qty_cause","fill_cause"):
        print(pd.crosstab([sample.pool,sample.rule],sample[column]).to_string())
