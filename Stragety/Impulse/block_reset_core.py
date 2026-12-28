"""V234. Restart only at verified flat boundaries, with no new trading signals."""
from pathlib import Path
from tempfile import TemporaryDirectory
import numpy as np
import pandas as pd
from intraday_risk_core import account_window,drawdown
from main_data import ROOT
from paired_replay_core import simulate

CAPITAL = 50000.
CUTOFF = "2026-07-28"
SPLIT = "2023-12-21"


def settled(row):
    return row.targets==row.stranded==row.due==row.missing==0 and row.cash==row.nav>0


def base_for(pool,rule):
    source = ROOT/"v193"/pool/rule
    frames = {}
    for k in ("daily","minutes","orders","fills"):
        frames[k] = pd.read_csv(source/(k+".csv"),keep_default_na=False,dtype={"code":str},float_precision="round_trip")
    assert frames["daily"].day.equals(frames["minutes"].day)
    blocks = pd.read_csv(ROOT/"v198/blocks.csv",float_precision="round_trip")
    rows = blocks[(blocks.pool==pool)&(blocks.rule==rule)&(blocks.variant=="full")]
    assert len(rows)==52 and rows.events.sum()==59 and rows.end.iloc[-1]==CUTOFF
    assert rows["first"].iloc[0]=="2021-01-06" and rows["first"].is_monotonic_increasing
    assert all(a<b for a,b in zip(rows.end.iloc[:-1],rows["first"].iloc[1:],strict=True))
    assert SPLIT in rows.end.values
    return frames,rows


def verify(frames,base,block):
    for label,table in frames.items():
        ref = base[label]
        key = "date" if "date" in ref else "day"
        if key=="date":
            table = table.assign(date=table.date.dt.strftime("%Y-%m-%d"))
        expected = ref[ref[key].between(block.first,block.end)].reset_index(drop=True)
        pd.testing.assert_frame_equal(table,expected,check_dtype=False,check_exact=True)
    assert len(frames["daily"])==block.days
    last = frames["daily"].iloc[-1]
    assert settled(last) and abs(last.cash-block.cash)<1e-6


def measure(inputs,folder,frames):
    m = inputs.market
    daily = frames["daily"].set_index("day")
    ticks = frames["minutes"].set_index("day")
    assert daily.index.equals(ticks.index)
    for k,table in frames.items():
        table.to_csv(folder/(k+".csv"),index=False)
    goals = pd.DataFrame([s.split() if s else ["cash"]*5 for s in ticks.picks],index=daily.index)
    offset = m.days.get_loc(daily.index[0])-m.days.get_loc("2021-01-04")
    grid = inputs.grid[offset:offset+len(goals)]
    arrays,check = account_window(m.pool,inputs.cache,inputs.marks,m.days,grid,folder,goals,CAPITAL)
    nav = np.r_[CAPITAL,arrays["nav"]]
    np.testing.assert_allclose(nav[241::241],daily.nav,atol=1e-6,rtol=0)
    np.testing.assert_allclose(check.close,daily.nav,atol=1e-6,rtol=0)
    final = daily.iloc[-1]
    return dict(flat=settled(final),cash=final.cash,due=final.due,equity=final.nav,dd=drawdown(nav)[3],
                pnl=final.nav-CAPITAL,missing=daily.missing.sum(),stranded=daily.stranded.sum(),
                orders=ticks.orders.sum(),fills=ticks.fills.sum(),cost=ticks.fees.sum())


def restart(inputs,rule,root):
    m = inputs.market
    base,blocks = base_for(m.pool,rule)
    daily = base["daily"].set_index("day")
    results = []
    last = None
    for block in blocks.itertuples():
        i = daily.index.get_loc(block.first)
        if i==0:
            assert last is None
            opening = CAPITAL
        else:
            gap = daily.loc[last:].loc[lambda t:t.index<block.first]
            assert len(gap)>0 and all(settled(r) for r in gap.itertuples())
            assert gap.cash.nunique()==1
            opening = float(daily.cash.iloc[i-1])
        assert abs(opening-block.opening)<1e-6
        dest = root/m.pool/rule/block.first
        dest.mkdir(exist_ok=True,parents=True)
        with TemporaryDirectory(dir=dest) as tmp:
            prior = simulate(Path(tmp)/"base.db",m,rule,block.first,capital=opening,through=block.end)
            verify(prior,base,block)
            current = simulate(Path(tmp)/"fixed.db",m,rule,block.first,capital=CAPITAL,through=block.end)
        fields = ["day","mode","left","picks","positive","decide","exposure"]
        pd.testing.assert_frame_equal(prior["minutes"][fields],current["minutes"][fields],check_exact=True)
        if opening==CAPITAL:
            for k in prior:
                pd.testing.assert_frame_equal(prior[k],current[k],check_exact=True)
        t = current["minutes"]
        fresh = t[((t["mode"]=="dip")&(t.left==11))|((t["mode"]=="jump")&(t.left==2))]
        assert fresh.day.tolist()==block.names.split() and len(fresh)==block.events
        kind = fresh["mode"].iloc[0] if len(fresh)==1 else "multi"
        stage = "early" if block.end<=SPLIT else "recent"
        if stage=="recent":
            assert block.first>SPLIT
        stats = measure(inputs,dest,current)
        results.append(dict(pool=m.pool,rule=rule,first=block.first,end=block.end,stage=stage,kind=kind,
                            days=block.days,events=block.events,opening=opening,prior_gain=block.gain,
                            prior_missing=prior["daily"].missing.sum(),**stats))
        last = block.end
    return results


def contribution(delta):
    ordered = delta.sort_values(ascending=False)
    total = ordered.sum()
    leave = total-ordered.iloc[:3].sum()
    count = 0 if total<=0 else int(np.argmax((ordered.cumsum().to_numpy()>=total-1e-8)))+1
    return dict(n=len(delta),wins=int((delta>1e-8).sum()),ties=int((delta.abs()<=1e-8).sum()),net=total,
                mean=ordered.mean(),median=ordered.median(),best=ordered.index[0],best_diff=ordered.iloc[0],
                worst=ordered.index[-1],worst_diff=ordered.iloc[-1],without_three=leave,lose_lead=count)
