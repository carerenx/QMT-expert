# 离线核验 python Stragety/Impulse/check_clock181.py。无实盘入口，见V181.md。
# 枚举所有期初剩余日数并分别推进，对每个单日缺口独立枚举三种信号，核对最短充分历史及失败反例。
import pandas as pd
from main_data import ROOT

OUT = ROOT/"v181"


def propagate(left,modes):
    for mode in modes:
        if left:
            left -= 1
        elif mode=="dip":
            left = 11
        elif mode=="jump":
            left = 2
        else:
            assert mode=="cash"
    return left


def main():
    calendar = pd.read_csv(OUT/"calendar.csv")
    recover = pd.read_csv(OUT/"recovery.csv",dtype={"states":str})
    gaps = pd.read_csv(OUT/"gaps.csv")
    assert calendar.day.tolist()==recover.day.tolist()
    modes = calendar["mode"].tolist()
    scenarios = {}
    sets = [set(range(12))]
    for row in recover.itertuples():
        i = row.Index
        assert sets[-1]==set(map(int,row.states.split())) and row.ref in sets[-1]
        if row.resolved:
            n = int(row.length)
            assert {propagate(left,modes[i-n:i]) for left in range(12)}=={row.ref}
            assert len({propagate(left,modes[i-n+1:i]) for left in range(12)})>1
        else:
            assert len(sets[-1])>1
        for k in (12,20,40,60,120):
            if i>=k:
                suffix = modes[i-k:i]
                actual = {propagate(left,suffix) for left in range(12)}
                assert row.ref in actual and len(actual)==getattr(row,"n"+str(k))
                if len(actual)>1:
                    scenarios[row.day,k] = " ".join(map(str,sorted(actual)))
        sets.append({propagate(left,[modes[i]]) for left in sets[-1]})
    assert len(gaps)==sum(min(i,20) for i in recover[recover.resolved].index)
    assert not gaps.duplicated(["day","gap"]).any()
    index = {day:i for i,day in enumerate(calendar.day)}
    for row in gaps.itertuples():
        i = index[row.day]
        j = index[row.gap]
        assert i-j==row.offset and 1<=row.offset<=20
        values = {propagate(left,[unknown]+modes[j+1:i])
                  for left in sets[j] for unknown in ("cash","jump","dip")}
        assert len(values)==row.options and (len(values)>1)==row.uncertain and recover.ref.iat[i] in values
    frame = pd.DataFrame([dict(day=d,window=k,options=v) for (d,k),v in scenarios.items()])
    frame.to_csv(OUT/"ambiguous.csv",index=False)
    print("verified",len(recover),len(gaps),len(frame))


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    main()
