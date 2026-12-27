"""Validated market windows for fixed historical lists. See V84.md and V85.md."""
import json
from types import SimpleNamespace

import numpy as np
import pandas as pd

import main_data as data
from historical_data import ROOT, DEST, SOURCES

START = "2020-09-01"
END = "2026-08-06"


def audit_one(code, folder, calendar, index, marks=None, *, through=None):
    start = calendar.searchsorted(START)
    days = calendar[start:]
    if through is not None:
        assert START<=through<=END and through in days
        days = days[:days.get_loc(through)+1]
        assert len(index)==241*len(days) and index[-1].normalize()==days[-1]
    if code == "510300":
        source = ROOT/"v64/data"
        d = pd.read_parquet(source/"510300.pq")
        d = d.loc[(d.timestamp >= days[0]) & (d.timestamp < days[-1]+pd.Timedelta(days=1))]
        fund = pd.read_csv(source/"actions.csv",dtype={"code":str})
        actions = [(x.code,x.date,x.cash,x.split,x.payment) for x in fund[fund.code==code].itertuples()]
    else:
        assert data.primary(code)
        data.RAW = folder
        d = pd.read_parquet(folder/(code+".pq"), filters=[("timestamp",">=",days[0]),
                            ("timestamp","<",days[-1]+pd.Timedelta(days=1))])
        raw = json.loads((folder/(code+".json")).read_bytes())
        ref = pd.DataFrame([x for x in raw if START<=x["day"]<=END])
        ref.index = pd.to_datetime(ref.day)
        ref = ref.reindex(days)
        actions = list(data.events(code,calendar))
    # Exclude the first failed session and everything after it. Never fill a gap.
    length = min(len(d),len(index))
    mismatch = np.flatnonzero(d.timestamp.iloc[:length].to_numpy()!=index[:length].to_numpy())
    n = int(mismatch[0] if len(mismatch) else length)//241
    reason = "timestamps" if n<len(days) else ""
    assert n>0, "no initial coverage"
    a = data.check(d.iloc[:241*n].set_index("timestamp"), code, index[:241*n])
    close = a[:,-1,3]
    splits = np.ones(n)
    cash = np.zeros(n)
    payments = np.zeros(n, dtype=int)
    for item in actions:
        if item[1]<START or item[1]>str(days[n-1].date()):
            continue
        i = days.get_loc(item[1])
        assert cash[i]==0 and splits[i]==1
        cash[i] = item[2]
        splits[i] = item[3]
        payments[i] = days.get_loc(item[4])
    prev = np.roll(close,1)
    prev[0] = close[0]
    reference = (prev-cash)/splits
    # Documented rights offering and restructuring during pre-warm only.
    # No position exists on either day. Use the published ex-date price base.
    special = {"000728":("20201022",9.36), "600179":("20201207",5.09)}
    if code in special:
        day = special[code][0]
        i = days.get_loc(pd.Timestamp(day))
        daily = pd.read_parquet(DEST/"daily"/(day+".pq"))
        quote = daily.loc[daily.ts_code.str[:6]==code].iloc[0]
        assert i<n and days[i].year==2020
        assert np.isclose(quote.close,close[i]) and np.isclose(quote.pre_close,special[code][1])
        reference[i] = quote.pre_close
    volume = a[:,:,4].sum(axis=1)
    if code!="510300":
        day_close = ref.close.to_numpy(dtype=float)[:n]
        day_volume = ref.volume.to_numpy(dtype=float)[:n]
        traded = volume>0
        failures = {
            "daily close":traded & ~(np.abs(close-day_close)<.0001),
            "halt":~traded & ((np.abs(close-prev)>.0001) | (np.nan_to_num(day_volume)>0)),
            "price or action":np.abs(close-reference)>reference*.1+.011
        }
        for label, flags in failures.items():
            bad = np.flatnonzero(flags[:n])
            if len(bad):
                n = int(bad[0])
                reason = label
        assert n>0, reason
        valid = traded[:n]
        assert abs(np.median(volume[:n][valid]/day_volume[:n][valid])-1)<.001, "volume"
    if marks is not None:
        marks[code] = dict(price=a[:n,:,3].copy(),traded=a[:n,:,4]>0,full_volume=volume[:n].copy())
    bars = a[:n,:115].copy()
    div = cash[:n] if code=="510300" else .8*cash[:n]
    values = dict(bars=bars, close=close[:n].copy(), split=splits[:n], div=div,
                  pay=payments[:n], reference=reference[:n], amount=a[:n,:,5].sum(axis=1))
    summary = dict(code=code, days=n, last=days[n-1], reason=reason,
                   halted=int((volume[:n]==0).sum()), first_bad=days[n] if n<len(days) else "")
    return values, summary


def assemble(codes, cache, days, stop):
    order = ["510300"]+list(codes)
    assert len(set(order)) == len(order)
    assert all(len(cache[code]["close"])>=stop for code in order)
    m = SimpleNamespace(codes=order, days=days[:stop])
    for field in cache["510300"]:
        axis = 2 if field=="bars" else 1
        setattr(m,field,np.stack([cache[c][field][:stop] for c in order],axis=axis))
    m.adjusted = pd.DataFrame(m.close/m.reference).cumprod()
    m.amount = pd.DataFrame(m.amount)
    m.levies = np.full((stop,2,len(order)),.00002)
    m.levies[:,1] += np.where(m.days<"2023-08-28",.001,.0005)[:,None]
    m.levies[:,:,0] = 0
    return m
