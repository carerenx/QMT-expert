# 离线盲池准备：python Stragety/Impulse/validation_data.py。需本地原始目录及网络，不接交易。见 V73.md。
import hashlib
import sys
from concurrent.futures import ThreadPoolExecutor
import pandas as pd
import main_data as data

ROOT = data.ROOT
STUDY = ROOT/"v73"
A = ROOT/"v64"/"data"
B = ROOT/"audit72"/"peer"/"data"


def listed(folder):
    return pd.read_csv(folder/"audit.csv",dtype={"code":str}).code.tolist()[1:]


def sample():
    table = pd.read_parquet(ROOT/"a-share.pq",columns=["symbol","listing_date"])
    prior = set(listed(A)+listed(B))
    names = sorted({x.symbol for x in table.itertuples() if data.primary(x.symbol) and str(x.listing_date)<="2020-01-01"}-prior)
    assert len(names)>1800
    names.sort(key=lambda x:hashlib.sha256(("V73:"+x).encode()).digest())
    return names


def setup(label,stocks):
    folder = STUDY/label
    data.STOCKS = stocks
    data.DATA = folder/"data"
    data.RAW = folder/"raw"
    data.RAW.mkdir(parents=True,exist_ok=True)
    path = folder/"universe.txt"
    text = "\n".join(stocks)+"\n"
    if path.exists():
        assert path.read_text()==text
    else:
        path.write_text(text)
    with ThreadPoolExecutor(5) as pool:
        for i,code in enumerate(pool.map(data.download,stocks)):
            if i%20==0:
                print(label,i,code,flush=True)
    data.prepare()


if __name__=="__main__":
    if "EF" in sys.argv:
        setup("E",sample()[300:450])
        setup("F",sample()[450:600])
    elif "D" in sys.argv:
        setup("D",sample()[150:300])
    else:
        setup("C",sample()[:150])
