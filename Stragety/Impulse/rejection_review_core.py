"""Offline, detached review of a rejected or overdue paired minute. V225.md and V229.md."""
from halt_review_core import verified_tail,replay
from minute_checkpoint import advance
from order_guard import guard
from order_journal import digest,encode
from pending_receipt_core import outstanding
from rejection_guard_core import REJECTION,rejected_keys
from receipt_deadline_core import OVERDUE,overdue_keys


def review(path,day,supplement=None):
    return verify(*verified_tail(path,day),supplement=supplement)


def verify(previous,command,stopped,codes,supplement=None):
    """Replay a verified journal tail or an isolated in-memory experiment."""
    day = stopped["day"]
    guard((stopped["halt"]==REJECTION and rejected_keys(stopped)) or
          (stopped["halt"]==OVERDUE and overdue_keys(stopped)),"not a paired rejection or timeout")
    guard("paired" in previous and previous["stepped"] and not previous["halt"]
          and not previous["sealed"] and previous["day"]==day,"invalid prior state")
    guard(set(command)=={"command","day","args"} and command["day"]==day and command["command"]=="minute",
          "wrong rejection record")
    data = command["args"]
    guard(set(data)=={"minute","quotes","reports"} and data["minute"]==previous["minute"]+1,"wrong minute")
    recreated,requests = advance(previous,codes,digest(encode(data)),**data)
    guard(not requests and encode(recreated)==encode(stopped),"cannot verify stopped minute")
    guard(set(stopped["orders"])==set(previous["orders"]),"new order on rejection")
    token = digest(encode([previous,command,stopped]))
    initial = replay(previous,command,token)
    for field in ("cash","positions","sellable","fills"):
        guard(encode(initial[field])==encode(stopped[field]),"invalid receipt replay")
    result = initial if supplement is None else replay(previous,command,token,supplement)
    after = sorted(k for k,v in result["terminal"].items() if v==["rejected",0])
    return dict(**result,read_only=True,orders_allowed=False,rejected_at_stop=rejected_keys(stopped),
                rejected_after_review=after,overdue_at_stop=overdue_keys(stopped),
                reason=stopped["halt"],**outstanding(previous,result))
