# 离线回测：python Stragety/Impulse/Impulse_v84_historical.py，建池见 historical_data.py，详见 V84.md。无实盘。
# 2020年末指数、成交额和行业前三构建固定主板池，先逐股核验分钟数据，完整池截止首个缺口前。
# 沿用V72，10点20日广度55/35%切换。突破早盘涨超3%、相对强度超1.10，续持须>0.88。
# 弱市3/10日跌超3/5%后按反弹分持最多8日。十万元无杠杆，先卖后买，每侧40分钟、5%参与。
# 补充检查：上述命令加 --restore，三只原始剔除股逐一恢复，使用108股共同覆盖的区间。
import sys
from historical_core import audit_one, assemble

import pandas as pd

import main_core as core
import main_data as data
from historical_data import ROOT, DEST, SOURCES

START = "2020-09-01"
END = "2026-08-06"
OUT = DEST/"backtest"


def run():
    OUT.mkdir(parents=True,exist_ok=True)
    members = pd.read_csv(DEST/"members.csv",dtype=str)
    sets = {name:members[name].dropna().tolist() for name in members}
    folders = {}
    for src in SOURCES:
        for c in pd.read_csv(src/"data/audit.csv",dtype={"code":str}).code.tolist()[1:]:
            assert c not in folders
            folders[c] = src/"raw"
    orig = pd.read_csv(ROOT/"v64/data/audit.csv",dtype={"code":str})
    origin = orig.loc[orig.accepted,"code"].tolist()[1:]
    if "--restore" in sys.argv:
        restore(origin,folders)
        return
    sets["original"] = origin
    sets["intersection"] = [c for c in sets["turn105"] if c in origin]
    sets["outside"] = [c for c in sets["turn105"] if c not in origin]
    calendar = pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
    days = calendar[calendar>=START]
    index = data.times(calendar)[-241*len(days):]
    cache = {}
    audit = []
    for k, code in enumerate(["510300"]+sorted(set(sum(sets.values(),[])))):
        try:
            checked = audit_one(code, folders.get(code,DEST/"raw"),calendar,index)
            cache[code] = checked[0]
            audit.append(checked[1])
        except (AssertionError, FileNotFoundError, KeyError, ValueError) as error:
            audit.append(dict(code=code, days=0, reason=str(error)))
            print("failed",code,error,flush=True)
        if k%50==0:
            print("audit",k,flush=True)
    report = pd.DataFrame(audit).set_index("code")
    report.to_csv(OUT/"audit.csv")
    assert report.loc[["510300"]+origin,"days"].min()==len(days)
    coverage = []
    tasks = {}
    for name,codes in sets.items():
        sizes = report.loc[codes,"days"]
        stop = int(sizes.min())
        passed = sizes[sizes==len(days)].index.tolist()
        coverage.append(dict(name=name, n=len(codes), overlap=len(set(codes)&set(origin)),
                             last=days[stop-1] if stop else "", complete=len(passed),
                             first_gap=" ".join(sizes[sizes==stop].index) if stop<len(days) else "",
                             missing=" ".join(sizes[sizes<len(days)].index)))
        if name in ("intersection","outside"):
            shared_stop = int(report.loc[sets["turn105"], "days"].min())
            tasks[name,shared_stop] = codes
        if stop>days.searchsorted("2021"):
            tasks[name,stop] = codes
            tasks["original",stop] = origin
        if stop<len(days) and passed:
            tasks[name+"_subset",len(days)] = passed
    pd.DataFrame(coverage).to_csv(OUT/"coverage.csv",index=False)
    results = []
    for key,codes in tasks.items():
        name = key[0]
        stop = key[1]
        m = assemble(codes,cache,days,stop)
        plan = core.fixed(m)
        folder = OUT/(name+"_"+m.days[-1].strftime("%Y%m%d"))
        for year in [2021,2024]:
            if stop-days.searchsorted(str(year))<60:
                continue
            for scenario in ["normal","adverse"]:
                row = core.execute(m,plan,folder,40,.05,year,scenario)
                row.update(pool=name, n=len(codes), last=m.days[-1], codes=" ".join(codes))
                results.append(row)
        print(name,len(codes),str(m.days[-1].date()),flush=True)
        pd.DataFrame(results).to_csv(OUT/"results.csv",index=False)
        del m


def restore(origin, folders):
    original = pd.read_csv(ROOT/"v64/data/audit.csv",dtype={"code":str}).code.tolist()[1:]
    excluded = [c for c in original if c not in origin]
    assert set(excluded)=={"600837","000977","600745"}
    calendar = pd.DatetimeIndex(pd.read_csv(ROOT/"v64/data/calendar.csv",parse_dates=["date"]).date)
    days = calendar[calendar>=START]
    index = data.times(calendar)[-241*len(days):]
    cache = {}
    for code in ["510300"]+original:
        cache[code] = audit_one(code,folders.get(code),calendar,index)[0]
    stop = min(len(x["close"]) for x in cache.values())
    assert days[stop-1]==pd.Timestamp("2025-03-03")
    results = []
    for mask in range(8):
        extra = [c for i,c in enumerate(excluded) if mask & (1<<i)]
        codes = [c for c in original if c in origin or c in extra]
        m = assemble(codes,cache,days,stop)
        plan = core.fixed(m)
        folder = OUT/f"restore{mask}"
        for year in (2021,2024):
            for case in ("normal","adverse"):
                row = core.execute(m,plan,folder,40,.05,year,case)
                row.update(mask=mask,extra=" ".join(extra),n=len(codes))
                results.append(row)
        if mask==0:
            for file in folder.glob("*.csv"):
                assert file.read_bytes()==(OUT/"original_20250303"/file.name).read_bytes()
        del m
    table = pd.DataFrame(results)
    table.to_csv(OUT/"restore.csv",index=False)
    print(table.query("year==2021 and scenario=='normal'")[["extra","cagr","drawdown"]])


if __name__=="__main__":
    run()
