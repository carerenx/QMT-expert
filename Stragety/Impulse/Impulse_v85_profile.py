# 离线复核：python Stragety/Impulse/Impulse_v85_profile.py。无实盘。详见 V85.md。
# 2020年指数内成交额、行业成交额排名、相关性和趋势、行业相对收益、突破与急跌后表现分组取前105。
# 合成分另排除原始108股，外部合成池逐年重启。每组另排除原105股重选。V72 10点广度55/35%切换，强市涨超3%、强度>1.10，续持>0.88。
# 弱市3/10日跌超3/5%选早盘增长倍数>0.97的反弹股，持至多8天。每侧40分钟，参与率5%。
# 同期随机对照：先运行主检查，再追加 --control，2021、2022、2024各50组。
import sys
import numpy as np
import pandas as pd
import main_core as core
import main_data as data
from historical_data import ROOT, DEST, SOURCES
from historical_core import START, audit_one, assemble

OUT = ROOT/"v85"
STRUCT = ["turnover","liquidity_rank","corr"]
BEHAV = ["trend","relative","breakout","rebound"]


def features():
    f = pd.read_csv(DEST/"ranking.csv", dtype={"code":str,"industry":str}).set_index("code")
    f = f[["name","industry","label","index300","turnover","days","TOTAL_MARKET_CAP"]].copy()
    raw = pd.read_csv(ROOT/"v64/data/audit.csv", dtype={"code":str})
    original = raw.loc[raw.accepted,"code"].tolist()[1:]
    f["original"] = f.index.isin(original)
    assert len(f)==2860 and f.original.sum()==105 and f.index300.sum()==271
    calendar = pd.read_csv(ROOT/"v64/data/calendar.csv").date
    frames = []
    for day in calendar[calendar.str.startswith("2020-")]:
        df = pd.read_parquet(DEST/"daily"/(day.replace("-","")+".pq"))
        assert df.trade_date.astype(str).eq(day.replace("-","")).all()
        df.index = df.ts_code.str[:6]
        frames.append(df.reindex(f.index))
    assert len(frames)==243
    close = pd.DataFrame([x.close for x in frames]).reset_index(drop=True)
    base = pd.DataFrame([x.pre_close for x in frames]).reset_index(drop=True)
    ret = (close/base-1).iloc[1:].fillna(0).reset_index(drop=True)
    assert len(ret)==242 and np.isfinite(ret).all().all() and ret.std().min()>0
    whole = ret.mean(axis=1)
    path = (1+ret).cumprod()
    f["turnover"] *= .00001
    f["liquidity_rank"] = f.groupby("industry").turnover.rank(pct=True)
    f["corr"] = ret.corrwith(whole)
    f["trend"] = (path.iloc[19:]>path.rolling(20).mean().iloc[19:]).mean()
    f["growth"] = path.iloc[-1]-1
    f["relative"] = f.growth-f.groupby("industry").growth.transform("median")
    f["vol"] = ret.std()
    forward = path.shift(-5)/path-1
    alpha = forward.sub(forward.mean(axis=1), axis=0)
    for name, mask in {"breakout":path>path.shift().rolling(20).max(), "rebound":path/path.shift(5)<.92}.items():
        sample = alpha.where(mask)
        f[name+"_n"] = sample.count()
        f[name] = sample.sum()/(5+sample.count())
    return f, original


def classify(x, y, folds):
    scores = np.zeros(len(y))
    for k in range(5):
        train = folds!=k
        b = np.zeros(x.shape[1])
        for _ in range(30):
            prob = 1/(1+np.exp(-x[train]@b))
            penalty = np.eye(len(b))*2
            penalty[0,0] = 0
            h = (x[train].T*(prob*(1-prob)))@x[train]+penalty
            step = np.linalg.solve(h, x[train].T@(prob-y[train])+penalty@b)
            b -= step
            if np.linalg.norm(step)<1e-9:
                break
        scores[~train] = x[~train]@b
    return scores


def select(f):
    q = f[f.index300].sort_index().copy()
    ranks = q[STRUCT+BEHAV].rank(pct=True)
    assert ranks.notna().all().all()
    q["structure"] = ranks[STRUCT].mean(axis=1)
    q["behavior"] = ranks[BEHAV].mean(axis=1)
    q["combined"] = (q.structure+q.behavior)/2
    stats = []
    groups = dict(all=f, index=q)
    for name,g in groups.items():
        for col in STRUCT+BEHAV+["growth","vol","TOTAL_MARKET_CAP","breakout_n","rebound_n"]:
            left = g.loc[g.original,col].dropna()
            right = g.loc[~g.original,col].dropna()
            stats.append(dict(universe=name, feature=col, original=left.median(), other=right.median(),
                              left_n=len(left), right_n=len(right),
                              percentile=(g[col].rank(pct=True)[g.original]).mean()))
    pd.DataFrame(stats).to_csv(OUT/"profile.csv", index=False)
    sets = {}
    labels = q.original.to_numpy().astype(int)
    rng = np.random.default_rng(85001)
    folds = np.zeros(len(q),dtype=int)
    for value in (0,1):
        ids = rng.permutation(np.flatnonzero(labels==value))
        folds[ids] = np.arange(len(ids))%5
    reports = []
    for name,cols in {"structure":STRUCT,"behavior":BEHAV,"combined":STRUCT+BEHAV}.items():
        sorted_q = q.sort_values(name, ascending=False, kind="stable")
        sets[name] = sorted_q.index[:105].tolist()
        sets[name+"_external"] = sorted_q.index[~sorted_q.original][:105].tolist()
        x = np.column_stack([np.ones(len(q)), (ranks[cols]-.5)*3.46])
        score = classify(x,labels,folds)
        q[name+"_oof"] = score
        pair = score[labels==1,None]-score[labels==0]
        reports.append(dict(model=name, auc=(pair>0).mean()+.5*(pair==0).mean(),
                            oof_hits=int(labels[np.argsort(-score)[:105]].sum()),
                            hits=int(sorted_q.head(105).original.sum())))
    initial = pd.read_csv(ROOT/"v64/data/audit.csv", dtype={"code":str}).code
    ordered = q.sort_values("combined", ascending=False, kind="stable")
    sets["excluding108"] = ordered.index[~ordered.index.isin(initial)][:105].tolist()
    q["fold"] = folds
    q.to_csv(OUT/"scores.csv")
    pd.DataFrame(reports).to_csv(OUT/"classification.csv", index=False)
    pd.DataFrame(sets).to_csv(OUT/"members.csv", index=False)
    print(reports,flush=True)
    return sets


def replay(sets, original):
    folders = {}
    for src in SOURCES+[DEST]:
        names = pd.read_csv(src/"data/audit.csv",dtype={"code":str}).code.tolist()[1:]
        folders.update({name:src/"raw" for name in names})
    calendar = pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
    days = calendar[calendar>=START]
    index = data.times(calendar)[-241*len(days):]
    cache = {}
    rows = []
    tests = "--control" in sys.argv
    if tests:
        scores = pd.read_csv(OUT/"scores.csv", dtype={"code":str})
        external = scores.loc[~scores.original,"code"].tolist()
    universe = external if tests else sorted(set(original+sum(sets.values(),[])))
    for code in ["510300"]+universe:
        checked = audit_one(code,folders.get(code),calendar,index)
        cache[code] = checked[0]
        rows.append(checked[1])
    audit = pd.DataFrame(rows).set_index("code")
    if tests:
        audit.to_csv(OUT/"control_audit.csv")
        controls(sets,external,cache,days,audit)
        return
    audit.to_csv(OUT/"audit.csv")
    jobs = {}
    for name,codes in sets.items():
        starts = range(2021,2027) if name in ("combined_external","excluding108") else (2021,2024)
        for year in starts:
            start = days.searchsorted(str(year))
            eligible = [c for c in codes if audit.loc[c,"days"]>=start]
            if year==2021:
                assert len(eligible)==105
            stop = int(audit.loc[eligible,"days"].min())
            assert stop>start
            jobs[name,year,stop] = eligible
            jobs["original",year,stop] = original
    results = []
    for key,codes in jobs.items():
        name = key[0]
        year = key[1]
        stop = key[2]
        m = assemble(codes,cache,days,stop)
        plan = core.fixed(m)
        folder = OUT/(name+"_"+m.days[-1].strftime("%Y%m%d"))
        for case in ("normal","adverse"):
            row = core.execute(m,plan,folder,40,.05,year,case)
            row.update(pool=name, n=len(codes), last=m.days[-1], days=stop-days.searchsorted(str(year)),
                       overlap=len(set(codes)&set(original)), codes=" ".join(codes))
            results.append(row)
        print(name,year,stop,flush=True)
        del m
    pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)


def controls(sets, external, cache, days, audit):
    rng = np.random.default_rng(85002)
    ranked = [name for name in sets if name.endswith("_external")]
    rows = []
    for year in [2021,2022,2024]:
        start = days.searchsorted(str(year))
        available = [c for c in external if audit.loc[c,"days"]>=start]
        stop = int(audit.loc[available,"days"].min())
        candidates = {name:[c for c in sets[name] if c in available] for name in ranked}
        size = len(candidates["combined_external"])
        assert all(len(c)==size for c in candidates.values())
        for i in range(50):
            candidates["random"+str(i)] = rng.choice(available,size,replace=False).tolist()
        for label,codes in candidates.items():
            m = assemble(codes,cache,days,stop)
            plan = core.fixed(m)
            nav = core.replay(m,plan,year,100000,40,"normal",return_curve=True,execution="directional")
            wealth = np.r_[100000,nav]
            rows.append(dict(year=year,last=nav.index[-1],name=label,n=size,ret=wealth[-1]/100000-1,
                             dd=(wealth/np.maximum.accumulate(wealth)-1).min(), codes=" ".join(codes)))
            del m
        print("control",year,days[stop-1],flush=True)
    pd.DataFrame(rows).to_csv(OUT/"controls.csv",index=False)


if __name__=="__main__":
    OUT.mkdir(exist_ok=True)
    study = features()
    study[0].to_csv(OUT/"features.csv")
    replay(select(study[0]),study[1])
