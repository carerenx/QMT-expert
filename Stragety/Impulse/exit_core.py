"""V131 independent sell validation, no transport."""
from order_guard import active,guard
from paper_core import propose


def separate(account,t,codes,quotes):
    pending = active(account)
    begin = 37+3*account["stress"]
    guard(pending and begin<=t<begin+20,"not a pending sale window")
    return propose(account,t,codes,quotes,age=2,independent_sales=True)


def audit(book,policy):
    late = {"base":(1,1),"cancel":(1,6),"detail":(2,6),"long":(2,11)}[policy]
    concurrent = 0
    days = set()
    until = {}
    for (day,t),g in book.groupby(["date","minute"],sort=False):
        pending = {c:side for c,(date,minute,side) in until.items() if day==date and minute>t}
        assert g.code.is_unique and g.side.nunique()==1
        if pending:
            assert set(pending.values())=={-1} and (g.side==-1).all()
            assert set(g.code).isdisjoint(pending)
            days.add(day)
            concurrent += len(g)
        for x in g.itertuples():
            until[x.code] = (day,t+late[int(abs(x.qty)<x.submit)],x.side)
    return concurrent,len(days)
