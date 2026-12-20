# 离线建池：python Stragety/Impulse/historical_data.py。追加 fetch 获取新股的免费行情并逐股检查。
# 仅按2020年日成交、年末指数与市值、三季度行业及业绩建池。不交易，见 V84.md。
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import sys

import numpy as np
import pandas as pd

import main_data as data

ROOT = data.ROOT
DEST = ROOT/"v84"
SOURCES = [ROOT/"v64", ROOT/"audit72"/"peer"]+[ROOT/"v73"/label for label in "CDEF"]


def pools():
    days = pd.read_csv(ROOT/"v64/data/calendar.csv").date
    dates = [day.replace("-", "") for day in days if day.startswith("2020-")]
    assert len(dates)==243
    amounts = {}
    for day in dates:
        frame = pd.read_parquet(DEST/f"daily/{day}.pq")
        assert frame.trade_date.astype(str).eq(day).all() and frame.ts_code.is_unique
        assert np.isfinite(frame.amount).all() and frame.amount.ge(0).all()
        frame.index = frame.ts_code.str[:6]
        amounts[day] = frame.amount
    daily = pd.DataFrame(amounts)
    stocks = daily.loc[(daily.iloc[:,0]>0) & (daily.iloc[:,-1]>0)]
    stocks = stocks.loc[stocks.index.map(data.primary)]
    ranks = pd.DataFrame({"turnover":stocks.sum(axis=1), "days":stocks.notna().sum(axis=1)})
    ranks.index.name="code"
    csi = (DEST/"csi.txt").read_text().split()
    assert len(set(csi))==len(csi)==300
    ranks["index300"] = ranks.index.isin(csi)
    sectors = pd.read_csv(ROOT/"industry72/industries.csv",dtype=str).set_index("code")
    ranks = ranks.join(sectors[["name","industry","label"]])
    cap = pd.read_csv(DEST/"cap.csv",dtype={"SECURITY_CODE":str}).set_index("SECURITY_CODE")
    assert cap.TRADE_DATE.str[:10].eq("2020-12-31").all() and cap.index.is_unique
    ranks = ranks.join(cap[["TOTAL_MARKET_CAP","CLOSE_PRICE","TOTAL_SHARES"]])
    close_error = (ranks.CLOSE_PRICE-frame.close.reindex(ranks.index)).abs()
    print("cap close mismatches",int((close_error>.001).sum()),flush=True)
    ranks.loc[close_error>.001, "TOTAL_MARKET_CAP"] = np.nan
    financial = pd.read_csv(DEST/"reports.csv",dtype={"SECURITY_CODE":str}).set_index("SECURITY_CODE")
    assert financial.REPORTDATE.str[:10].eq("2020-09-30").all() and financial.index.is_unique
    financial = financial.loc[financial.NOTICE_DATE.str[:10].between("2020-09-30","2020-12-31")]
    ranks = ranks.join(financial.drop(columns="REPORTDATE"))
    ranks = ranks.reset_index().sort_values(["turnover","code"], ascending=[False,True])
    ranks.to_csv(DEST/"ranking.csv",index=False)
    result = {}
    result["csi"] = ranks.loc[ranks.index300,"code"].tolist()
    result["turn105"] = ranks.code.head(105).tolist()
    result["turn30"] = result["turn105"][:30]
    result["turn50"] = result["turn105"][:50]
    result["csi105"] = result["csi"][:105]
    values = {"cap3":"TOTAL_MARKET_CAP", "sales3":"TOTAL_OPERATE_INCOME", "profit3":"PARENT_NETPROFIT"}
    for name, col in values.items():
        known = ranks.dropna(subset=[col,"industry"]).sort_values([col,"code"],ascending=[False,True])
        result[name] = known.groupby("industry").head(3).code.tolist()
    members = pd.DataFrame({name:pd.Series(codes) for name,codes in result.items()})
    path = DEST/"members.csv"
    if path.exists():
        assert path.read_text(encoding='utf-8').splitlines()==members.to_csv(index=False).splitlines()
    else:
        members.to_csv(path,index=False)
    print(len(ranks),ranks[["industry",*values.values()]].count().to_dict(),members.count().to_dict(),flush=True)
    return members


def prepare(members):
    seen = set()
    for path in SOURCES:
        seen.update(pd.read_csv(path/"data/audit.csv",dtype={"code":str}).code)
    codes = sorted(set(members.stack().dropna())-seen)
    data.RAW = DEST/"raw"
    data.DATA = DEST/"data"
    data.STOCKS = codes
    data.RAW.mkdir(exist_ok=True)
    print("new",len(codes),flush=True)
    with ThreadPoolExecutor(6) as workers:
        for i,code in enumerate(workers.map(data.download,codes)):
            if i%20==0:
                print(i,code,flush=True)
    data.prepare()


if __name__ == "__main__":
    members = pools()
    if "fetch" in sys.argv:
        prepare(members)
