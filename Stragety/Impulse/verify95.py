# 离线核验：python Stragety/Impulse/verify95.py。原105股重开数据库逐日检查，无实盘。见V95.md。
import json
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
import pandas as pd
from breadth_core import market
from validation_core import check_lock
from main_data import ROOT
from Impulse_v95_journal import initialize,advance,VERSION,encode

OUT = ROOT/"v95"


def verify():
    assert check_lock(ROOT/"v81/verified.json")["key"]=="4_12_2.5_3"
    m = market("A")
    days = m.days.strftime("%Y-%m-%d").tolist()
    setup = dict(codes=m.codes,calendar=days,seed=dict(date=days[20],mode="cash",
                 targets=[],remaining=0,codes=m.codes,version=VERSION))
    expected = pd.read_csv(ROOT/"v81/A/base/targets.csv",index_col=0,dtype=str)
    amount = m.amount.to_numpy()
    OUT.mkdir(exist_ok=True)
    (OUT/"setup.json").write_text(encode(setup),encoding="utf8")
    count = 0
    with TemporaryDirectory(dir=OUT) as temp:
        path = Path(temp)/"replay.db"
        initialize(path,**setup)
        for i in range(21,len(days)):
            prior = dict(dates=days[i-20:i],codes=m.codes,close=m.close[i-20:i].tolist(),
                         reference=m.reference[i-20:i].tolist(),turnover=amount[i-20:i].tolist())
            stamp = days[i]+"T10:00:00+08:00"
            quote = dict(time=stamp,codes=m.codes,complete=True,bar_times=[stamp]*len(m.codes),
                         close=m.bars[i,30,:,3].tolist(),reference=m.reference[i].tolist(),volume=m.bars[i,30,:,4].tolist())
            packet = dict(codes=m.codes,sessions=days[i-20:i+1],prior=prior,quote=quote)
            if i<=22:
                (OUT/f"step{i-20}.json").write_text(encode(packet),encoding="utf8")
            response = advance(path,packet)
            assert response["created"]
            if i%20==0:
                repeat = advance(path,packet)
                assert not repeat["created"] and repeat["observation"]==response["observation"]
            if days[i] in expected.index:
                count += 1
                assert response["observation"]["state"]["targets"]==[c for c in expected.loc[days[i]] if c!="cash"]
        assert count==1355
        with closing(sqlite3.connect(path)) as db:
            assert db.execute("PRAGMA integrity_check").fetchone()[0]=="ok"
            assert db.execute("SELECT count(*) FROM journal").fetchone()[0]==len(days)-21
            pd.read_sql_query("SELECT day,request,result,digest FROM journal ORDER BY day",db).to_csv(OUT/"replay.csv",index=False)
        print("verified",count,"total",len(days)-21)


if __name__=="__main__":
    verify()
