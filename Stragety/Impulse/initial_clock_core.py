"""Infer an initial empty-account wait from verified earlier input only. V182.md."""
from datetime import date
from clock_recovery_core import before
from dual_anchor_core import SOURCES
from observation_core import VERSION
from order_guard import guard
from order_journal import digest,encode
from paired_journal_core import COLUMNS,agree,validate_bar


def infer(codes,first,history,evidence):
    guard(type(evidence) is dict and set(evidence)=={"dates","warmup","sessions"},"wrong clock evidence")
    days = evidence["dates"]
    rows = evidence["sessions"]
    bars = list(evidence["warmup"])
    guard(type(days) is list and len(days)==len(rows)+20 and days==sorted(set(days)),"invalid clock calendar")
    guard(len(bars)==20 and type(rows) is list and len(rows)<=40,"wrong history length")
    guard(days[-1]<first and all(date.fromisoformat(d).isoformat()==d and d>="2020-01-01"
                                 and date.fromisoformat(d).weekday()<5 for d in days),"invalid clock day")
    guard(rows,"unresolved countdown")
    for d,bar in zip(days[:20],bars,strict=True):
        validate_bar(bar,d,codes)
    modes = {}
    for i,item in enumerate(rows,20):
        day = days[i]
        guard(type(item) is dict and set(item)=={"quotes","bars"},"unexpected clock input")
        prior = dict(codes=codes,dates=days[i-20:i],**{k:[b[k] for b in bars] for k in COLUMNS})
        state = dict(codes=codes,date=days[i-1],version=VERSION,mode="cash",targets=[],remaining=0)
        signal,anchors = agree(prior,state,item["quotes"],day)
        modes[day] = signal["mode"]
        closes = item["bars"]
        guard(type(closes) is dict and set(closes)==set(SOURCES),"need two prior closes")
        for source in SOURCES:
            validate_bar(closes[source],day,codes)
            guard(closes[source]["reference"]==item["quotes"][source]["reference"],"reference changed")
        guard(closes["minute"]==closes["five"],"historical close conflict")
        bars = bars[1:]+[closes["minute"]]
    guard(bars==history,"clock and account histories differ")
    wait = before(days[20:],modes,first)
    return dict(standby=wait,clock_record=dict(first=first,earliest=days[20],last=days[-1],
                                               count=len(modes),digest=digest(encode(evidence)),initial=wait))
