"""Reproduce v1 on frozen daily data and independently audited QMT minutes.

python -m Stragety.RedisQMT.ReboundReversal.research.replay --scan
python -m Stragety.RedisQMT.ReboundReversal.research.replay --run
No trader, broker, submit or cancel API is called. Minute acquisition uses Pipe.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path
import sys

import pandas as pd

from .. import ReboundReversal_v1_Confirmation as policy
from ..core import runtime
from Stragety.RedisQMT.A144.core.dual_regime_execution import Journal, fee, new_state
from Stragety.RedisQMT.A144.core.dual_regime_runtime import normalize, TIMES
from Stragety.RedisQMT.A144.core.suspensions import suspension_valuations

ROOT = Path(__file__).resolve().parents[4]
CACHE = ROOT / 'output/analysis/a144_v12_recent3m_20261104'
OUT = ROOT / 'output/analysis/rebound_v1_20261116'


def save(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT / name).write_text(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), encoding='utf-8')


class Archive:
    def __init__(self):
        self.details = json.loads((ROOT / 'output/analysis/a144_v13_optimization_20261104/ipo_details.json').read_text(encoding='utf-8'))['details']
        self.live = None
        if (OUT / 'instrument_details.json').exists():
            self.details.update(json.loads((OUT / 'instrument_details.json').read_text(encoding='utf-8'))['details'])
        self.frames = {}
        self.hashes = {}
        for path in (CACHE / 'daily').glob('*.pkl'):
            code, adjustment = path.stem.rsplit('_', 1)
            frame = pd.read_pickle(path)
            frame.index = frame.stime.astype(str)
            listing = str(self.details.get(code, {}).get('OpenDate', ''))
            if len(listing) == 8:
                before = frame.loc[frame.index < listing, ['open','high','low','close','volume','amount']]
                if not before[['volume','amount']].eq(0).all().all():
                    raise ValueError('Nonzero pre-IPO history: ' + code)
                frame = frame.loc[frame.index >= listing]
            self.frames[code, adjustment] = frame
            self.hashes[str(path.relative_to(ROOT))] = hashlib.sha256(path.read_bytes()).hexdigest()
        self.dates = list(self.frames['000905.SH', 'none'].index)
        self.sessions = pd.read_csv(CACHE / 'equity.csv', dtype={'date':str}).date.tolist()
        self.features = {}
        for (code, adjustment), frame in self.frames.items():
            if adjustment != 'front' or frame.empty:
                continue
            clean = suspension_valuations(normalize(frame, self.sessions[-1]), code, self.dates)
            self.features[code] = policy.indicators(clean)

    def get_trading_dates(self, exchange, end_time, count):
        return [date for date in self.dates if date <= end_time][-count:]

    def get_instrument_detail(self, code):
        if code not in self.details:
            if self.live is None:
                sys.path.insert(0,str(ROOT/'integrations/bigqmt_pipe/src'))
                from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
                assert load_client_config()['redis_config']['transport']=='pipe'
                _,self.live=configure()
            self.details[code]=self.live.get_instrument_detail(code)
            save('instrument_details.json',dict(source='Archived 2026-11-04 plus local Pipe 2026-11-16; NOT point-in-time ST history',details=self.details))
        return self.details[code]

    def get_market_data_ex(self, fields, codes, period, end_time='', count=300, dividend_type='none', **kwargs):
        assert period == '1d'
        result = {}
        for code in codes:
            frame = self.frames[code, dividend_type].loc[:end_time].tail(count).copy()
            frame.attrs['code'] = code
            result[code] = frame
        return result


def scan(archive):
    # All indicators are causal finite-window calculations. Cache their full
    # series, then expose only the exact dates passed to the production policy.
    original = policy.indicators
    original_universe = runtime.load_universe
    def bounded_universe(path,dates,today,lookback=5):
        members,current=original_universe(path,dates,today,lookback)
        # The v1 gate only depends on the latest four breadth observations;
        # retain seven dates to match live's bounded official refresh window.
        return {date:codes for date,codes in members.items() if date in dates[-7:]},current
    runtime.load_universe=bounded_universe
    policy.indicators = lambda frame: archive.features[frame.attrs['code']].reindex(frame.index).copy()
    plans = {}
    try:
        for day in archive.sessions:
            histories, candidates, dates = runtime.prepare(archive, policy, CACHE / 'membership.json', day)
            plans[day] = dict(candidates=candidates, dates=dates,
                enabled=bool(next(iter(histories.values())).market_enabled.iloc[-1]))
            save('plans_partial.json',plans)
            print('SCANNED', day, 'candidates', len(candidates), flush=True)
    finally:
        policy.indicators = original
        runtime.load_universe=original_universe
    save('plans.json', plans)
    save('daily_hashes.json', archive.hashes)
    return plans


def minutes(code, day, data=None):
    folder = OUT / 'minutes'
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / f'{code}_{day}.pkl'
    if path.exists():
        frame = pd.read_pickle(path)
    else:
        if data is None:
            raise ValueError('Missing audited minutes: ' + str(path))
        frame = runtime.request(data, [code], '1m', day+'150000', -1, day+'093100').get(code)
        frame = normalize(frame, day+'150000', daily=False)
        if list(frame.index) != [day+value for value in TIMES]:
            raise ValueError('Incomplete minute session: ' + code + ':' + day)
        frame.to_pickle(path)
    frame = normalize(frame, day+'150000', daily=False)
    if list(frame.index) != [day+value for value in TIMES]:
        raise ValueError('Incomplete minute session: ' + code + ':' + day)
    return frame


def load_sessions(codes, day, data):
    folder=OUT/'minutes'
    folder.mkdir(parents=True,exist_ok=True)
    missing=[code for code in sorted(codes) if not (folder/f'{code}_{day}.pkl').exists()]
    for offset in range(0,len(missing),20):
        batch=missing[offset:offset+20]
        raw=runtime.request(data,batch,'1m',day+'150000',-1,day+'093100')
        incomplete=[code for code in batch if raw.get(code) is None or
                    list(raw[code].index.astype(str)) != [day+value for value in TIMES]]
        if incomplete:
            reply=data.client.call('download_history_data2',dict(stock_list=incomplete,period='1m',
                start_time=day,end_time=day),timeout_seconds=60)
            if not reply:
                raise ValueError('QMT minute supplementation rejected: '+str(incomplete))
            raw.update(runtime.request(data,incomplete,'1m',day+'150000',-1,day+'093100'))
        for code in batch:
            frame=normalize(raw.get(code),day+'150000',daily=False)
            if list(frame.index) != [day+value for value in TIMES]:
                raise ValueError('Incomplete minute session after one download: '+code+':'+day)
            frame.to_pickle(folder/f'{code}_{day}.pkl')
        print('MINUTES_VERIFIED',day,min(offset+20,len(missing)),'/',len(missing),flush=True)
    auction_folder=OUT/'auction'
    auction_folder.mkdir(parents=True,exist_ok=True)
    auction_missing=[code for code in sorted(codes) if not (auction_folder/f'{code}_{day}.pkl').exists()]
    if data is not None:
        for offset in range(0,len(auction_missing),40):
            batch=auction_missing[offset:offset+40]
            raw=runtime.request(data,batch,'1m',day+'093000',-1,day+'093000')
            for code in batch:
                frame=raw.get(code)
                if frame is None:
                    frame=pd.DataFrame(columns=['open','high','low','close','volume','amount'])
                if not frame.empty:
                    frame=normalize(frame,day+'093000',daily=False)
                    if list(frame.index)!=[day+'093000']:
                        raise ValueError('Invalid opening auction row: '+code+':'+day)
                frame.to_pickle(auction_folder/f'{code}_{day}.pkl')
    return {code:minutes(code,day) for code in codes}


def replay(archive, plans, capital, slip, data, output=None):
    state = new_state('OFFLINE', capital, policy.STRATEGY)
    state['setups'] = {}
    journal = Journal(OUT / 'offline_unused.json', state)
    equity = []
    orders = []
    audit = {}
    minute_curve=[]
    minute_peak=capital
    minute_drawdown=0.
    benchmark = normalize(archive.frames['000905.SH','none'].tail(330), archive.sessions[-1])
    for day, plan in plans.items():
        prior = plan['dates'][-2]
        settled={code:p['quantity'] for code,p in state['positions'].items()}
        codes = set(plan['candidates']) | set(state['positions'])
        full = load_sessions(codes,day,data)
        for code in codes:
            path = OUT / 'minutes' / f'{code}_{day}.pkl'
            daily=archive.frames[code,'none'].loc[day]
            frame=full[code]
            auction_path=OUT/'auction'/f'{code}_{day}.pkl'
            total=pd.concat([pd.read_pickle(auction_path),frame]) if auction_path.exists() else frame
            if (not math.isclose(float(frame.close.iloc[-1]),float(daily.close),abs_tol=1e-5)
                    or abs(float(total.volume.sum())-float(daily.volume))>1
                    or not math.isclose(float(total.amount.sum()),float(daily.amount),rel_tol=.001,abs_tol=1.)
                    or not math.isclose(float(total.high.max()),float(daily.high),abs_tol=1e-5)
                    or not math.isclose(float(total.low.min()),float(daily.low),abs_tol=1e-5)):
                raise ValueError('Minute/daily OHLC-volume mismatch: '+code+':'+day)
            audit[code+'_'+day] = dict(sha256=hashlib.sha256(path.read_bytes()).hexdigest(), rows=240,
                auction_sha256=hashlib.sha256(auction_path.read_bytes()).hexdigest() if auction_path.exists() else None,
                first=str(full[code].index[0]), last=str(full[code].index[-1]),
                source='Local Big QMT Pipe; cached artifact', archive_mtime_ns=path.stat().st_mtime_ns)
        histories = {}
        for code in codes:
            history = archive.features[code].loc[:prior].tail(300).copy()
            raw = archive.frames[code,'none']
            history['raw_close'] = raw.close
            history['benchmark_ret10'] = benchmark.close.pct_change(10, fill_method=None)
            history['below20_twice'] = history.close.lt(history.ma20) & history.close.shift().lt(history.ma20.shift())
            history['market_enabled'] = plan['enabled']
            histories[code] = history
        for index, value in enumerate(TIMES[:-1]):
            signal = day+value
            stamp = day+TIMES[index+1]
            if not ('093200' <= stamp[8:] <= '113000' or '130100' <= stamp[8:] <= '145700'):
                continue
            bars = {code:frame.loc[:signal] for code,frame in full.items()}
            actual = {code:dict(quantity=p['quantity'],sellable=min(p['quantity'],settled.get(code,0)))
                      for code,p in state['positions'].items()}
            created = runtime.intents(policy,journal,histories,plan['candidates'],plan['dates'],bars,
                                      actual,state['cash'],stamp,signal)
            for intent in created:
                intent.update(key=f'{policy.STRATEGY}-{signal}-{intent["code"]}-{intent["side"]}',
                    execution_stamp=stamp,date=day,sleeve='primary')
                bar = full[intent['code']].loc[stamp]
                buy = intent['side']=='BUY'
                quantity = min(intent['quantity'],math.floor(float(bar.volume)*.05)*100)
                # Single-price locked bars are not assumed executable.
                if bar.high == bar.low or (buy and bar.low>intent['limit']) or (not buy and bar.high<intent['limit']):
                    quantity=0
                price = min(intent['limit'],bar.open*(1+slip)) if buy else max(intent['limit'],bar.open*(1-slip))
                price = min(float(bar.high),max(float(bar.low),float(price)))
                price = (math.ceil(price*100-1e-8) if buy else math.floor(price*100+1e-8))/100
                if price < bar.low-1e-8 or price > bar.high+1e-8 or (buy and price>intent['limit']) or (not buy and price<intent['limit']):
                    quantity=0
                if buy:
                    while quantity and quantity*price+fee(quantity*price,'BUY',day,'primary')>state['cash']:
                        quantity-=100
                else:
                    quantity=min(quantity,actual[intent['code']]['sellable'])
                orders.append(dict(intent,filled=quantity,price=price))
                if quantity:
                    journal.apply_fill(intent,quantity,quantity*price,fee(quantity*price,intent['side'],day,'primary'),day)
                    if not buy:
                        settled[intent['code']]-=quantity
                    runtime.synchronize(journal)
            marked=state['cash']+sum(p['quantity']*float(full[code].loc[stamp,'close']) for code,p in state['positions'].items())
            minute_peak=max(minute_peak,marked)
            minute_drawdown=max(minute_drawdown,1-marked/minute_peak)
            minute_curve.append(dict(stamp=stamp,equity=marked))
        value = state['cash']+sum(p['quantity']*float(full[code].close.iloc[-1]) for code,p in state['positions'].items())
        equity.append(dict(date=day,cash=state['cash'],equity=value,positions=len(state['positions'])))
        print('REPLAY',capital,day,'equity',round(value,2),'positions',len(state['positions']),flush=True)
    save('minute_audit.json',audit)
    expected_cash=capital+sum((1 if fill['side']=='SELL' else -1)*fill['notional']-fill['estimated_fee'] for fill in state['fills'])
    if not math.isclose(state['cash'],expected_cash,abs_tol=1e-7):
        raise ValueError('Independent fill-to-cash reconciliation failed')
    curve=pd.DataFrame(equity)
    peak=curve.equity.cummax().clip(lower=capital)
    summary=dict(capital=capital,slippage=slip,start=archive.sessions[0],end=archive.sessions[-1],
        ending_equity=float(curve.equity.iloc[-1]),return_pct=float((curve.equity.iloc[-1]/capital-1)*100),
        max_drawdown_pct=float((1-curve.equity/peak).max()*100),closed_trades=len(state['trades']),
        max_minute_drawdown_pct=minute_drawdown*100,
        wins=sum(t['pnl']>0 for t in state['trades']),fills=len(state['fills']),orders=len(orders),
        open_positions=len(state['positions']),fees=sum(f['estimated_fee'] for f in state['fills']))
    tag=f'{int(capital)}_{slip}'
    csv_output=OUT if output is None else Path(output)
    curve.to_csv(csv_output/f'equity_{tag}.csv',index=False)
    pd.DataFrame(minute_curve).to_csv(csv_output/f'minute_equity_{tag}.csv',index=False)
    save(f'orders_{tag}.json',orders)
    save(f'state_{tag}.json',state)
    save(f'summary_{tag}.json',summary)
    print('RESULT',json.dumps(summary),flush=True)


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--scan',action='store_true')
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--capital',type=float,default=2500.)
    parser.add_argument('--slip',type=float,default=.001)
    args=parser.parse_args()
    archive=Archive()
    plans=scan(archive) if args.scan else json.loads((OUT/'plans.json').read_text(encoding='utf-8'))
    if args.run:
        sys.path.insert(0,str(ROOT/'integrations/bigqmt_pipe/src'))
        from bigqmt_signal_trader.xtquant_compat import configure,load_client_config
        assert load_client_config()['redis_config']['transport']=='pipe'
        _,data=configure()
        replay(archive,plans,args.capital,args.slip,data)


if __name__=='__main__':
    main()
