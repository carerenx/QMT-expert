# -*- coding: utf-8 -*-
"""Offline: python -m Stragety.RedisQMT.CrossAssetRotation.research.peer_breadth --output <directory>

Weekly rotation over previously verified commodity, overseas and domestic ETFs.
Eligible assets clear their 20-day average with positive 20- and 60-day returns.
Require positive median 20-day return within the asset's peer group, then rank
20-day returns by their realized volatility. Hold at most two equal cash sleeves.
Between rotations, a close below the 20-day average releases its sleeve to cash.
The prior completed daily signal executes after the 09:45 minute closes.
See StrategicResearchDirectionsAndEffectivenessRecords.md for research scope.
"""
import math

GROUPS = (
    ('159980.SZ', '159981.SZ', '159985.SZ'),
    ('518880.SH', '513100.SH', '513500.SH', '159920.SZ'),
    ('510300.SH', '510500.SH', '159915.SZ', '588000.SH'),
    ('512880.SH', '512480.SH', '512660.SH', '512010.SH', '159928.SZ', '516160.SH'),
)
CODES = tuple(code for group in GROUPS for code in group)


def targets(history, holdings, weekly_rotation, peer_confirmation=True, eligible=None):
    momentum = {}
    scores = {}
    retain = []
    for code in CODES:
        if eligible is not None and code not in eligible:
            if peer_confirmation:
                raise ValueError('Peer confirmation requires the full fixed universe')
            continue
        close = history[code].close
        last = float(close.iloc[-1])
        average = float(close.tail(20).mean())
        momentum[code] = last / close.iloc[-21] - 1
        risk = float(close.pct_change(fill_method=None).tail(20).std())
        if last >= average and code in holdings:
            retain.append(code)
        if (last > average and momentum[code] > 0 and last > close.iloc[-61]
                and math.isfinite(risk) and risk > 0):
            scores[code] = momentum[code] / risk
    if not weekly_rotation:
        return tuple(sorted(retain))
    if peer_confirmation:
        for group in GROUPS:
            observed = sorted(momentum[code] for code in group)
            middle = len(observed) // 2
            median = (observed[middle] + observed[(len(observed) - 1) // 2]) / 2
            if median <= 0:
                for code in group:
                    scores.pop(code, None)
    return tuple(sorted(scores, key=lambda code: (-scores[code], code))[:2])
