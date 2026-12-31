"""Compare v0628 research interventions on the frozen QMT minute replay."""
import argparse
import importlib.util
import json
import os
from pathlib import Path
import sys
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from backtest import replay_v0628_qmt as replay

DATA = Path(__file__).resolve().parent
MODES = ('carry', 'caps', 'gate', 'seed_discount', 'seed_rebound', 'carry_caps')
CARRY_FIELDS = ('fstate', 'long_legs', 'short_legs', 'sell_fill_price', 'buyback_target',
                'buyback_target_pct', 'buyback_trigger_mult', 'buyback_tightened', 'dip_price',
                'bt_buy_fill_price', 'bt_sellback_target', 'bt_sell_peak_price')


def install(module, mode, broker_ref, counters):
    runner = module.StrategyRunner
    original_submit = runner._submit_order
    if mode in ('carry', 'carry_caps'):
        reset = runner._reset_previous_day
        initialize = runner._daily_init

        def carry_reset(self, today):
            if self.st.get('trade_date') != today and (self.st.get('long_legs') or self.st.get('short_legs')):
                self._research_carry = ({key: self.st.get(key) for key in CARRY_FIELDS}, self.execution_book)
                counters['carry_rollovers'] += 1
            reset(self, today)

        def carry_init(self):
            initialize(self)
            saved = getattr(self, '_research_carry', None)
            if not saved or not self.st.get('initialized'):
                return
            fields, book = saved
            self.st.update(fields)
            self.execution_book = book
            self._research_carry = None
            self._refresh_capacity()

        runner._reset_previous_day = carry_reset
        runner._daily_init = carry_init

    def submit(self, shares, price, label, style='COMPETE'):
        if label == 'FWD-T buy' and mode == 'gate' and not self.st.get('risk_on'):
            counters['blocked_risk_off_attempts'] += 1
            return 'SKIP', 0
        if label == 'FWD-T buy' and mode in ('carry', 'carry_caps') and self.has_open_legs():
            counters['blocked_existing_leg_attempts'] += 1
            return 'SKIP', 0
        self._research_cap_this_order = label == 'FWD-T buy' and mode in ('caps', 'carry_caps')
        try:
            return original_submit(self, shares, price, label, style)
        finally:
            self._research_cap_this_order = False

    runner._submit_order = submit
    if mode in ('caps', 'carry_caps'):
        clamp = runner._clamp_buy_shares

        def clamp_buy(self, planned, price):
            shares = clamp(self, planned, price)
            if not getattr(self, '_research_cap_this_order', False) or not shares:
                return shares
            broker = broker_ref[0]
            asset = broker.asset()
            position = broker.exchanges.get(self.stock_qmt)
            own = (position.shares if position else 0) * broker.ticks[self.stock_qmt]['lastPrice']
            # The synchronous replay serializes T orders and blocks them during a pending seed.
            room = min(asset.total_asset * .60 - asset.market_value, asset.total_asset * .25 - own)
            capped = min(shares, max(0, int(room / price / self.trade_lot)) * self.trade_lot)
            if capped < shares:
                counters['cap_reduced_attempts'] += 1
            return capped

        runner._clamp_buy_shares = clamp_buy


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode', choices=MODES)
    parser.add_argument('--slip-ticks', type=int, choices=(0, 1), default=0)
    args = parser.parse_args()
    out = DATA / 'optimizations' / (args.mode + ('_1tick' if args.slip_ticks else ''))
    out.mkdir(parents=True, exist_ok=True)
    (out / 'missing_minutes.json').unlink(missing_ok=True)
    gap_view = DATA / 'optimizations' / 'supplemental'
    inputs = DATA
    if (gap_view / 'candidate_details.json').exists():
        inputs = out / 'inputs'
        inputs.mkdir(exist_ok=True)
        inputs_to_link = ['daily_coverage.json', 'candidate_superset.json', 'daily_front.pkl',
                          'candidate_daily_raw.pkl', 'candidate_details.json', 'candidate_factors.pkl']
        inputs_to_link.extend(path.name for path in DATA.glob('*_1m_full.csv'))
        for name in inputs_to_link:
            source = gap_view / name
            if not source.exists():
                source = DATA / name
            destination = inputs / name
            if destination.exists():
                destination.unlink()
            os.link(source, destination)
    counters = dict.fromkeys(('carry_rollovers', 'blocked_existing_leg_attempts',
                             'blocked_risk_off_attempts', 'cap_reduced_attempts'), 0)
    broker_ref = []
    original_spec = importlib.util.spec_from_file_location
    original_candidate = replay.calculate_ma_candidate
    original_broker = replay.Broker

    class ResearchBroker(original_broker):
        def __init__(self, *values):
            super().__init__(*values)
            broker_ref.append(self)
            self.selection_code = None
            self.recent_closes = {}

        def snapshot(self, length, stock_code, **kwargs):
            self.selection_code = stock_code
            return super().snapshot(length, stock_code, **kwargs)

        def advance(self):
            phase = super().advance()
            if phase == 'PREOPEN':
                self.recent_closes.clear()
            if phase == 'CLOSE' and args.mode == 'seed_rebound':
                stamp = replay.Clock.time()
                for code, tick in self.ticks.items():
                    if tick['time'] != stamp * 1000:
                        continue
                    history = self.recent_closes.setdefault(code, [])
                    history.append((stamp, tick['lastPrice']))
                    del history[:-3]
            return phase

    def candidate(history, price):
        signal = original_candidate(history, price)
        if not signal or not signal['matched']:
            return signal
        if args.mode == 'seed_discount':
            return dict(signal, matched=signal['gap_pct'] >= -10.0)
        if args.mode == 'seed_rebound':
            broker = broker_ref[0]
            recent = broker.recent_closes.get(broker.selection_code, [])
            rising = (len(recent) == 3 and recent[2][0] == replay.Clock.time()
                      and recent[2][0] - recent[0][0] == 120
                      and recent[0][1] < recent[1][1] < recent[2][1])
            return dict(signal, matched=rising)
        return signal

    def controlled_spec(name, location, *values, **kwargs):
        spec = original_spec(name, location, *values, **kwargs)
        if Path(location).resolve() == replay.STRATEGY.resolve():
            execute = spec.loader.exec_module

            def controlled_execute(module):
                execute(module)
                install(module, args.mode, broker_ref, counters)
                module.calculate_ma_candidate = candidate

            spec.loader.exec_module = controlled_execute
        return spec

    with (patch.object(replay.importlib.util, 'spec_from_file_location', controlled_spec),
          patch.object(replay, 'Broker', ResearchBroker),
          patch.object(replay, 'calculate_ma_candidate', candidate),
          patch.object(sys, 'argv', ['replay', '--data', str(inputs), '--output', str(out),
                                    '--slip-ticks', str(args.slip_ticks)])):
        replay.main()
    result_path = out / 'result.json'
    result = json.loads(result_path.read_text(encoding='utf-8'))
    result.update(intervention=args.mode, counters=counters)
    result_path.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main()
