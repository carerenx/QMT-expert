"""Historical audit and common market window for V211 and V212."""
from pathlib import Path
import pandas as pd
import main_data as data
from historical_data import DEST,SOURCES
from historical_core import START,audit_one
from selection_core import calendar,assemble_pool

ROOT = data.ROOT
FIRST = "2021-01-06"
LAST = "2025-03-03"
LABELS = ("turnover","original","combined","turn7")


def members(pool):
    if pool=="turnover":
        locked = pd.read_csv(Path(__file__).with_name("V210_pools.csv"),dtype=str)
        pd.testing.assert_frame_equal(locked,pd.read_csv(ROOT/"v210/pools.csv",dtype=str))
        return sorted(locked[pool].tolist())
    return pd.read_csv(ROOT/"v157/members.csv",dtype=str)[pool].dropna().tolist()


def market(pool,output):
    return checked_market(pool,output,members(pool))


def checked_market(pool,output,codes):
    assert len(codes)==len(set(codes))==105
    full = calendar()
    dates = full[(full>=START)&(full<=LAST)]
    assert len(dates)==1088 and str(dates[-1].date())==LAST
    times = data.times(full)
    index = times[(times>=dates[0])&(times<dates[-1]+pd.Timedelta(days=1))]
    assert len(index)==len(dates)*241
    folders = {}
    for source in SOURCES+[DEST]:
        for c in pd.read_csv(source/"data/audit.csv",dtype={"code":str}).code.tolist()[1:]:
            folders[c] = source/"raw"
    files = [ROOT/"v85/audit.csv"]+[ROOT/"v193/checks"/p/"audit.csv" for p in LABELS[1:]]
    history = pd.concat([pd.read_csv(f,dtype={"code":str}) for f in files])
    prior = history.groupby("code")[["last"]].min()
    assert prior.loc[codes,"last"].ge(LAST).all()
    marks = {}
    cache = {}
    audit = []
    old = data.RAW
    try:
        for c in ["510300"]+codes:
            values,check = audit_one(c,folders.get(c),full,index,marks=marks,through=LAST)
            cache[c] = values
            audit.append(check)
    finally:
        data.RAW = old
    frame = pd.DataFrame(audit)
    frame.to_csv(output/pool/"audit.csv",index=False)
    assert frame.days.eq(len(dates)).all() and frame.reason.eq("").all()
    grid = index.to_numpy().reshape(-1,241)[dates.get_loc(FIRST):]
    return assemble_pool(pool,codes,cache,dates),cache,marks,grid
