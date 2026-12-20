# 离线数据准备：python Stragety/Impulse/main_data.py fetch 下载免费源，省略 fetch 验证并隔离。无交易入口。见 V64.md。
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[2]/"output"/"impulse"
OUT = ROOT/"v64"
RAW = OUT/"raw"
DATA = OUT/"data"
FUNDS = ["510300"]
STOCKS = """
600519 000858 000568 600809 600887 603288 000333 000651 600690 002714 600600 600438
601318 600036 000001 601166 600030 600837 601688 600000 601398 601288 601601 600016
600276 000538 600196 002007 002001 002422 600436 000963 603259 600085 000661 002044
000063 000725 002475 002415 600703 002241 002456 600584 603986 603501 002049 002230
600111 601899 600547 603993 002460 002466 600362 000630 601600 000960 600489 600392
601012 002594 002129 002812 603799 002709 002074 600588 600570 002236 600183 002916
600031 000157 601100 600104 601633 600660 000625 601766 600150 600760 002179 000768
600309 002601 600019 000895 601088 600900 600025 600028 601857 600050 601668 600585
601138 000977 603019 600536 600745 002371 600406 002050 002008 600522 600487 000938
""".split()
assert len(set(STOCKS))==len(STOCKS)==108


def primary(code):
    return len(code)==6 and code.isdigit() and code[:3] in ("600","601","603","605","000","001","002","003")


def download(code):
    assert primary(code)
    ex = "SH" if code[0]=="6" else "SZ"
    sources = {
        "pq":f"https://hf-mirror.com/datasets/neigezhu/china-a-share-1min-ohlcv/resolve/main/data/stock_1m/{ex}/{code}.parquet",
        "json":f"https://money.finance.sina.com.cn/quotes_service/api/json_v2.php/CN_MarketData.getKLineData?symbol={ex.lower()}{code}&scale=240&ma=no&datalen=2000",
        "html":f"https://vip.stock.finance.sina.com.cn/corp/go.php/vISSUE_ShareBonus/stockid/{code}.phtml"}
    for suffix,url in sources.items():
        f = RAW/(code+"."+suffix)
        if f.exists() and f.stat().st_size>10000:
            continue
        tmp = f.with_suffix("."+suffix+".part")
        rc = subprocess.run(["curl.exe","-fsSL","--retry","1","--max-time","90",url,"-o",str(tmp)]).returncode
        if rc or tmp.stat().st_size<10000:
            print("failed",code,suffix,flush=True)
        else:
            tmp.replace(f)
    return code


if __name__=="__main__" and "fetch" in sys.argv:
    RAW.mkdir(parents=True,exist_ok=True)
    with ThreadPoolExecutor(4) as pool:
        for i,code in enumerate(pool.map(download,STOCKS)):
            if i%10==0:
                print(i,code,flush=True)

import datetime as dt
import hashlib
import json
import re
import numpy as np
import pandas as pd

FIELDS = ["open","high","low","close","volume","turnover"]
FIRST = "2020-01-01"
LAST = "2026-08-06"


def times(days):
    assert days[0]==pd.Timestamp("2020-01-02") and days[-1]==pd.Timestamp(LAST)
    assert days.is_monotonic_increasing and days.is_unique and len(days)==1598
    return days.repeat(241)+pd.to_timedelta(np.tile(np.r_[570:691,781:901],len(days)),unit="m")


def events(code,days):
    page = (RAW/(code+".html")).read_bytes().decode("gb18030","replace")
    assert "分红" in page and code in page, "wrong page"
    for row in re.findall("<tr.*?</tr>",page,re.S):
        if "实施" not in row:
            continue
        items = re.sub("<[^>]+>"," ",row).split()
        if len(items)<7 or not FIRST<=items[5]<=LAST:
            continue
        assert items[4]=="实施" and days[days.get_loc(items[5])-1]==pd.Timestamp(items[6]), "record date"
        yield (code,items[5],float(items[3])/10,1+(float(items[1])+float(items[2]))/10,items[5])


def check(d,code,index):
    assert d.index.equals(index),f"timestamps {len(d)}"
    assert d.symbol.eq(code).all() and d.exchange.eq("SH" if code[0] in "56" else "SZ").all(),"symbol"
    a = d[FIELDS].to_numpy(dtype=float)
    assert np.isfinite(a).all() and a[:,2].min()>0 and a[:,4:].min()>=0,"nonpositive"
    assert (a[:,1]>=np.maximum(a[:,0],a[:,3])).all() and (a[:,2]<=np.minimum(a[:,0],a[:,3])).all(),"ohlc"
    if primary(code):
        a[:,:4] = a[:,:4].round(2)
    return a.reshape(-1,241,6)


def prepare():
    DATA.mkdir(parents=True,exist_ok=True)
    src = ROOT/"v60"/"data"
    days = pd.DatetimeIndex(pd.read_csv(src/"calendar.csv",parse_dates=["date"]).date)
    index = times(days)
    (DATA/"calendar.csv").write_bytes((src/"calendar.csv").read_bytes())
    audit = []
    records = []
    valid = []
    for code in FUNDS+STOCKS:
        item = dict(code=code,accepted=False,reason="")
        audit.append(item)
        try:
            if primary(code):
                d = pd.read_parquet(RAW/(code+".pq"),filters=[("timestamp",">=",dt.datetime(2020,1,1)),("timestamp","<",dt.datetime(2026,8,7))])
                ref = pd.DataFrame([r for r in json.loads((RAW/(code+".json")).read_bytes()) if FIRST<=r["day"]<=LAST])
                actions = list(events(code,days))
            else:
                d = pd.read_parquet(src/(code+".pq"))
                ref = pd.read_csv(src/"daily.csv",dtype={"code":str})
                ref = ref[ref.code==code].copy()
                fund = pd.read_csv(src/"actions.tsv",sep="\t",dtype={"code":str})
                actions = [(code,x.date,x.cash,x.split,x.payment) for x in fund[fund.code==code].itertuples()]
            item.update(rows=len(d),first=d.timestamp.min(),last=d.timestamp.max())
            a = check(d.set_index("timestamp"),code,index)
            ref.index = pd.to_datetime(ref.day)
            ref = ref.reindex(days)
            vol = a[:,:,4].sum(axis=1)
            trade = vol>0
            close = a[:,-1,3]
            delta = abs(close-ref.close.astype(float).to_numpy())
            item.update(halted=int(sum(~trade)),matched=int(sum(trade & (delta<.0001))),events=len(actions))
            assert (delta[trade]<.0001).all(),"reference close"
            assert np.allclose(close[~trade],np.roll(close,1)[~trade]),"halt price"
            assert not (ref.volume.astype(float).fillna(0).to_numpy()[~trade]>0).any(),"halt volume"
            if primary(code):
                ratio = vol[trade]/ref.volume.astype(float).to_numpy()[trade]
                assert abs(np.median(ratio)-1)<.001,"volume unit"
            base = np.roll(close,1)
            for _,date,cash,split,pay in actions:
                i = days.get_loc(date)
                base[i] = (base[i]-cash)/split
            item["max_change"] = abs(close[1:]/base[1:]-1).max()
            assert (abs(close[1:]-base[1:])<=base[1:]*.1+.011).all(),"corporate action or price limit"
            d.to_parquet(DATA/(code+".pq"),index=False)
            records.extend(actions)
            valid.append(code)
            item["accepted"] = True
        except (AssertionError,ValueError,KeyError,FileNotFoundError) as err:
            item["reason"] = str(err)
            print(code,str(err),flush=True)
    report = pd.DataFrame(audit)
    report.to_csv(DATA/"audit.csv",index=False)
    print(report.accepted.sum(),"passed")
    pd.DataFrame(records,columns=["code","date","cash","split","payment"]).to_csv(DATA/"actions.csv",index=False)
    names = ["calendar.csv","audit.csv","actions.csv"]+[x+".pq" for x in valid]
    (DATA/"manifest.txt").write_text("".join(hashlib.sha256((DATA/name).read_bytes()).hexdigest()+" "+name+"\n" for name in names))


if __name__=="__main__" and "fetch" not in sys.argv:
    prepare()
