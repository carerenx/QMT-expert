# 离线归因 python Stragety/Impulse/check_switch173.py。无实盘入口，见V173.md。
# 保持V172触发、预算和到期规则，仅替换F池严格前段名单下002261三轮目标，分别核验两套撮合。
import pandas as pd
from capital_core import folder,compare
from contributor_core import fresh,selection,training
from main_data import ROOT
from omission_core import CASH,REFERENCES,load,exclude,prefix
from restart_core import case
from switch_core import breakdown

BASE = ROOT/"v173"
OUT = BASE/"focus"
CODE = "002261"


def check():
    pool = "F"
    full = load(pool,OUT)
    old = set(selection(training(full,"strict"))["low"])
    new = set(selection(training(full,"sell"))["low"])
    mask = 1<<sorted(old^new).index(CODE)
    assert CODE in new-old
    x = fresh(full)
    keep,_ = exclude(x.experiment,x.ranking,old)
    omit,_ = exclude(x.experiment,x.ranking,old|{CODE})
    initial,limits,rounds = keep
    alternate = omit[0]
    events = {day:(mode,i,n) for day,mode,i,n,hold in rounds if CODE in initial.iloc[i].values}
    assert len(events)==3
    results = []
    report = []
    for rule in REFERENCES:
        gains = {}
        daily = {}
        for number in range(8):
            plans = initial.copy()
            changed = []
            for j,day in enumerate(events):
                mode,i,n = events[day]
                if number&(1<<j):
                    plans.iloc[i:i+n] = alternate.iloc[i:i+n]
                    changed.append(day)
            if number==7:
                assert plans.equals(alternate)
            tag = str(number)
            row = case(x.market,(plans,limits,rounds),OUT/rule,tag,CASH,"confirmed",
                       add_days=x.adds,entry_cap=.25,flat_rule=rule)
            path = folder(OUT/rule,tag,CASH,pool,row["key"])
            if number in (0,7):
                original = "s0" if number==0 else "s"+str(mask)
                compare(path,folder(BASE/rule,original,CASH,pool,row["key"]))
            if not number:
                frames = {f:pd.read_csv(path/f,dtype={"code":str}) for f in ("daily.csv","orders.csv","fills.csv")}
            else:
                prefix(path,frames,changed[0],set())
            daily[number] = pd.read_csv(path/"daily.csv",index_col="day").nav
            gains[number] = row["gain"]
            results.append(dict(rule=rule,removed_days=" ".join(changed),**row))
        for j,item in enumerate(breakdown(list(events),gains)):
            day = item.pop("code")
            mode,i,n = events[day]
            repl = set(alternate.iloc[i])-set(initial.iloc[i])
            assert len(repl)==1
            diff = daily[1<<j]-daily[0]
            assert diff.iloc[:i].abs().max()<1e-7
            report.append(dict(day=day,rule=rule,mode=mode,swap=repl.pop(),prior=diff.iloc[i-1],
                               last_day=diff.index[i+n-1],at_end=diff.iloc[i+n-1],next_day=diff.index[i+n],
                               following=diff.iloc[i+n],terminal=diff.iloc[-1],**item))
    table = pd.DataFrame(report)
    pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)
    table.to_csv(OUT/"summary.csv",index=False)
    print(table.round(6).to_string(index=False))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    check()
