"""Timestamped public response checks for V203. No account or network."""
from datetime import datetime
from hashlib import sha256
import json
from counter_quote_core import ZONE,instant,select,snap,limits
from order_guard import guard
from quotes94 import CODES,sources
from watch_review_core import exact

DAYS = ["2026-12-"+str(i) for i in range(28,32)]
STEPS = (38,39)
PLAN = "fb7f679cc33cdf5c7cc8874a6f76b173d9bc90ceb483edc89a0a484e0a096c84"


def digest(data):
    return sha256(data).hexdigest()


def encode(data):
    return json.dumps(data,sort_keys=True,separators=(",",":"),allow_nan=False).encode()


def window(day,index,t):
    return (day in DAYS and index in STEPS and t.tzinfo==ZONE
            and instant(day,index)<=t<instant(day,index+1))


def conditional(line,quote,counters):
    result = []
    for code in line:
        i = CODES.index(code)
        px = exact(quote["close"][i])
        if 3<px<90 and abs(px/exact(quote["reference"][i])-1)<exact(".093"):
            guard(quote["volume"][i]>0 and counters[code]["old_ok"],"ambiguous quote")
            result.append(code)
            if len(result)==5:
                break
    guard(len(set(result))==5,"not enough candidates")
    return result


def universe(item,pair,counters):
    state = item["observed"]
    mode = state["mode"]
    probes = {}
    if mode=="cash":
        guard(not state["targets"] and not state["carried"],"unexpected cash state")
        queues = item["prepared"]["queues"]
        for direction in ("dip","jump"):
            choices = [conditional(queues[bound][direction]["order"],pair[key],counters)
                       for bound in ("turnover","upper") for key in ("minute","five")]
            guard(all(v==choices[0] for v in choices),"conditional disagreement")
            probes[direction] = choices[0]
    else:
        guard(mode in ("dip","jump") and len(set(state["targets"]))==len(state["targets"])==5,
              "unknown targets")
        probes[mode] = state["targets"]
    codes = list(dict.fromkeys(["510300"]+[c for line in probes.values() for c in line]))
    guard(6<=len(codes)<=11 and set(codes)<=set(CODES),"unknown code")
    return dict(mode=mode,carried=state["carried"],targets=state["targets"],diagnostic=mode=="cash",
                groups=probes,codes=codes)


def bind(status,day,body,*,live):
    row = json.loads(body)
    guard(day in DAYS and status["read_only"] is True and status["orders_allowed"] is False,
          "requires verified observer")
    guard(row["plan"]==PLAN and row["day"]==day and row["kind"]=="morning" and row["payload"]["agreed"] is True,
          "unverified morning")
    matches = [x for x in status["history"] if x["day"]==day]
    guard(len(matches)==1,"unverified day")
    item = matches[0]
    state = row["payload"]["state"]
    guard(all(item["observed"][k]==state[k] for k in ("mode","targets","remaining")),"state changed")
    if live:
        guard(status["status"]=="waiting" and status["next_day"]==day and status["next_stage"]=="close"
              and status["history"][-1]==item and "close" not in item and status["parent"]==digest(body),
              "requires current morning")
    return item


def sample(record,day,t,code):
    q = snap(record,day,t)
    result = dict(label=q["label"],close=str(q["close"]),reference=str(q["reference"]),
                  volume=q["volume"],turnover=str(q["turnover"]))
    if code!="510300":
        out = limits(q)
        result.update(lots=out["lots"],buy=str(out["buy"]),sell=str(out["sell"]))
    return result


def evaluate(folder,morning,context):
    day = context["day"]
    t = context["index"]
    codes = context["scope"]["codes"]
    raw = (folder/"requests.jsonl").read_bytes()
    items = [json.loads(r) for r in raw.splitlines()]
    guard([r["code"] for r in items]==codes,"wrong manifest")
    results = {}
    receipt = instant(day,t)
    for item in items:
        c = item["code"]
        guard("error" not in item and item["url"]==sources(c)["minute"],"request failure")
        start = datetime.fromisoformat(item["start"])
        end = datetime.fromisoformat(item["end"])
        guard(window(day,t,start) and window(day,t,end) and start<=end,"late or reversed response")
        receipt = max(end,receipt)
        key = c+"_minute.json"
        body = (folder/key).read_bytes()
        guard(digest(body)==item["sha256"],"changed raw response")
        quote = select(json.loads(body),c,day)
        prior = select(json.loads((morning/key).read_bytes()),c,day)
        guard(snap(quote,day,30)==snap(prior,day,30) and quote["data"][:31]==prior["data"][:31],
              "morning changed")
        pair = [sample(quote,day,j,c) for j in (t-1,t)]
        future = instant(day,t+1).strftime("%H%M")
        results[c] = dict(samples=pair,next_label=len(quote["data"])>t+1 and
                          quote["data"][t+1].split()[0]==future)
    return dict(context=context,manifest=digest(raw),received=receipt.isoformat(),quotes=results)


def check_clock(record):
    t = record["context"]["index"]
    day = record["context"]["day"]
    end = datetime.fromisoformat(record["finished"])
    guard(window(day,t,end) and datetime.fromisoformat(record["received"])<=end,"late evaluation")


def differences(record,close):
    day = record["context"]["day"]
    t = record["context"]["index"]
    result = []
    for c,item in record["quotes"].items():
        after = select(json.loads((close/(c+"_minute.json")).read_bytes()),c,day)
        for j,early in zip((t-1,t),item["samples"],strict=True):
            final = sample(after,day,j,c)
            guard(early["label"]==final["label"] and exact(early["reference"])==exact(final["reference"]),
                  "closing reference changed")
            keys = [k for k in early if k!="label" and exact(early[k])!=exact(final[k])]
            result.append(dict(code=c,age=t+2-j,changed=keys,early=early,final=final))
    return result
