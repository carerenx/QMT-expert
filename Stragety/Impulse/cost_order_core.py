"""Lowest all-in cost first when even one lot per target is unaffordable. See V150.md."""
from shortage_core import Shortage


class ByCost(Shortage):
    def order(self,priority,floors):
        return sorted(priority,key=floors.__getitem__)
