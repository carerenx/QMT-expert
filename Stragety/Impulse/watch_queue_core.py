"""Read-only preparation and evidence of all necessary checks. V200.md."""
from statistics import median
from order_guard import guard
from priority_core import rankings
from watch_review_core import exact,order,preview,review,direction,limits
from weekly_order_core import prepare

BOUNDS = ("turnover","upper")
MODES = ("dip","jump")


def initial(prior):
    return prepare(prior["codes"],prior["close"],prior["reference"],5)["week"]


def prepare_day(data,previous):
    prior = data["prior"]
    codes = data["codes"]
    state = data["state"]
    guard(prior["codes"]==state["codes"]==codes and codes[0]=="510300","unknown universe")
    guard(len(previous)==len(set(previous)) and set(previous)<=set(codes[1:]),"invalid weekly list")
    guard(len(prior["dates"])==20 and prior["dates"]==sorted(set(prior["dates"])) and
          prior["dates"][0]>="2020-01-01","bad prior")
    guide = preview(data)
    ranking = order(prior)
    amounts = {}
    queues = {}
    new = []
    for bound in BOUNDS:
        amounts[bound] = {c:median([exact(row[j]) for row in prior[bound]]) for j,c in enumerate(codes)}
        queues[bound] = rankings(dict(prior,upper=prior[bound]))
        for mode in MODES:
            line = queues[bound][mode]
            guard(line==[c for c in ranking[mode] if amounts[bound][c]>=100000000],"unstable history order")
            for c in line[:10]:
                if c not in previous and c not in new:
                    new.append(c)
    watch = previous+new
    uncertain = [c for c in codes[1:] if amounts["turnover"][c]<100000000<=amounts["upper"][c]]
    front = {}
    if not state["remaining"]:
        for bound,rows in queues.items():
            front[bound] = {}
            for mode,line in rows.items():
                outsider = next((dict(rank=i,code=c) for i,c in enumerate(line,1) if c not in watch),None)
                front[bound][mode] = dict(order=line,first_outside=outsider)
    return dict(day=data["sessions"][-1],asof=prior["dates"][-1],guide=guide,watch=watch,added=new,
                always=["510300"]+state["targets"],uncertain=uncertain,queues=front)


def explain(data,planned,quotes,counters):
    prior = data["prior"]
    info = review(data,quotes,counters)
    guard(not info["review"],"unresolved quotes")
    state = info["state"]
    guard(planned["day"]==state["date"] and planned["asof"]==prior["dates"][-1],"wrong prepared day")
    carry = data["state"]["remaining"]>0
    mode = state["mode"]
    if not carry:
        for quote in quotes.values():
            guard(direction(quote["close"][0],limits(prior))==mode,"signal without complete targets")
    result = dict(day=state["date"],mode=mode,targets=state["targets"],remaining=state["remaining"],
                  carried=carry,checks={},outside=[])
    if carry or mode=="cash":
        return result
    index = {c:j for j,c in enumerate(data["codes"])}
    for source,q in quotes.items():
        for bound in BOUNDS:
            selected = []
            steps = []
            for c in planned["queues"][bound][mode]["order"]:
                j = index[c]
                price = exact(q["close"][j])
                change = price/exact(q["reference"][j])-1
                if not 3<price<90:
                    status = "price"
                elif abs(change)>=exact(".093"):
                    status = "move"
                else:
                    guard(q["volume"][j]>0 and counters[c]["old_ok"],"unresolved candidate")
                    status = "selected"
                    selected.append(c)
                outside = c not in planned["watch"]
                if outside and c not in result["outside"]:
                    result["outside"].append(c)
                steps.append(dict(code=c,rank=len(steps)+1,status=status,outside=outside))
                if len(selected)==5:
                    break
            guard(selected==state["targets"] and len(selected)==5,"wrong priority result")
            result["checks"][source+"_"+bound] = steps
    return result
