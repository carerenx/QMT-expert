"""Read-only second calculation for archived V116 inputs. V189.md and V190.md."""
from fractions import Fraction
import json
import math
from statistics import median,stdev
from order_guard import guard
from paired_core import parse_pair
from rolling_core import bounded
from window_volume_core import measure,window


def exact(value):
    return Fraction(str(value))


def limits(prior):
    reference = exact(prior["close"][-1][0])
    ratios = [exact(a[0])/exact(b[0]) for a,b in zip(prior["close"],prior["reference"],strict=True)]
    guard(len(ratios)==20 and all(x>0 for x in ratios),"invalid ETF history")
    dip = exact(".96")*reference/math.prod(ratios[-9:])
    jump = exact("1.025")*reference/math.prod(ratios[-2:])
    return dip,jump


def direction(price,cut):
    if exact(price)<exact(cut[0]):
        return "dip"
    if exact(price)>exact(cut[1]):
        return "jump"
    return "cash"


def preview(data):
    state = data["state"]
    prior = data["prior"]
    day = data["sessions"][-1]
    guard(prior["dates"]+[day]==data["sessions"] and state["date"]==prior["dates"][-1]
          and day>state["date"],"invalid preview date")
    if state["remaining"]:
        return dict(day=day,assessment="carry",remaining_after=state["remaining"]-1)
    codes = data["codes"]
    prices = list(prior["close"][-1])
    stamp = day+"T10:00:00+08:00"
    q = dict(codes=codes,complete=True,time=stamp,bar_times=[stamp]*len(codes),reference=prices,volume=[1]*len(codes))
    cut = limits(prior)
    end = math.ceil(1000*cut[0])-1
    start = math.floor(1000*cut[1])+1
    grid = sorted({end,end+1,start-1,start})
    examples = {}
    exceptions = []
    for tick in grid:
        price = tick/1000
        mode = direction(price,cut)
        change = price/prices[0]
        if abs(change-1)>=.12:
            examples[str(price)] = "outside_review_range"
            continue
        label = f"{price:.3f}"
        examples[label] = mode
        for result in bounded(**data,quote=dict(q,close=[price]+prices[1:])):
            actual = "dip" if result["long_move"]<-.04 else "jump" if result["short_move"]>.025 else "cash"
            if actual!=mode:
                examples[label] = "needs_review"
                exceptions.append(label)
                break
    status = "conditional_with_exceptions" if exceptions else "conditional"
    return dict(day=day,assessment=status,review_prices=exceptions,assumed_reference=prices[0],
                dip_below=str(cut[0]),jump_above=str(cut[1]),dip_first=True,examples=examples)


def sources(folder,day,codes):
    values = []
    counters = {}
    for c in codes:
        minute = json.loads((folder/f"{c}_minute.json").read_bytes())
        five = json.loads((folder/f"{c}_five.json").read_bytes())
        result = parse_pair(c,day,minute,five)
        counters[c] = measure(*window(folder,c,day))
        guard(counters[c]["one"]==result[1],"changed volume")
        values.append(result)
    stamp = day+"T10:00:00+08:00"
    quotes = {key:dict(codes=codes,complete=True,time=stamp,bar_times=[stamp]*len(codes),
                       volume=[v[1] for v in values],reference=[v[0] for v in values],close=[v[i] for v in values])
              for i,key in enumerate(("minute","five"),2)}
    return quotes,counters


def order(prior):
    ranks = {"dip":{},"jump":{}}
    for j,c in enumerate(prior["codes"][1:],1):
        ratios = [a[j]/b[j] for a,b in zip(prior["close"],prior["reference"],strict=True)]
        ranks["dip"][c] = stdev(map(math.log,ratios))
        ranks["jump"][c] = math.prod(ratios[:10])
    return {k:sorted(v,key=v.get,reverse=True) for k,v in ranks.items()}


def independently(data,quote,mode,ranks,amount):
    previous = data["state"]
    codes = data["codes"]
    eligible = {}
    for j,c in enumerate(codes[1:],1):
        price = exact(quote["close"][j])
        change = price/exact(quote["reference"][j])
        if 3<price<90 and abs(change-1)<exact(".093") and amount[j]>=100000000:
            eligible[c] = quote["volume"][j]>0
    waiting = []
    picks = []
    left = 0
    if previous["remaining"]:
        mode = previous["mode"]
        left = previous["remaining"]-1
        picks = previous["targets"]
    elif mode!="cash":
        for c in ranks[mode]:
            if c not in eligible:
                continue
            if not eligible[c]:
                waiting.append(c)
                continue
            picks.append(c)
            if len(picks)==5:
                break
        if not picks:
            mode = "cash"
        else:
            left = 11 if mode=="dip" else 2
    return dict(previous,date=data["sessions"][-1],mode=mode,remaining=left,targets=picks),waiting,sum(eligible.values())


def review(data,quotes,counters):
    prior = data["prior"]
    codes = data["codes"]
    guard(set(quotes)=={"minute","five"} and set(counters)==set(codes),"incomplete sources")
    amounts = {key:[median([exact(r[j]) for r in prior[key]]) for j in range(len(codes))]
               for key in ("turnover","upper")}
    ranks = order(prior)
    cut = limits(prior)
    states = []
    waiting = set()
    checked = set(data["state"]["targets"])|{codes[0]}
    scores = {}
    for key in ("minute","five"):
        q = quotes[key]
        refs = list(prior["close"][-1])
        if data["sessions"][-1]=="2026-12-23" and "002475" in codes:
            index = codes.index("002475")
            guard(refs[index]==48.75,"V115 prior changed")
            refs[index] = 48.69
        guard(q["reference"]==refs,"review changed reference")
        guard(all(counters[c]["one"]==v for c,v in zip(codes,q["volume"],strict=True)),"shared counter conflict")
        mode = direction(q["close"][0],cut)
        obs = bounded(**data,quote=q)
        for endpoint,expected in zip(("turnover","upper"),obs,strict=True):
            actual = "dip" if expected["long_move"]<-.04 else "jump" if expected["short_move"]>.025 else "cash"
            guard(actual==mode,"observed ETF rounding conflict")
            state,missing,count = independently(data,q,mode,ranks,amounts[endpoint])
            guard(count==expected["eligible"] and state==expected["state"],"ranking or boundary conflict")
            states.append(state)
            checked.update(state["targets"])
            waiting.update(missing)
            scores[key+"_"+endpoint] = count
    guard(all(s==states[0] for s in states),"sources disagree")
    waiting.update(c for c in checked if not counters[c]["old_ok"] or counters[c]["one"]<=0)
    if states[0]["mode"]!="cash":
        guard(len(states[0]["targets"])==5,"partial target list")
    return dict(day=data["sessions"][-1],state=states[0],eligible=scores,review=sorted(waiting),
                assessment="needs_review" if waiting else "consistent_observation",
                minute=quotes["minute"]["close"][0],five=quotes["five"]["close"][0])
