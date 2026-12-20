# 离线检查：python Stragety/Impulse/verify95.py；故障测试：python Stragety/Impulse/test_journal95.py。见V95.md。
# 仅本地观察，init和step用法见V95.md。沿用V81，10点指数长窗跌超4%优先选波动五股持12日，
# 否则短窗涨超2.5%选滞后动量五股持3日；成交额中位数≥1亿，价3至90元。无账户或实盘入口。
import argparse
from contextlib import closing
from datetime import date
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
from observation_core import VERSION,observe,require


def encode(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),allow_nan=False)


def fingerprint(value):
    return sha256(encode(value).encode()).hexdigest()


def initialize(path,calendar,codes,seed):
    require(calendar==sorted(set(calendar)) and len(calendar)>=21,"invalid calendar")
    require(all(date.fromisoformat(s).isoformat()==s and date.fromisoformat(s).weekday()<5
                and s>="2020-01-01" for s in calendar),"invalid session")
    require(seed["date"] in calendar[19:-1] and seed["codes"]==codes and seed["version"]==VERSION,"bad seed")
    require(len(set(codes))==len(codes)>=6 and codes[0]=="510300","invalid universe")
    config = encode(dict(calendar=calendar,codes=codes,seed=seed))
    path = Path(path)
    with path.open("xb"):
        pass
    with closing(sqlite3.connect(path)) as db,db:
        db.execute("BEGIN IMMEDIATE")
        db.execute("CREATE TABLE config (id INTEGER PRIMARY KEY CHECK (id=1), data TEXT, digest TEXT, latest TEXT)")
        db.execute("CREATE TABLE journal (day TEXT PRIMARY KEY, request TEXT, result TEXT, overlap TEXT, digest TEXT)")
        db.execute("INSERT INTO config VALUES(1,?,?,?)",(config,fingerprint(config),seed["date"]))


def history_hash(prior,part):
    return fingerprint([prior[k][part] for k in ("dates","close","reference","turnover")])


def advance(path,packet):
    require(set(packet)=={"codes","sessions","prior","quote"},"daily input schema")
    request = fingerprint(packet)
    day = packet["sessions"][-1]
    with closing(sqlite3.connect(Path(path).resolve().as_uri()+"?mode=rw",uri=True,timeout=20)) as db,db:
        db.execute("PRAGMA synchronous=FULL")
        db.execute("BEGIN IMMEDIATE")
        config,digest,latest = db.execute("SELECT data,digest,latest FROM config WHERE id=1").fetchone()
        require(fingerprint(config)==digest,"configuration damaged")
        setup = json.loads(config)
        require(packet["codes"]==setup["codes"],"universe mismatch")
        calendar = setup["calendar"]
        state = setup["seed"]
        last = db.execute("SELECT day,request,result,overlap,digest FROM journal ORDER BY day DESC LIMIT 1").fetchone()
        count = db.execute("SELECT count(*) FROM journal").fetchone()[0]
        if last:
            require(count==calendar.index(latest)-calendar.index(state["date"]),"journal gap")
            require(last[0]==latest and fingerprint(last[:4])==last[4],"checkpoint damaged")
            saved = json.loads(last[2])
            state = saved["state"]
            require(state["date"]==latest and state["version"]==VERSION,"wrong stored state")
            if day==latest:
                require(last[1]==request,"conflicting same-day input")
                return dict(created=False,observation=saved)
            overlap = json.loads(last[3])
            require(overlap["history"]==history_hash(packet["prior"],slice(None,-1)),"prior history revised")
            require(overlap["ref"]==packet["prior"]["reference"][-1],"reference revised")
        else:
            require(latest==state["date"],"missing checkpoint")
        i = calendar.index(latest)+1
        require(i<len(calendar) and packet["sessions"]==calendar[i-20:i+1],"calendar gap, stale or exhausted")
        output = observe(state=state,**packet)
        overlap = dict(history=history_hash(packet["prior"],slice(1,None)),ref=packet["quote"]["reference"])
        row = (day,request,encode(output),encode(overlap))
        db.execute("INSERT INTO journal VALUES(?,?,?,?,?)",(*row,fingerprint(row)))
        db.execute("UPDATE config SET latest=? WHERE id=1",(day,))
        return dict(created=True,observation=output)


if __name__=="__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode",choices=("init","step"))
    parser.add_argument("db",type=Path)
    parser.add_argument("input",type=Path)
    args = parser.parse_args()
    data = json.loads(args.input.read_bytes())
    if args.mode=="init":
        initialize(args.db,**data)
    else:
        print(encode(advance(args.db,data)))
