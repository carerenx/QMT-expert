"""Offline transition between verified end-of-day and next opening snapshots."""
from datetime import date
from math import floor
from order_guard import guard,number,stock,start,reconcile,active
from observation_core import VERSION


def schedule(calendar,universe):
    guard(len(calendar)>=2 and sorted(set(calendar))==calendar,"bad schedule")
    guard(all(date.fromisoformat(d).isoformat()==d and date.fromisoformat(d).weekday()<5
              and d>="2020-01-01" for d in calendar),"invalid session")
    guard(universe[0]=="510300" and len(set(universe))==len(universe)>=6
          and all(stock(c) for c in universe[1:]),"invalid pool")
    return dict(calendar=calendar,universe=universe,version=VERSION)


def validate_goal(config,signal,day):
    guard(signal["version"]==config["version"]==VERSION and signal["codes"]==config["universe"],"wrong pool")
    guard(signal["date"]==day and set(signal["targets"])<=set(config["universe"][1:]),"wrong goal")
    mode = signal["mode"]
    left = signal["remaining"]
    guard(type(left) is int and 0<=left<=11,"invalid remaining")
    guard((mode=="cash" and not signal["targets"] and left==0) or
          (signal["targets"] and (mode=="dip" or (mode=="jump" and left<=2))),"bad mode")


def open_next(previous,config,signal,account,actions):
    guard(previous.get("sealed") and not previous["halt"] and not active(previous),"previous session unresolved")
    calendar = config["calendar"]
    idx = calendar.index(previous["day"])+1
    guard(idx<len(calendar),"end of calendar")
    today = calendar[idx]
    validate_goal(config,signal,today)
    guard(account["day"]==today,"stale account")
    guard(type(actions) is dict and set(actions)<=set(previous["positions"]),"unexpected corporate action")
    balances = previous["positions"].copy()
    claims = previous.get("claims",{}).copy()
    for code,item in actions.items():
        guard(item["day"]==today and set(item)=={"day","split","net","pay"},"wrong action")
        guard(number(item["split"]) and item["split"]>=1 and number(item["net"]) and item["net"]>=0,
              "unsupported corporate action")
        payment = item["pay"]
        guard(payment in calendar and payment>=today,"unverified payment date")
        if item["net"]:
            claims[payment] = claims.get(payment,0.)+balances[code]*item["net"]
        balances[code] = floor(balances[code]*item["split"]+1e-8)
    cash = previous["cash"]+claims.pop(today,0.)
    current = start(today,cash,balances,signal["targets"],previous["stress"])
    if "paired" in previous or "listing_policy" in previous:
        from listing_core import restrict
        restrict(previous,current,actions,calendar)
    guard(reconcile(current,account["cash"],account["positions"],account["sellable"],account["open_keys"]),
          "opening snapshot mismatch")
    current.update(claims=claims,sealed=False)
    return current
