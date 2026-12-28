"""V237. Contrast observations of the same timestamp while keeping the other quote fixed."""
from copy import deepcopy
from decimal import Decimal
from first_batch_core import first_batch
from order_guard import guard

FIELDS = ("slot","limit","capacity","affordable","qty","submitted")


def snapshots(records,age,targets,last=False):
    guard(age in (2,3) and set(records)=={38,39},"bad age or scope")
    data = {}
    for t in (38,39):
        rows = {}
        for code in targets:
            minute = t+2-age
            early = records[t]["record"]["quotes"][code]["samples"][3-age]
            guard(early["label"]=="10"+str(minute-30).zfill(2),"wrong time")
            if last:
                values = [r for r in records[t]["differences"] if r["age"]==age and r["code"]==code]
                guard(len(values)==1 and values[0]["early"]==early,"unmatched close")
                early = values[0]["final"]
            rows[code] = early
        data[t+2] = rows
    return data


def replace_overlap(data,records,age):
    guard(age in (2,3) and set(data)=={40,41},"bad age")
    result = deepcopy(data)
    key = 38+age
    source = 39 if age==2 else 38
    for c,previous in data[key].items():
        other = records[source]["record"]["quotes"][c]["samples"][age-2]
        guard(previous["label"]==other["label"]=="1008" and
              Decimal(previous["reference"])==Decimal(other["reference"]),"inconsistent duplicate")
        result[key][c] = deepcopy(other)
    return result


def compare(day,bars,quotes,scope,records,closed):
    guard(scope["mode"]=="cash" and scope["diagnostic"] and not scope["targets"] and not scope["carried"],
          "only no-signal controls")
    rows = []
    for age in (2,3):
        guard(not first_batch(bars,day,quotes,age,scope,{}),"actual simulation not empty")
        for mode,targets in scope["groups"].items():
            guard(mode in ("jump","dip") and len(set(targets))==len(targets)==5,"wrong diagnostic group")
            scale = Decimal(".94" if mode=="dip" else "1.06")
            hypothetical = deepcopy(quotes)
            for q in hypothetical.values():
                q["close"][0] = float(Decimal(str(q["reference"][0]))*scale)
            data = snapshots(records,age,targets)
            revised = replace_overlap(data,records,age)
            variants = {"t08":data,"t09":revised} if age==2 else {"t08":revised,"t09":data}
            if closed:
                variants["close"] = snapshots(records,age,targets,True)
            for version,points in variants.items():
                batch = first_batch(bars,day,hypothetical,age,dict(mode=mode,targets=targets),points)
                guard([r["code"] for r in batch]==targets,"order changed")
                rows.extend(dict(day=day,mode=mode,age=age,version=version,**row) for row in batch)
    return rows
