"""Causal cycle signals and cash sizing for 601869 research."""
import numpy as np


def transition(invested, peak, price, low, average, rise, stop, reset):
    """Completed closes only. Arrays allow multiple policies to be replayed together."""
    armed = invested & ((peak > 0) | (price >= low * (1 + rise)))
    peak = np.where(armed, np.maximum(peak, price), peak)
    exit_now = armed & (price <= peak * (1 - stop))
    recover = (price <= peak * (1 - reset)) & (price >= average)
    enter = ~invested & (recover | (price > peak))
    return (invested & ~exit_now) | enter, np.where(enter, 0., peak)


def quantity(invested, shares, cash, quote, floor, reinvest):
    """Size at the limit with room for the minimum and proportional buy costs."""
    limit = np.round(quote * 1.003, 2)
    lots = np.floor(np.maximum(0., cash - 5.) / (100 * limit * 1.00026))
    cap = np.where(reinvest, lots * 100, np.minimum(lots * 100, np.maximum(200 - shares, 0)))
    return np.where(invested, cap, -np.maximum(0, shares - floor))
