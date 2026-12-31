"""Offline additive attribution: python analysis/dayt_v0628_qmt_1m_20261125/loss_attribution.py

FIFO below is an accounting convention across the entire period, not a change
to the strategy's actual cross-day resets. Dividends retain replay assumptions.
"""
from collections import deque
import importlib.util
import json
from pathlib import Path
import re

import pandas as pd

OUT = Path(__file__).resolve().parent
factors = pd.read_pickle(OUT / 'candidate_factors.pkl')
raw = pd.read_pickle(OUT / 'candidate_daily_raw.pkl')
summary = {}
scenarios = ['base', 'stress_1tick']
if (OUT / 'no_fwd_control/result.json').exists():
    scenarios.append('no_fwd_control')
for scenario in scenarios:
    folder = OUT / scenario
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    fills = pd.read_csv(folder / 'fills.csv')
    fills['date'] = fills.time.str[:10].str.replace('-', '')
    fills['group'] = fills.label.map(lambda label: 'SEED' if label == 'SEED' else ('FWD' if label.startswith('FWD') else 'REV'))
    closing = {row['stock_code']: float(raw[row['stock_code']].loc['20261124'].close) for row in result['positions']}
    rows = []
    remaining = []
    for (code, group), data in fills.groupby(['stock_code', 'group']):
        mark = closing.get(code, float(raw[code].loc['20261124'].close))
        dividends = 0.0
        for day, action in factors[code].iterrows():
            assert float(action.stockBonus) == 0 and float(action.stockGift) == 0 and float(action.allotNum) == 0
            quantity = data.loc[data.date < str(day)].shares.sum()
            dividends += float(quantity) * float(action.interest) * .8
        flow = -float((data.shares * data.price).sum())
        delta = int(data.shares.sum())
        gross = flow + delta * mark
        fees = float(data.fee.sum())
        legs = deque()
        realized = 0.0
        closing_orders = []
        for fill in data.itertuples():
            opening = group == 'SEED' or (group == 'FWD' and fill.shares > 0) or (group == 'REV' and fill.shares < 0)
            if opening:
                legs.append([fill.time, float(fill.price), abs(int(fill.shares)), fill.order])
                continue
            left = abs(int(fill.shares))
            order_gross = 0.0
            while left:
                assert legs, (scenario, code, group, fill.order)
                opened, price, quantity, order = legs[0]
                used = min(left, quantity)
                pnl = used * ((price - fill.price) if group == 'REV' else (fill.price - price))
                realized += pnl
                order_gross += pnl
                left -= used
                legs[0][2] -= used
                if not legs[0][2]:
                    legs.popleft()
            closing_orders.append(order_gross)
        open_gross = sum(quantity * ((price - mark) if group == 'REV' else (mark - price))
                         for _, price, quantity, _ in legs)
        assert abs(realized + open_gross - gross) < 1e-6
        for opened, price, quantity, order in legs:
            remaining.append(dict(scenario=scenario, code=code, group=group, opening_time=opened,
                entry=price, quantity=quantity, order=order, mark=mark,
                marked_gross=quantity * ((price - mark) if group == 'REV' else (mark - price))))
        rows.append(dict(code=code, group=group, fills=len(data), delta_shares=delta, mark=mark,
            cash_flow=flow, gross=gross, fees=fees, dividends=dividends, net=gross-fees+dividends,
            fifo_closed_gross=realized, fifo_open_marked_gross=open_gross,
            close_orders=len(closing_orders), profitable_close_orders=sum(value > 0 for value in closing_orders)))
    attribution = pd.DataFrame(rows)
    assert abs(attribution.net.sum() - result['net_profit']) < 1e-6
    assert abs(attribution.loc[attribution.group != 'SEED'].net.sum() - result['incremental_vs_holding_same_seed_fills']) < 1e-6
    attribution.to_csv(folder / 'attribution_stock_direction.csv', index=False)
    pd.DataFrame(remaining).to_csv(folder / 'fifo_unclosed.csv', index=False)
    equity = pd.read_csv(folder / 'equity.csv')
    exposure = (equity.equity-equity.cash)/equity.equity
    thresholds = {}
    for level in (.7, .9, .95):
        hit = equity.loc[exposure > level]
        thresholds[str(level)] = None if hit.empty else str(hit.iloc[0].time)
    months = equity.assign(month=equity.time.str[:7]).groupby('month').last()
    monthly_pnl = months.equity.diff()
    monthly_pnl.iloc[0] = months.equity.iloc[0] - 100000
    months['monthly_pnl'] = monthly_pnl
    months.to_csv(folder / 'monthly_pnl.csv')
    log = (folder / 'replay.log').read_text(encoding='utf-8')
    cycles = [float(value.replace(',', '')) for value in re.findall(r'\[CYCLE-CLOSED\].*?gross=Y(-?[\d,.]+)', log)]
    reset_lines = [line for line in log.splitlines() if '[DAILY-LEG-RESET]' in line]
    by_direction = attribution.groupby('group')[['gross','fees','dividends','net','fifo_closed_gross','fifo_open_marked_gross','delta_shares']].sum()
    by_stock = attribution.pivot(index='code', columns='group', values='net').fillna(0)
    by_stock['total'] = by_stock.sum(axis=1)
    cash_hits = equity.loc[equity.cash < 1000]
    summary[scenario] = dict(by_direction=by_direction.to_dict('index'), by_stock=by_stock.to_dict('index'),
        first_exposure_above=thresholds, peak_exposure=float(exposure.max()),
        first_cash_below_1000=None if cash_hits.empty else str(cash_hits.iloc[0].time),
        internal_closed_cycle_gross_sum=sum(cycles), internal_closed_cycles=len(cycles),
        internal_profitable_cycles=sum(value>0 for value in cycles), reset_examples=reset_lines[:4],
        worst_months=months.sort_values('monthly_pnl').head(4)[['monthly_pnl','equity','cash']].to_dict('index'))
    print(scenario, json.dumps(summary[scenario], ensure_ascii=True), flush=True)
strategy = OUT.parents[1] / 'Stragety/MiniQMT_Stragety/DayT/DayT_v0628_NetCostRiskBudgetDayT.py'
spec = importlib.util.spec_from_file_location('loss_signal_probe', strategy)
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)
front = pd.read_pickle(OUT / 'daily_front.pkl')
base = pd.read_csv(OUT / 'base/fills.csv')
entry_diagnostics = []
for fill in base.loc[base.label == 'SEED'].itertuples():
    code = fill.stock_code
    day = fill.time[:10].replace('-', '')
    history = front[code].loc[front[code].index < day].copy()
    previous = raw[code].loc[raw[code].index < day]
    fields = ['open', 'high', 'low', 'close']
    history[fields] = history[fields].astype(float) * (float(previous.iloc[-1].close) / float(history.iloc[-1].close))
    signal = module.calculate_ma_candidate(history.to_dict('records'), fill.price)
    last = float(raw[code].loc['20261124'].close)
    entry_diagnostics.append(dict(code=code, date=day, entry=fill.price, last=last,
        price_change=last/fill.price-1, atr_percent=signal['atr_percent'], gap_pct=signal['gap_pct'],
        ma5=signal['ma5'], ma20=signal['ma20'],
        completed_ma20_slope5=history.close.tail(20).mean()/history.close.iloc[-25:-5].mean()-1))
risk_states = []
for fill in base.loc[base.label == 'FWD-T buy'].itertuples():
    day = fill.time[:10].replace('-', '')
    history = front[fill.stock_code].loc[front[fill.stock_code].index < day].tail(max(module.RISK_DAILY_LOOKBACK, module.cfg.HIST_DATA_LEN))
    risk = module.replay_epoch_peak_risk(history.close.tolist(), history.high.tolist(), history.low.tolist())
    risk_states.append(dict(date=day, code=fill.stock_code, order=fill.order, quantity=fill.shares,
                            price=fill.price, risk_on=risk['risk_on'], risk_reason=risk['reason']))
(OUT / 'seed_entry_diagnostics.json').write_text(json.dumps(entry_diagnostics, indent=2), encoding='utf-8')
(OUT / 'fwd_entry_risk_state.json').write_text(json.dumps(risk_states, indent=2), encoding='utf-8')
summary['fwd_entries_risk_off'] = sum(not row['risk_on'] for row in risk_states)
summary['fwd_entries_total'] = len(risk_states)
(OUT / 'loss_attribution.json').write_text(json.dumps(summary, ensure_ascii=False, indent=2), encoding='utf-8')
