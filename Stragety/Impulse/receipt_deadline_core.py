"""V229 offline callback horizon for the V137 matching model. Not a wall clock."""
from order_guard import active,guard

DEADLINE = 12
OVERDUE = "paired receipt overdue; review outstanding orders"


def overdue_keys(state):
    if "paired" not in state:
        return []
    keys = []
    for key,order in active(state).items():
        start,sep,code = key.partition("/")
        guard(sep and start.isascii() and start.isdecimal() and code==order["code"],"invalid paired order clock")
        issued = int(start)
        guard(37<=issued<=state["minute"] and str(issued)==start,"invalid paired order minute")
        if state["minute"]>=issued+DEADLINE:
            keys.append(key)
    return sorted(keys)
