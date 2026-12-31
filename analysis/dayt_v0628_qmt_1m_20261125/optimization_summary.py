"""Verify completed research runs and compare account results."""
import csv
import json
from pathlib import Path

import pandas as pd
import matplotlib

matplotlib.use('Agg')
import matplotlib.pyplot as plt

DATA = Path(__file__).resolve().parent


def summarize(folder, name):
    result = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
    fills = pd.read_csv(folder / 'fills.csv')
    equity = pd.read_csv(folder / 'equity.csv')
    seeds = fills.loc[fills.label == 'SEED', ['time', 'stock_code', 'shares', 'price', 'fee']]
    cash = result['initial_cash'] - (fills.shares * fills.price).sum() - fills.fee.sum()
    cash += result['dividends_after_assumed_20pct_tax']
    assert abs(cash - equity.cash.iloc[-1]) < 1e-6, name
    assert equity.time.str[:10].nunique() == 242, name
    assert (result['start'], result['end']) == ('20251125', '20261124'), name
    assert abs(result['final_equity'] - equity.equity.iloc[-1]) < 1e-6, name
    drawdown = 1 - equity.equity / equity.equity.cummax().clip(lower=result['initial_cash'])
    assert abs(float(drawdown.max()) - result['max_drawdown']) < 1e-9, name
    grouped = fills.groupby('stock_code').shares.sum().to_dict()
    held = {position['stock_code']: position['volume'] for position in result['positions']}
    assert {code: qty for code, qty in grouped.items() if qty} == held, name
    exposure = 1 - equity.cash / equity.equity
    mark_mid = equity.loc[equity.time.str[:10] <= '2026-05-22', 'equity'].iloc[-1]
    return dict(name=name, equity=result['final_equity'], return_pct=result['return'] * 100,
                drawdown_pct=result['max_drawdown'] * 100, fills=len(fills), seed_fills=len(seeds),
                seed_value=float((seeds.shares * seeds.price).sum()),
                seed_hold_equity=result['same_seed_fills_buy_and_hold_equity'],
                t_increment=result['incremental_vs_holding_same_seed_fills'],
                fwd_buys=int((fills.label == 'FWD-T buy').sum()),
                fwd_net_shares=int(fills.loc[fills.label.str.startswith('FWD'), 'shares'].sum()),
                peak_exposure_pct=exposure.max() * 100, final_exposure_pct=exposure.iloc[-1] * 100,
                final_cash=float(cash), fees=result['fees'], first_period_pct=(mark_mid/100000-1)*100,
                second_period_pct=(result['final_equity']/mark_mid-1)*100,
                counters=result.get('counters', {})), seeds


def main():
    rows = []
    baseline_seeds = {}
    baseline_hash = json.loads((DATA / 'base' / 'result.json').read_text(encoding='utf-8'))['strategy_sha256']
    folders = [DATA / key for key in ('base', 'stress_1tick', 'no_fwd_control')]
    folders += sorted((DATA / 'optimizations').iterdir())
    for folder in folders:
        if not (folder / 'result.json').exists():
            continue
        metadata = json.loads((folder / 'result.json').read_text(encoding='utf-8'))
        assert metadata['strategy_sha256'] == baseline_hash, folder
        row, seeds = summarize(folder, folder.name)
        stress = folder.name == 'stress_1tick' or folder.name.endswith('_1tick')
        if folder.name in ('base', 'stress_1tick'):
            baseline_seeds[stress] = seeds
        row['same_seeds'] = seeds.reset_index(drop=True).equals(baseline_seeds[stress].reset_index(drop=True))
        rows.append(row)
    result = DATA / 'optimizations' / 'summary.json'
    result.write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding='utf-8')
    with result.with_suffix('.csv').open('w', newline='', encoding='utf-8') as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    display = {
        'base': 'Original', 'no_fwd_control': 'No new FWD-T', 'carry': 'Carry open legs',
        'caps': 'Entry exposure caps', 'carry_caps': 'Carry + caps', 'gate': 'Risk-on gate',
        'seed_discount': 'Seed discount cap', 'seed_rebound': 'Seed rebound',
        'stress_1tick': 'Original + 1 tick', 'carry_1tick': 'Carry + 1 tick',
        'caps_1tick': 'Caps + 1 tick', 'carry_caps_1tick': 'Carry + caps + 1 tick',
    }
    fig, axes = plt.subplots(1, 2, figsize=(12, max(4, .38 * len(rows))), sharey=True)
    for axis, key, title in zip(axes, ('return_pct', 'drawdown_pct'), ('Return (%)', 'Maximum drawdown (%)')):
        axis.barh([display[row['name']] for row in rows], [row[key] for row in rows],
                  color=['#59798d' if row['name'].endswith('1tick') else '#2475a7' for row in rows])
        axis.set_title(title)
        axis.grid(axis='x', alpha=.2)
    axes[0].invert_yaxis()
    fig.suptitle('v0628 optimization experiment | QMT 1-minute replay')
    fig.tight_layout()
    fig.savefig(result.with_suffix('.png'), dpi=150)
    plt.close(fig)
    for row in rows:
        print(row['name'], ' '.join(f'{key}={row[key]:.2f}' for key in (
            'return_pct', 'drawdown_pct', 'peak_exposure_pct', 't_increment', 'seed_hold_equity')),
              'same_seeds=', row['same_seeds'], row['counters'], flush=True)


if __name__ == '__main__':
    main()
