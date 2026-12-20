# 离线检查：python Stragety/Impulse/Impulse_v87_roles.py。无实盘，见 V87.md。
# 主检查后追加 --omit，逐一剔除BBOB正常成交买过的原股。
# B为V85合成、O原105、S结构、L为V86延续池。四位依次为广度、急跌、强市选股、反弹选股。
# 广度55/35%切换，10点早盘涨超3%且强度>1.10选最强，>0.88续持。弱市3/10日跌超3/5%
# 选早盘增长倍数>0.97的反弹股，最多8日。每侧40分钟，参与率5%。
import sys
from copy import copy
from itertools import product
import numpy as np
import pandas as pd
import main_core as core
import main_data as data
from historical_core import START, audit_one, assemble
from historical_data import ROOT, DEST, SOURCES

OUT = ROOT/"v87"


def combine(parts, mappings, key, width):
    defense = copy(parts[key[3]])
    defense.off = parts[key[0]].off
    decline = parts[key[1]]
    defense.trigger = defense.off & (decline.hits[3] | decline.hits[10])
    weak = defense.release(defense.selections(.97,1.5),8,0)
    attack = copy(parts[key[2]])
    attack.gates = dict(attack.gates,wide20=~defense.off)
    strong = attack.base()
    indices = mappings[key[2]]
    plan = np.full((len(weak),width+2),-1,dtype=np.int16)
    plan[:,-1] = 30
    plan[:,:-1] = np.where(defense.off,mappings[key[3]][weak[:,-2]],indices[strong[:,-2]])[:,None]
    for j,k in enumerate(indices[:-1]):
        plan[~defense.off,k] = indices[strong[~defense.off,j]]
    return plan


def study(year, lists, cache, days, start, stop):
    codes = list(dict.fromkeys(c for group in lists.values() for c in group))
    parts = {}
    mappings = {}
    flags = {}
    for label,group in lists.items():
        assert len(set(group))==105
        m = assemble(group,cache,days,stop)
        study = core.Release(m)
        study.initialize()
        parts[label] = study
        mappings[label] = np.array([0]+[codes.index(c)+1 for c in group]+[-1])
        flags[label+"_strong"] = ~study.off[start:]
        flags[label+"_drop"] = (study.hits[3]|study.hits[10])[start:]
        m.bars = m.bars[:,:31].copy()
    pd.DataFrame(flags,index=days[start:stop]).to_csv(OUT/f"flags{year}.csv")
    union = assemble(codes,cache,days,stop)
    if "--omit" in sys.argv:
        file = OUT/"BBOB"/f"{year}_100000_40_normal.csv"
        book = pd.read_csv(file,dtype={"code":str})
        traded = book.loc[(book.qty>0)&book.code.isin(lists["O"]),"code"].unique()
        rows = []
        for code in traded:
            changed = parts.copy()
            attack = copy(parts["O"])
            attack.mask = attack.mask.copy()
            attack.mask[:,attack.market.codes.index(code)] = False
            changed["O"] = attack
            plan = combine(changed,mappings,"BBOB",len(union.codes))
            assert not (plan[:,:-1]==union.codes.index(code)).any()
            for case in ("normal","adverse"):
                row = core.execute(union,plan,OUT/"omit"/code,40,.05,year,case)
                row.update(removed=code,ret=row[year])
                rows.append(row)
        return rows
    keys = sorted({"".join(k) for label in lists for k in product("B"+label,repeat=4)})
    rows = []
    for key in keys:
        plan = combine(parts,mappings,key,len(union.codes))
        if len(set(key))==1:
            idx = mappings[key[0]]
            original = core.fixed(parts[key[0]].market)
            assert np.array_equal(plan[:,list(idx[:-1])+[-2]],idx[original[:,:-1]])
        for case in ("normal","adverse"):
            row = core.execute(union,plan,OUT/key,40,.05,year,case)
            if year>=2022 and key in ("BBBB","LLLL","BBLB","LLBL") and case=="normal":
                name = dict(BBBB="combined",LLLL="blend",BBLB="combined_blend",LLBL="blend_combined")[key]
                file = f"{year}_100000_40_normal_nav.csv"
                assert (OUT/key/file).read_bytes()==(ROOT/"v86"/name/file).read_bytes()
            row.update(key=key,last=days[stop-1],sessions=stop-start,ret=row[year])
            rows.append(row)
    return rows


def run():
    OUT.mkdir(exist_ok=True)
    raw = pd.read_csv(ROOT/"v64/data/audit.csv",dtype={"code":str})
    original = raw.loc[raw.accepted,"code"].tolist()[1:]
    scores = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str}).set_index("code")
    ext = scores.loc[~scores.original].sort_index()
    assert len(ext)==173 and not set(original).intersection(ext.index)
    sources = {}
    for folder in SOURCES+[DEST]:
        for c in pd.read_csv(folder/"data/audit.csv",dtype={"code":str}).code.iloc[1:]:
            sources[c] = folder/"raw"
    calendar = pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
    days = calendar[calendar>=START]
    index = data.times(calendar)[-241*len(days):]
    cache = {}
    audit = []
    for c in ["510300",*original,*ext.index]:
        result = audit_one(c,sources.get(c),calendar,index)
        cache[c] = result[0]
        audit.append(result[1])
    checks = pd.DataFrame(audit).set_index("code")
    checks.to_csv(OUT/"audit.csv")
    rows = []
    for year in range(2021,2027):
        start = days.searchsorted(str(year))
        available = ext.loc[checks.loc[ext.index,"days"]>=start]
        stop = min(int(checks.loc[available.index,"days"].min()),days.searchsorted(str(year+1)))
        assert stop>start
        lists = {"O":original}
        for label,col in [("B","combined"),("S","structure")]:
            lists[label] = available.sort_values(col,ascending=False,kind="stable").index[:105].tolist()
        if year>=2022:
            f = pd.read_csv(ROOT/f"v86/selection{year}.csv",dtype={"code":str})
            assert set(f.code)==set(available.index)
            lists["L"] = f.sort_values(["blend","combined"],ascending=False,kind="stable").code[:105].tolist()
        pd.DataFrame(lists).to_csv(OUT/f"lists{year}.csv",index=False)
        rows.extend(study(year,lists,cache,days,start,stop))
        pd.DataFrame(rows).to_csv(OUT/("omitted.csv" if "--omit" in sys.argv else "results.csv"),index=False)
        print(year,len(rows),flush=True)


if __name__=="__main__":
    run()
