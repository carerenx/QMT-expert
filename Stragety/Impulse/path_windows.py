"""Checked original/external comparison windows for strong-market studies."""
import pandas as pd
import main_core as core
import main_data as data
from historical_core import START, audit_one, assemble
from historical_data import ROOT, DEST, SOURCES


def windows(folder_out):
    scores = pd.read_csv(ROOT/"v85/scores.csv",dtype={"code":str}).set_index("code")
    ext = scores.loc[~scores.original].sort_index()
    original = pd.read_csv(ROOT/"v87/lists2021.csv",dtype=str).O.tolist()
    assert len(ext)==173 and not set(original)&set(ext.index)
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
    checks.to_csv(folder_out/"audit.csv")
    for year in range(2021,2027):
        start = days.searchsorted(str(year))
        available = ext.index[checks.loc[ext.index,"days"]>=start]
        stop = min(int(checks.loc[available,"days"].min()),days.searchsorted(str(year+1)))
        assert stop>start+10
        base = pd.read_csv(ROOT/f"v87/lists{year}.csv",dtype=str).B.tolist()
        external = base+sorted(set(available)-set(base))
        b = assemble(base,cache,days,stop)
        weak = core.Release(b)
        weak.initialize()
        gate = ~weak.off
        fixed = weak.release(weak.selections(.97,1.5),8,0)
        del weak,b
        for label,group in [("original",original),("external",external)]:
            yield year, base, group, label, cache, days, stop, fixed, gate
