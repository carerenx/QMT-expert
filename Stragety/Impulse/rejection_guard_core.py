"""Stop new simulated requests after any rejected order in a paired journal. V225.md."""

REJECTION = "paired order rejected; review outstanding orders"


def rejected_keys(state):
    if "paired" not in state:
        return []
    return sorted(k for k,o in state["orders"].items() if o["final"]==["rejected",0])
