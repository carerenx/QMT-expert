# -*- coding: utf-8 -*-
# python Stragety/Impulse/lots333.py --demo --cash 30000
# python Stragety/Impulse/lots333.py --input output/impulse/v333/20261119.csv --cash 50000
# V333.md。空仓急跌半仓、急涨全仓，按10:09已核买入限价、成交股数反解首批整手不变区间。
# 仅标准库的离线核算，无行情、账户或委托接口。输入不含可用余额以外的任何账户数据。
import argparse
import csv
from datetime import datetime
import math
import re


def cents(text):
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]{1,2})?", text):
        raise ValueError("金额须为非负元，最多两位小数")
    whole, _, part = text.partition(".")
    return int(whole)*100+int(part.ljust(2, "0"))


def money(n):
    return "{}.{:02d}".format(n//100, n % 100)


def read_input(path):
    with open(path, encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if reader.fieldnames != ["day", "time", "mode", "code", "limit", "volume"]:
            raise ValueError("表头应为 day,time,mode,code,limit,volume")
        rows = list(reader)
    if len(rows) != 5 or any(None in r or None in r.values() for r in rows):
        raise ValueError("需要五行完整记录")
    day = rows[0]["day"]
    mode = rows[0]["mode"]
    if not re.fullmatch(r"[0-9]{8}", day) or datetime.strptime(day, "%Y%m%d").year < 2020:
        raise ValueError("日期须不早于20200101")
    quotes = {}
    for r in rows:
        if r["time"] != "10:09" or r["day"] != day or r["mode"] != mode:
            raise ValueError("必须来自同一信号日、方向和10:09完成分钟")
        code = r["code"]
        if not re.fullmatch(r"[0-9]{6}", code) or code in quotes or not re.fullmatch(r"[0-9]+", r["volume"]):
            raise ValueError("六位代码不得重复，成交量须为整数股")
        quotes[code] = (cents(r["limit"]), int(r["volume"]))
    return day, mode, quotes


def ceil_div(a, b):
    return (a+b-1)//b


class Lots:
    def __init__(self, mode, quotes, scenario):
        if mode not in ("dip", "jump") or scenario not in ("base", "joint") or len(quotes) != 5:
            raise ValueError("需要方向dip或jump、五只股票、条件base或joint")
        self.scale = 2 if mode == "dip" else 1
        self.minimum = 5 if scenario == "base" else 10
        self.extra = 1520 if scenario == "base" else 2520
        divisor = 10000 if scenario == "base" else 20000
        self.prices = {}
        self.caps = {}
        for code, (price, volume) in quotes.items():
            if type(price) is not int or price <= 0 or type(volume) is not int or volume < 0:
                raise ValueError("限价为正整数分，成交量为非负整数股")
            self.prices[code] = price
            self.caps[code] = volume//divisor
        # V312 adds an epsilon before taking the ceiling. An exact cent therefore rounds up too.
        self.floor = {c: self.debit(c, 1)*102//1000000+1 for c in quotes}
        self.switch = self.scale*sum(self.floor.values()) if all(q[1] for q in quotes.values()) else None

    def debit(self, code, n):
        # Gross in yuan, cash debit in millionths of one yuan.
        gross = self.prices[code]*n
        return gross*(1000000+self.extra)+max(1000000*self.minimum, gross*300)

    def threshold(self, code, n, reserved):
        # After protecting all floors, the common residual slot can reach D only
        # when the available budget covers max(floor, D) for every seat.
        due = self.debit(code, n)
        if not reserved:
            amount = due*5
        elif self.floor[code]*10000 >= due:
            amount = 0
        else:
            amount = sum(max(f*10000, due) for f in self.floor.values())
        return ceil_div(max(self.scale*amount, 4*due), 10000)

    def segment(self, cash):
        reserved = self.switch is not None and cash >= self.switch
        start = self.switch if reserved else 0
        end = None if reserved or self.switch is None else self.switch-1
        quantities = {}
        for c in self.prices:
            lo = 0
            hi = self.caps[c]+1
            while lo+1 < hi:
                mid = (lo+hi)//2
                if self.threshold(c, mid, reserved) <= cash:
                    lo = mid
                else:
                    hi = mid
            quantities[c] = lo*100
            if lo:
                start = max(start, self.threshold(c, lo, reserved))
            if hi <= self.caps[c]:
                last = self.threshold(c, hi, reserved)-1
                end = last if end is None else min(end, last)
        return start, end, quantities

    def interval(self, cash):
        if type(cash) is not int or cash < 0:
            raise ValueError("现金须为非负整数分")
        start, end, quantities = self.segment(cash)
        if self.switch is not None:
            if start == self.switch:
                left = self.segment(start-1)
                if left[2] == quantities:
                    start = left[0]
            elif end == self.switch-1:
                right = self.segment(self.switch)
                if right[2] == quantities:
                    end = right[1]
        return start, end, quantities

    def legacy(self, cash, stress_engine=False):
        # Reproduce the original float operations in the frozen empty-portfolio path.
        # Base compares to V312, joint compares to V314's pressure routine.
        capital = cash/100
        amount = capital/self.scale
        joint = self.minimum == 10
        simulation = stress_engine or joint
        prices = {c: p/100 for c, p in self.prices.items()}

        def debit(gross):
            fee = max(self.minimum, gross*.0003)
            if simulation:
                return gross+(gross*(.00252 if joint else .00152)+fee)
            return gross*1.00152+fee

        floors = {c: math.ceil(debit(p*100)*102+1e-6) for c, p in prices.items()}
        grouped = self.switch is not None and sum(floors.values())/100 <= amount
        slots = dict.fromkeys(prices, amount/5)
        if grouped:
            for i, c in enumerate(sorted(sorted(prices), key=floors.get, reverse=True)):
                slots[c] = max(floors[c]/100, amount/(5-i))
                amount -= slots[c]
        quantities = {}
        for c, p in prices.items():
            room = min(slots[c], capital*.25)
            if simulation:
                n = int(room/(p*100))
                while n > 0 and debit(n*100*p) > room:
                    n -= 1
            else:
                n = int(min(room/1.00182, (room-5)/1.00152)/p/100)
            quantities[c] = max(0, min(n, self.caps[c]))*100
        return quantities

    def differences(self, points):
        differences = []
        for point in sorted(points):
            exact = self.segment(point)[2]
            old = self.legacy(point)
            for c in exact:
                if exact[c] != old[c]:
                    differences.append((point, c, exact[c], old[c]))
        return differences

    def report(self, cash):
        start, end, qty = self.interval(cash)
        print("精算首批申请  " + "  ".join("{} {}股".format(c, q) for c, q in qty.items()))
        print("精算逐股不变  {} 至 {} 元，含端点".format(money(start), "无上限" if end is None else money(end)))
        compare = {cash, start, start+1}
        if end is not None:
            compare.update((end, max(0, end-1)))
        if self.switch is not None and start <= self.switch and (end is None or self.switch <= end):
            compare.update((self.switch-1, self.switch))
        for point in (start-1, None if end is None else end+1):
            if point is None or point < 0:
                continue
            compare.add(point)
            changed = self.segment(point)[2]
            items = ["{} {:+d}股".format(c, changed[c]-q) for c, q in qty.items() if changed[c] != q]
            print("到 {} 元  {}".format(money(point), "  ".join(items)))
        previous = self.legacy(cash)
        print("原模拟首批  " + "  ".join("{} {}股".format(c, q) for c, q in previous.items()))
        for point, code, exact, old in self.differences(compare):
            print("边界差异  {}元  {}  精算{}股  原模拟{}股".format(money(point), code, exact, old))


def main():
    cli = argparse.ArgumentParser(description="五只股票空仓首批预算诊断，仅供离线检查。详见V333.md")
    cli.add_argument("--cash", required=True, help="假设可用资金，元，最多两位小数")
    source = cli.add_mutually_exclusive_group(required=True)
    source.add_argument("--demo", action="store_true", help="使用合成示例")
    source.add_argument("--input", help="已核实的本机CSV")
    args = cli.parse_args()
    try:
        cash = cents(args.cash)
        if args.demo:
            prices = [1000, 2000, 3000, 4000, 5000]
            quotes = {"DEMO"+str(i): (p, 1000000) for i, p in enumerate(prices, 1)}
            mode = "dip"
            day = "合成数据"
        else:
            day, mode, quotes = read_input(args.input)
        print(day, "急跌半预算" if mode == "dip" else "急涨全预算", money(cash), "元")
        for key, title in (("base", "基准"), ("joint", "联合压力，首笔模拟落空")):
            case = Lots(mode, quotes, key)
            print("\n"+title)
            case.report(cash)
        print("\n只核空仓首批申请。行情、名单、可用资金变动均须重算。不能据此推断成交。")
    except (ValueError, OSError) as exc:
        cli.error(str(exc))


if __name__ == "__main__":
    main()
