"""Reconcile and plot completed outputs: python analysis/dayt_v0628_qmt_1m_20261125/summarize.py"""
import hashlib
import json
from pathlib import Path

import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
OUT = Path(__file__).resolve().parent
raw = pd.read_pickle(OUT / 'candidate_daily_raw.pkl')
actions = pd.read_pickle(OUT / 'candidate_factors.pkl')
calendar = json.loads((OUT / 'calendar.json').read_text())
calendar = [day for day in calendar if '20251125' <= day <= '20261124']
manifest = dict(timezone='Asia/Shanghai', period='1m', source='QMT Named Pipe only',
                acquisition_date='2026-11-25', current_universe_and_status_bias_authorized=True,
                sha256={}, reconciliations={})
fig, (ax, ddax) = plt.subplots(2, 1, figsize=(12, 8), sharex=True, gridspec_kw={'height_ratios': [3, 1]})
for name, color in [('base', '#1864ab'), ('stress_1tick', '#c92a2a')]:
    result = json.loads((OUT / name / 'result.json').read_text(encoding='utf-8'))
    equity = pd.read_csv(OUT / name / 'equity.csv')
    fills = pd.read_csv(OUT / name / 'fills.csv')
    equity['stamp'] = pd.to_datetime(equity.time, format='mixed')
    prices = {row['stock_code']: float(pd.read_csv(OUT / (row['stock_code'] + '_1m_full.csv'),
               usecols=['close']).iloc[-1].close) for row in result['positions']}
    cash = 100000 - fills.shares.mul(fills.price).sum() - fills.fee.sum() + result['dividends_after_assumed_20pct_tax']
    market = sum(row['volume'] * prices[row['stock_code']] for row in result['positions'])
    assert abs(cash - equity.iloc[-1].cash) < 1e-6
    assert abs(cash + market - result['final_equity']) < 1e-6
    for row in result['positions']:
        assert int(fills.loc[fills.stock_code == row['stock_code']].shares.sum()) == row['volume']
    shadow_cash = 100000.
    shares = {}
    curve = []
    for day in calendar:
        for code, quantity in list(shares.items()):
            factors = actions[code]
            if day in factors.index:
                action = factors.loc[day]
                shadow_cash += quantity * float(action.interest) * .8
                shares[code] = int(round(quantity * (1 + float(action.stockBonus) + float(action.stockGift))))
        prefix = day[:4] + '-' + day[4:6] + '-' + day[6:8]
        for fill in fills.loc[(fills.label == 'SEED') & fills.time.str.startswith(prefix)].itertuples():
            shadow_cash -= fill.shares * fill.price + fill.fee
            shares[fill.stock_code] = shares.get(fill.stock_code, 0) + fill.shares
        curve.append(dict(date=day, equity=shadow_cash + sum(quantity * float(raw[code].loc[day].close)
                                                           for code, quantity in shares.items())))
    assert abs(curve[-1]['equity'] - result['same_seed_fills_buy_and_hold_equity']) < 1e-6
    pd.DataFrame(curve).to_csv(OUT / name / 'same_seed_hold_daily.csv', index=False)
    daily = equity.set_index('stamp').equity.resample('B').last().dropna()
    drawdown = (1 - equity.equity / equity.equity.cummax()) * 100
    ax.plot(daily.index, daily.values, label=name + ' strategy', color=color, lw=1.5)
    ax.plot(pd.to_datetime([row['date'] for row in curve]), [row['equity'] for row in curve],
            label=name + ' same-seed hold', color=color, ls='--', alpha=.65)
    ddax.plot(equity.stamp, -drawdown, color=color, lw=.7)
    logs = (OUT / name / 'replay.log').read_text(encoding='utf-8')
    manifest['reconciliations'][name] = dict(cash_from_fills=float(cash), cash_recorded=float(equity.iloc[-1].cash),
        market_value=market, marked_equity=cash + market, market_exposure=market / result['final_equity'],
        reset_events=logs.count('[DAILY-LEG-RESET]'), session_count=len(equity.time.str[:10].unique()),
        closing_prices=prices, fills_by_label=fills.groupby('label').agg(count=('shares', 'size'),
        shares=('shares', 'sum'), fees=('fee', 'sum')).to_dict('index'),
        same_seed_hold_reconciled=curve[-1]['equity'], last_fill=str(fills.iloc[-1].time))
    print(name, json.dumps(manifest['reconciliations'][name], ensure_ascii=True), flush=True)
ax.axhline(100000, color='gray', lw=.7)
ax.set_ylabel('Account equity (CNY)')
ax.set_title('v0628 | QMT 1-minute diagnostic | Current-universe / status bias')
ax.legend(fontsize=8, ncol=2)
ax.grid(alpha=.2)
ddax.set_ylabel('Drawdown (%)')
ddax.grid(alpha=.2)
fig.autofmt_xdate()
fig.tight_layout()
fig.savefig(OUT / 'equity_comparison.png', dpi=160)
plt.close(fig)
audit = json.loads((OUT / 'minute_audit.json').read_text())
files = [ROOT / path for path in ('backtest/prepare_v0628_qmt.py', 'backtest/replay_v0628_qmt.py',
    'backtest/dayt_exchange.py', 'tests/test_v0628_qmt_replay.py',
    'Stragety/MiniQMT_Stragety/DayT/DayT_v0628_NetCostRiskBudgetDayT.py')]
files += [OUT / name for name in ('daily_front.pkl', 'candidate_daily_raw.pkl', 'candidate_factors.pkl',
    'current_universe.json', 'calendar.json', 'daily_coverage.json', 'candidate_superset.json', 'candidate_details.json')]
files += [OUT / (code + '_1m_full.csv') for code in audit]
files.append(Path(__file__).resolve())
for path in files:
    with path.open('rb') as stream:
        manifest['sha256'][path.relative_to(ROOT).as_posix()] = hashlib.file_digest(stream, 'sha256').hexdigest()
manifest['minute_symbols_audited'] = len(audit)
manifest['minute_rows_audited'] = sum(record['rows'] for record in audit.values())
(OUT / 'manifest.json').write_text(json.dumps(manifest, ensure_ascii=False, indent=2), encoding='utf-8')
print('AUDITED', len(audit), manifest['minute_rows_audited'])
