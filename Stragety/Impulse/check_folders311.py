# -*- coding: utf-8 -*-
# python Stragety/Impulse/check_folders311.py。同一临时用户目录下交错写入四套模拟日账，见V311.md。
# 原V302与独立5万、2个相差1分钱的独立账户，核对首轮至结清的读取位置及金额。
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from check_bundle311 import Desk, command, filename, markets, unpack
from check_native302 import Terminal
from main_data import ROOT


def run():
    if not __debug__:
        raise RuntimeError("assertions required")
    material = markets()
    start = "20260709"
    with TemporaryDirectory() as temp, ZipFile(ROOT/"v305"/(start+".zip")) as z:
        work = Path(temp).resolve()
        packages = work/"delivery"
        packages.mkdir()
        home = work/"home"
        home.mkdir()
        desks = {0: Terminal(*material, home)}
        roots = {}
        for cents in (5000000, 2652759, 2652760):
            root = unpack(cents, packages)
            raw = (root/(filename(cents)+".py")).read_bytes()
            roots[cents] = root
            desks[cents] = Desk(material, home, raw, cents)
        first = desks[0].dates.index(start)
        names = sorted(z.namelist())
        assert len(names) == 13
        for t, name in enumerate(names):
            saved = {}
            folders = set()
            for k, desk in desks.items():
                current = desk.session(first+t)
                assert current["day"]+".json" == name
                saved[k] = desk.ledger.read_bytes()
                folders.add(desk.ledger.parent)
                assert current["capital"] == (k/100 if k else 50000)
                if t == 0 and k in (2652759, 2652760):
                    assert len(current["positions"]) == (3 if k == 2652759 else 5)
            assert len(folders) == 4
            assert saved[0] == saved[5000000] == z.read(name)
            for k, desk in desks.items():
                assert desk.ledger.read_bytes() == saved[k]
        for k, root in roots.items():
            report = json.loads(command(home, root/"Review311.pyz"))
            assert report["capital"] == k/100 and report["days"] == len(names)
            checked = json.loads(command(home, root/"Refill311.pyz", "--all", "--json"))
            assert checked["capital"] == k/100 and checked["checked"] == len(names)
        print(len(desks), "isolated folders", len(names), "matching original ledgers")


if __name__ == "__main__":
    run()
