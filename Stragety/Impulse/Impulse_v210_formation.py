# 日线建池诊断 python Stragety/Impulse/Impulse_v210_formation.py。无交易、买卖或下载，见V210.md。
# 2020年末按近20日万元容量、全年或近期成交额各取沪深300内98、外7。另取全主板容量前105。
# 对比V85合成与V144补七。仅查未来原池目标是否在名单内，不能据此估算新池成交或收益。
from pathlib import Path
import numpy as np
import pandas as pd
from historical_data import DEST,SOURCES
from main_data import ROOT
from selection_core import features_2020,calendar,score_2020

OUT = ROOT/"v210"
HERE = Path(__file__).resolve().parent


def calculate(universe,prices,volume,amount):
    assert prices.index.equals(universe.index) and prices.gt(0).all() and np.isfinite(prices).all()
    assert amount.index.equals(volume.index) and len(amount)==20
    assert amount.columns.equals(volume.columns) and amount.columns.equals(prices.index)
    assert volume.index.is_monotonic_increasing and volume.index.is_unique
    assert volume.index[-1]=="20201231" and volume.index[0]>="20200101"
    assert np.isfinite(volume.to_numpy()).all() and np.isfinite(amount.to_numpy()).all()
    assert volume.min().min()>=0 and amount.min().min()>=0
    q = universe[["turnover","index300"]].copy()
    q["need"] = np.floor(100/prices+1e-9).clip(lower=1)*10000
    q["capacity"] = volume.median()/240/q.need
    q["recent"] = amount.median()
    q["close"] = prices
    return q


def features():
    base = features_2020()
    dates = calendar()
    labels = dates[dates.year==2020][-20:].strftime("%Y%m%d").tolist()
    shares = {}
    amounts = {}
    for stamp in labels:
        data = pd.read_parquet(DEST/"daily"/(stamp+".pq"))
        assert data.trade_date.astype(str).eq(stamp).all()
        data.index = data.ts_code.str[:6]
        assert data.index.is_unique
        subset = data[data.index.isin(base.index)]
        assert subset[["vol","amount","close"]].notna().all().all()
        quotes = data.reindex(base.index)
        shares[stamp] = quotes.vol.fillna(0)*100
        amounts[stamp] = quotes.amount.fillna(0)*1000
    volume = pd.DataFrame(shares).T
    amount = pd.DataFrame(amounts).T
    avg = amount/volume.where(volume>0)
    checks = avg.iloc[-1]
    active = checks.notna()
    assert active.sum()>2800 and checks[active].between(quotes.low[active]-.02,quotes.high[active]+.02).all()
    return calculate(base,quotes.close,volume,amount),score_2020(base).index.tolist()


def choose(table,key,quota=True):
    ranked = table.sort_index().sort_values(key,ascending=False,kind="stable")
    if not quota:
        return ranked.index[:105].tolist()
    return ranked[ranked.index300].index[:98].tolist()+ranked[~ranked.index300].index[:7].tolist()


def build(q,combined):
    results = {key:choose(q,key) for key in ("capacity","turnover","recent")}
    results["open_capacity"] = choose(q,"capacity",False)
    results["combined"] = combined[:105]
    results["turn7"] = combined[:98]+results["turnover"][98:]
    members = pd.DataFrame(results)
    assert len(members)==105 and members.nunique().eq(105).all()
    return members


def check_units(members):
    folders = {}
    for src in SOURCES+[DEST]:
        names = pd.read_csv(src/"data/audit.csv",dtype={"code":str}).code.tolist()[1:]
        for code in names:
            folders[code] = src/"raw"
    coverage = []
    for label,group in members.items():
        for code in group:
            present = code in folders and (folders[code]/(code+".pq")).exists()
            coverage.append(dict(label=label,code=code,file_present=present))
    pd.DataFrame(coverage).to_csv(OUT/"files.csv",index=False)
    daily = pd.read_parquet(DEST/"daily/20201231.pq")
    daily.index = daily.ts_code.str[:6]
    check = []
    for code in pd.read_csv(HERE/"original105.csv",dtype=str).code:
        bars = pd.read_parquet(folders[code]/(code+".pq"),
                               filters=[("timestamp",">=",pd.Timestamp("2020-12-31")),
                                        ("timestamp","<",pd.Timestamp("2021-01-01"))])
        assert len(bars)==241 and bars.timestamp.is_unique
        raw = daily.loc[code]
        check.append(dict(code=code,minute_shares=bars.volume.sum(),day_shares=raw.vol*100,
                          minute_amount=bars.turnover.sum(),day_amount=raw.amount*1000))
    evidence = pd.DataFrame(check)
    evidence.to_csv(OUT/"units.csv",index=False)
    for field in ("shares","amount"):
        ratio = evidence["minute_"+field]/evidence["day_"+field]
        assert ratio.between(.98,1.02).all(),(field,ratio.describe())


def assess(q,members):
    expected = pd.read_csv(ROOT/"v157/members.csv",dtype=str)
    for label in ("turn7","combined"):
        assert set(expected[label].dropna())==set(members[label])
    pool = set(pd.read_csv(HERE/"original105.csv",dtype=str).code)
    assert len(pool)==105 and pool==set(expected.original.dropna())
    paths = pd.read_csv(ROOT/"v195/targets.csv",dtype=str)
    goals = paths[(paths.pool=="original")&(paths.variant=="full")].copy()
    assert len(goals)==60 and goals.day.min()=="2021-01-06"
    fills = pd.read_csv(ROOT/"v193/original/strict/fills.csv",dtype={"code":str})
    bought = set(fills[fills.qty>0].code)
    assert bought<=pool
    rows = []
    details = []
    for col in members:
        selected = set(members[col])
        overlap = selected&pool
        total = 0
        complete = 0
        counts = dict(dip=0,jump=0)
        for event in goals.itertuples():
            picks = set(event.picks.split())
            assert len(picks)==5 and picks<=pool
            hit = len(picks&selected)
            total += hit
            complete += int(hit==5)
            counts[event.mode] += hit
            details.append(dict(label=col,day=event.day,mode=event.mode,included=hit,
                                absent=" ".join(sorted(picks-selected))))
        rows.append(dict(label=col,overlap=len(overlap),targets=total,full=complete,**counts,
                         bought=len(bought&selected),all_bought=len(bought),index300=q.loc[members[col],"index300"].sum()))
    q["original"] = q.index.isin(pool)
    q.to_csv(OUT/"features.csv")
    pd.DataFrame(details).to_csv(OUT/"coverage.csv",index=False)
    return pd.DataFrame(rows)


if __name__=="__main__":
    if not __debug__:
        raise RuntimeError("assertions required")
    OUT.mkdir(exist_ok=True,parents=True)
    table,combined = features()
    selected = build(table,combined)
    pd.testing.assert_frame_equal(selected,pd.read_csv(HERE/"V210_pools.csv",dtype=str))
    selected.to_csv(OUT/"pools.csv",index=False)
    check_units(selected)
    result = assess(table,selected)
    result.to_csv(OUT/"summary.csv",index=False)
    print(result.to_string(index=False))
