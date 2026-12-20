# 离线检查：python Stragety/Impulse/verify93.py。核对每日V81信号和重启状态，无交易。见 V93.md。
import json
from copy import deepcopy
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from Impulse_v93_observer import VERSION,observe

OUT = ROOT/"v93"


def invalid_inputs(example):
    total = 0
    for name in ["stale","history","swap","negative","future","duplicate","state","version","nan","empty_etf","no_bar","size"]:
        x = deepcopy(example)
        if name=="stale":
            x["quote"]["bar_times"][-1] = x["quote"]["time"].replace("10:00","09:59")
        if name=="history":
            x["prior"]["dates"][0] = x["sessions"][-1]
        if name=="swap":
            x["quote"]["codes"].reverse()
        if name=="negative":
            x["quote"]["volume"][1] = -1
        if name=="future":
            x["quote"]["time"] = x["quote"]["time"].replace("10:00","10:01")
        if name=="duplicate":
            x["state"]["date"] = x["sessions"][-1]
        if name=="state":
            x["state"]["remaining"] = 12
        if name=="version":
            x["state"]["version"] = "old"
        if name=="nan":
            x["prior"]["turnover"][2][1] = float("nan")
        if name=="empty_etf":
            x["quote"]["volume"][0] = 0
        if name=="no_bar":
            x["quote"]["complete"] = False
        if name=="size":
            x["prior"]["close"].pop()
        try:
            observe(**x)
        except ValueError:
            total += 1
        else:
            raise AssertionError(name)
    print("invalid inputs rejected",total,flush=True)


def run(label):
    m = market(label)
    days = m.days.strftime("%Y-%m-%d").tolist()
    state = dict(codes=m.codes,date=days[20],mode="cash",targets=[],remaining=0,version=VERSION)
    expected = pd.read_csv(ROOT/"v81"/label/"base/targets.csv",dtype=str,index_col=0)
    index = m.days.searchsorted("2021")
    records = []
    amount = m.amount.to_numpy()
    for i in range(21,len(days)):
        prior = dict(dates=days[i-20:i],codes=m.codes,close=m.close[i-20:i],reference=m.reference[i-20:i],
                     turnover=amount[i-20:i])
        stamp = days[i]+"T10:00:00+08:00"
        quote = dict(time=stamp,codes=m.codes,complete=True,bar_times=[stamp]*len(m.codes),
                     close=m.bars[i,30,:,3],reference=m.reference[i],volume=m.bars[i,30,:,4])
        args = dict(codes=m.codes,sessions=days[i-20:i+1],prior=prior,quote=quote,state=state)
        obs = observe(**args)
        if label=="A" and i==index:
            payload = json.dumps(args,default=lambda v:v.tolist(),allow_nan=False)
            (OUT/"example.json").write_text(payload,encoding="utf8")
            sample = json.loads(payload)
            assert observe(**sample)==obs
            invalid_inputs(sample)
        state = json.loads(json.dumps(obs["state"]))
        if i>=index:
            row = expected.loc[days[i]].tolist()
            assert state["targets"]==[c for c in row if c!="cash"],(label,days[i],row,state["targets"])
            records.append(dict(day=days[i],action=obs["action"],mode=state["mode"],left=state["remaining"],
                                targets=" ".join(state["targets"]),halted=" ".join(obs["halted_targets"]),
                                eligible=obs["eligible"],long_move=obs["long_move"],short_move=obs["short_move"]))
    assert len(records)==len(expected)
    table = pd.DataFrame(records)
    table.to_csv(OUT/(label+".csv"),index=False)
    print(label,len(records),(table.halted!="").sum(),flush=True)


if __name__=="__main__":
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    OUT.mkdir(exist_ok=True)
    for pool in "ABCDEF":
        run(pool)
