"""V229. Independently settle only the intents present before a simulated timeout."""
from collections import Counter
from rejection_review_core import verify


def reconcile_missing(codes,previous,packet,state,removed,tail,expected):
    day = state["day"]
    command = dict(day=day,command="minute",args=packet)
    args = (previous,command,state,codes)
    before = verify(*args)
    key = removed["args"][0]
    assert before["locked"] and not before["orders_allowed"] and before["status"]=="pending"
    assert not before["rejected_at_stop"] and before["overdue_at_stop"]==[key]
    assert key in before["pending"]
    positions = Counter(before["positions"])
    restore = [removed]+tail
    for item in restore:
        fields = item["args"]
        if fields[1]=="trade":
            original = previous["orders"][fields[0]]
            positions[original["code"]] += original["side"]*fields[2]
    assert +positions==Counter(expected["positions"])
    extra = dict(day=day,incident=before["incident"],snapshot=expected,reports=tail)
    incomplete = verify(*args,supplement=extra)
    assert incomplete["status"]=="pending" and incomplete["pending"]==[key]
    record = incomplete["receipts"][0]
    assert record["needs_terminal"]==(removed["args"][1]!="trade")
    if not record["needs_terminal"]:
        assert record["unposted_min"]==record["unposted_max"]==removed["args"][2]
    result = verify(*args,supplement=dict(extra,reports=restore+[removed]))
    assert result["locked"] and not result["orders_allowed"] and not result["pending"]
    assert result["status"]=="matched" and not result["receipts"]
    assert abs(result["cash"]-expected["cash"])<1e-6
    assert result["positions"]==expected["positions"] and result["sellable"]==expected["sellable"]
