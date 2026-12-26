# 离线配对核验 python Stragety/Impulse/check_limits163.py。无实盘入口，见V163.md。
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v163"


def paired(df):
    keys = ["pool","capital","label","start","stress"]
    assert len(df)==930 and not df.duplicated(keys+["rule"]).any()
    control = df[df.rule=="base"].set_index(keys)
    assert len(control)==310 and df.groupby(keys).size().eq(3).all()
    metrics = ["gain","minute_dd","fees","lost","empty","over_days","peak","cagr"]
    base = control[metrics].add_prefix("base_")
    pairs = df.join(base,on=keys,validate="m:1")
    for col in metrics:
        pairs["delta_"+col] = pairs[col]-pairs["base_"+col]
    pairs.to_csv(OUT/"pairs.csv",index=False)
    rows = []
    for group,a in pairs[pairs.label=="quarter"].groupby(["pool","capital","rule"]):
        assert len(a)==19 and a.stress.all() and a.target_days.sum()==5960
        wins = int((a.delta_gain>1e-9).sum())
        losses = int((a.delta_gain< -1e-9).sum())
        rows.append(dict(pool=group[0],capital=group[1],rule=group[2],over=a.over_days.sum(),
                         direct=a.direct.sum(),peak=a.peak.max(),last_entry=a.max_entry.max(),
                         missing=a.lost.sum(),empty=a["empty"].sum(),gain=a.gain.median(),
                         worst=a.gain.min(),worst_dd=a.minute_dd.max(),d_gain=a.delta_gain.median(),
                         d_dd=a.delta_minute_dd.median(),positive=(a.gain>0).sum(),wins=wins,losses=losses,
                         same=19-wins-losses,d_fees=a.delta_fees.median(),worst_change=a.delta_gain.min(),
                         best_change=a.delta_gain.max(),worst_start=a.loc[a.delta_gain.idxmin(),"start"]))
    summary = pd.DataFrame(rows)
    summary.to_csv(OUT/"quarter.csv",index=False)
    return summary


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    table = pd.read_csv(OUT/"results.csv",dtype={"start":str})
    q = paired(table)
    buys = pd.read_csv(OUT/"buys.csv",dtype={"start":str,"code":str})
    assert (buys.cost<=buys.allowed+1e-5).all()
    limited = (buys.rule=="all")|((buys.rule=="carry")&(buys.held>0))
    assert (buys.loc[limited,"allowed"]<=buys.loc[limited,"base"]*.25+1e-5).all()
    print("verified",len(table),len(buys),limited.sum(),flush=True)
    print(q[q.capital==30000].round(4).to_string(index=False))
