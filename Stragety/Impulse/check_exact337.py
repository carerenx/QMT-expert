# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_exact337.py  V337.md。使用冻结行情包与临时日账，旧版和首批精算逐一检查。
# 历史3次边界及相邻一分、原本金急涨与第4日追加急跌。无交易端或账户。
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import ModuleType
from zipfile import ZipFile

from bundle_round312 import build, filename, tag
from check_bundle311 import command
from check_round312 import Round
from exact337 import identity, OUT, package
from inputs318 import load, PACK
from paired_pool307 import read
from reference331 import save


class Fixture(Round):
    def attach(self):
        q = ModuleType("precision337")
        exec(self.code, q.__dict__)
        assert q.NAME == identity(self.cents) and q.MODE == "PAPER" and q.CAPITAL_FEN == self.cents
        q.os = self.fs
        q.ACTIONS = self.q.ACTIONS.copy()
        q._log = lambda msg: None
        q.observed_at = lambda: self.now
        self.q = q
        self.model = q
        q.init(self)


def inspect_bundle(folder, cents, exact):
    name = filename(cents)
    raw = package(cents) if exact else build(cents)
    root = folder/(identity(cents) if exact else tag(cents))
    root.mkdir()
    with ZipFile(BytesIO(raw)) as z:
        names = [name+".py", name+".md", "Review312.pyz"]
        assert z.namelist() == names+["SHA256.txt"] and z.testzip() is None
        assert z.read("SHA256.txt") == "".join(sha256(z.read(n)).hexdigest()+"  "+n+"\n" for n in names).encode()
        for n in names:
            (root/n).write_bytes(z.read(n))
    assert "自检通过" in command(folder, root/names[0], "--check")
    return root


def replay(market, start, cents, exact):
    with TemporaryDirectory() as temp:
        home = Path(temp).resolve()
        root = inspect_bundle(home, cents, exact)
        desk = (Fixture if exact else Round)(market, home, root, cents)
        begin = desk.dates.index(start)
        first = {}
        extra = 0
        for i in range(begin, desk.dates.index("20260728")+1):
            state = desk.session(i)
            assert state["clock"]["first"] == start and state["capital"] == cents/100
            assert ("first_math" in state) == exact
            if i == begin:
                first = {v["code"]: v["qty"] for v in state["orders"].values() if v["start"] == 41}
            elif i == begin+3 and state["refill"]:
                extra = sum(v["filled"] for v in state["orders"].values() if v["side"] == 1)
            if state["settled"]:
                break
        assert state["settled"] and not state["positions"] and not state["due"] and not state["locks"]
        assert (extra > 0) == (start == "20220208")
        folder = root/"PAPER"
        assert desk.ledger.parent == folder
        before = {f.name: sha256(f.read_bytes()).digest() for f in folder.iterdir()}
        desk.attach()
        desk.prepare(i+1)
        for minute in (6, 33, 41, 111):
            desk.pulse(minute)
        assert not desk.reads and desk.q._RUNTIME.get("done") == desk.dates[i+1]
        review = json.loads(command(home, root/"Review312.pyz"))
        assert review["settled"] and review["start"] == start and review["end"] == state["day"]
        assert abs(review["net"]-(state["cash"]-cents/100)) < 1e-5
        assert before == {f.name: sha256(f.read_bytes()).digest() for f in folder.iterdir()}
        if exact and start == "20230116" and cents == 4922467:
            file = folder/(start+".json")
            item = json.loads(file.read_bytes())
            del item["first_math"]
            file.write_text(json.dumps(item), encoding="utf8")
            assert "精算日账标识错误" in command(home, root/"Review312.pyz", good=False)
        return dict(start=start, cents=cents, exact=int(exact), end=state["day"], days=i-begin+1,
                    initial=" ".join(c+"="+str(first[c]) for c in sorted(first)), refill=extra,
                    orders=review["orders"], fills=review["fills"], restart=desk.reloads,
                    net=round(state["cash"]-cents/100, 7))


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    market = load(PACK)[:2]
    cases = [(r["start"], int(round(float(r["cash"])*100)), r["code"])
             for r in read("V333_differences.csv") if r["model"] == "V312"]
    assert len(cases) == 3
    checks = [(d, c+offset, code if not offset else "") for d, c, code in cases for offset in (-1, 0, 1)]
    checks.extend((d, c, "") for d in ("20220208", "20230116") for c in (3000000, 5000000))
    rows = []
    for day, cents, code in checks:
        old = replay(market, day, cents, False)
        new = replay(market, day, cents, True)
        if code:
            a = dict(x.split("=") for x in old["initial"].split())
            b = dict(x.split("=") for x in new["initial"].split())
            assert int(b.pop(code))-int(a.pop(code)) == 100 and a == b
        else:
            assert dict(old, exact=1) == new
        rows.extend([old, new])
        print(day, cents, new["net"]-old["net"], flush=True)
    save("replay", rows, OUT)


if __name__ == "__main__":
    run()
