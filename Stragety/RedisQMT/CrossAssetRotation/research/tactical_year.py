"""One-year independent ETF policy replay; strictly requires verified manifest.

python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window year
python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window known
python -m Stragety.RedisQMT.CrossAssetRotation.research.tactical_year --window new
No connection to QMT, broker or Redis. Known-halt padding is valuation only.
"""
import argparse
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from .. import ETFTactical_v2_MacroRepair as policy
from .. import ETFTactical_v3_IndexAgnostic as agnostic
from .. import ETFTactical_v4_CommodityTrend as trend
from .. import ETFTactical_v5_ChannelBreakout as breakout_policy
from .. import ETFTactical_v6_PortfolioBrake as brake_policy
from .. import ETFTactical_v7_AnnualRiskBudget as annual_policy
from .. import ETFTactical_v8_CrossAssetTrend as cross_policy
from .. import ETFTactical_v14_CommodityRecoveryRearm as recovery_policy
from .. import ETFTactical_v15_ProtectedMomentumHandoff as handoff_policy
from Stragety.RedisQMT.SectorTrend import SectorTrend_v1_WeeklyLeadership as sector_policy
from Stragety.RedisQMT.SectorTrend import SectorRebound_v2_PanicRepair as sector_rebound_policy
from Stragety.RedisQMT.SectorTrend.core.corporate_actions import adjusted_daily,apply_actions,load_actions,receivable_value
from ..core.halts import halted,regular_labels
from .year_data import OUT as DATA,PREFLIGHT,ROOT
from Stragety.RedisQMT.A144.core.dual_regime_execution import Journal,new_state,fee
from Stragety.RedisQMT.A144.core.dual_regime_runtime import normalize,TIMES,build_intents
from Stragety.RedisQMT.A144.research.replay_frozen_window import FrozenMarket,execution

OUT=ROOT/'output/analysis/etf_tactical_year_20261117'


def valuation_frame(real,code,day,previous_close,closing_mark=None):
    if list(real.index)!=regular_labels(code,day):
        raise ValueError('Verified minute labels changed: '+code+':'+day)
    result=real.reindex([day+t for t in TIMES]).copy()
    result['tradable']=result.index.isin(real.index)
    last=previous_close
    for stamp in result.index:
        if result.loc[stamp,'tradable']:
            last=float(result.loc[stamp,'close'])
        else:
            if not halted(code,stamp):
                raise ValueError('Unknown missing minute: '+code+':'+stamp)
            result.loc[stamp,['open','high','low','close','volume','amount']]=[last,last,last,last,0.,0.]
    if closing_mark is not None:
        if not halted(code,day+'150000') or abs(float(closing_mark)-last)>.0010001:
            raise ValueError('Unverified suspended closing mark')
        result.loc[day+'150000',['open','high','low','close']]=float(closing_mark)
    return result


class Provider:
    def __init__(self,data=DATA,preflight=PREFLIGHT):
        self.manifest=json.loads((data/'manifest.json').read_text())
        if not self.manifest['complete']:
            raise ValueError('Annual data manifest is not complete; no return may be reported')
        self.sessions=self.manifest['sessions']
        self.daily={}
        for code in policy.CODES:
            path=preflight/f'{code}_daily.pkl'
            if hashlib.sha256(path.read_bytes()).hexdigest()!=self.manifest['daily_hashes'][code]:
                raise ValueError('Daily source hash changed')
            self.daily[code]=normalize(pd.read_pickle(path),self.sessions[-1])
        benchmark_path=preflight/'000905.SH_daily.pkl'
        if hashlib.sha256(benchmark_path.read_bytes()).hexdigest()!=self.manifest['daily_hashes']['000905.SH']:
            raise ValueError('Benchmark source hash changed')
        benchmark=normalize(pd.read_pickle(benchmark_path),self.sessions[-1])
        self.dates=list(benchmark.index)
        self.index_ok=benchmark.close.ge(benchmark.close.rolling(60).mean()).shift(1)
        self.minutes={}
        for record in self.manifest['verified']:
            code=record['code']
            if code not in policy.CODES:
                continue
            day=record['date']
            path=data/'minutes'/f'{code}_{day}.pkl'
            if hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
                raise ValueError('Minute source hash changed')
            real=normalize(pd.read_pickle(path),day+'150000',daily=False)
            prior=self.daily[code].loc[self.daily[code].index<day].close.iloc[-1]
            mark=record['daily_close'] if record.get('closing_mark_only') else None
            self.minutes[code,day]=valuation_frame(real,code,day,float(prior),mark)
        if len(self.minutes)!=len(self.sessions)*len(policy.CODES):
            raise ValueError('Incomplete year pool')

    def get_market_data_ex(self,field_list,stock_list,period,start_time='',end_time='',**kwargs):
        if period!='1m':
            raise ValueError('Unexpected period in recovery')
        dates=[day for day in self.sessions if start_time[:8]<=day<=end_time[:8]]
        result={}
        for code in stock_list:
            frame=pd.concat([self.minutes[code,day] for day in dates])
            result[code]=frame.loc[(frame.index>=start_time)&(frame.index<=end_time)]
        return result


class CausalYearMarket(FrozenMarket):
    def daily_at(self,day):
        if getattr(self,'actions',None):
            return adjusted_daily(self.xtdata.daily,day,self.actions)
        return {symbol:frame.loc[frame.index<day].tail(300) for symbol,frame in self.xtdata.daily.items()}

    def prepare(self,today,state):
        super().prepare(today,state)
        if getattr(self,'actions',None):
            self.daily=self.daily_at(today)
            self.secondary=self.policy.secondary_signals(self.daily,self.weak)

    def recover_secondary_exits(self,code,position,current):
        start=position.get('last_exit_signal',position['entry_stamp'])
        frames=[self.xtdata.minutes[code,day] for day in self.xtdata.sessions if start[:8]<=day<self.day]
        history=pd.concat(frames+[current])
        if not hasattr(self,'historical_signals'):
            self.historical_signals={}
        signals=self.historical_signals
        for stamp,row in history.loc[history.index>=start].iterrows():
            if stamp==position.get('last_exit_signal') or stamp<position['entry_stamp'] or stamp[8:]=='150000':
                continue
            day=stamp[:8]
            if day not in signals:
                daily=self.daily_at(day)
                signals[day]=self.policy.secondary_signals(daily,True)
                for symbol,value in signals[day].items():
                    value['recovery_ma5']=float(daily[symbol].close.tail(self.policy.REVERSION_RECOVERY_MA_DAYS).mean())
            day_age=sum(position['entry_date']<=value<day for value in self.dates)
            age=day_age*240+TIMES.index(stamp[8:])-TIMES.index(position['entry_stamp'][8:])
            reason=self.policy.secondary_exit(position,signals[day][code],row,stamp[8:],age)
            position['last_exit_signal']=stamp
            if reason:
                return reason
        return ''


def run(window,slip,index_agnostic=False,trend_only=False,breakout=False,sector=False,sector_rebound=False,portfolio_brake=False,capital=2500.,double_fees=False,annual_brake=False,from_date='',cross_trend=False,until_date='',recovery_rearm=False,protected_handoff=False):
    if not math.isfinite(capital) or capital<=0:
        raise ValueError('Capital must be finite and positive')
    global policy
    if index_agnostic:
        policy=agnostic
    if trend_only:
        policy=trend
    if breakout:
        policy=breakout_policy
    if portfolio_brake:
        policy=brake_policy
    if annual_brake or recovery_rearm or protected_handoff:
        policy=annual_policy
        annual_brake=True
        portfolio_brake=True
    if cross_trend:
        policy=cross_policy
        annual_brake=True
        portfolio_brake=True
    data=DATA
    preflight=PREFLIGHT
    sector_data=sector or sector_rebound
    if sector_data:
        policy=sector_rebound_policy if sector_rebound else sector_policy
        from Stragety.RedisQMT.SectorTrend.research.prepare_data import DATA as data,PREFLIGHT as preflight
    provider=Provider(data,preflight)
    index_trend=provider.index_ok.copy() if protected_handoff else None
    if index_agnostic or trend_only or breakout or sector_data or portfolio_brake:
        provider.index_ok[:]=False
    sessions=[day for day in provider.sessions if
        window=='year' or (window=='known' and '20260804'<=day<='20261103') or (window=='new' and day>'20261103')]
    if from_date:
        if window!='year' or from_date not in provider.sessions:
            raise ValueError('Diagnostic start must be a verified session and requires --window year')
        sessions=[day for day in sessions if day>=from_date]
    if until_date:
        if not from_date or until_date not in provider.sessions or until_date<from_date:
            raise ValueError('Diagnostic end must follow its start and be a verified session')
        sessions=[day for day in sessions if day<=until_date]
    destination=OUT/(('handoff240_' if protected_handoff else 'rearm240_' if recovery_rearm else 'cross240_' if cross_trend else 'annual240_' if annual_brake else 'brake240_' if portfolio_brake else 'sector_rebound_' if sector_rebound else 'sector_' if sector else 'breakout_' if breakout else 'trend_' if trend_only else 'agnostic_' if index_agnostic else '')+window+('_actions' if sector_data else '_causal')+(f'_capital{capital:g}' if capital!=2500. else '')+('_stress' if slip!=.001 else '')+('_doublefees' if double_fees else '')+('_from'+from_date if from_date else '')+('_until'+until_date if until_date else ''))
    destination.mkdir(parents=True,exist_ok=True)
    strategy_id=handoff_policy.STRATEGY if protected_handoff else recovery_policy.STRATEGY if recovery_rearm else policy.STRATEGY
    declaration=dict(strategy=strategy_id,capital=capital,window=window,sessions=sessions,slippage=slip,
        study_kind='fixed-start sensitivity diagnostic; not independent or full-year evidence' if from_date else 'declared window replay',
        fee_multiplier=2 if double_fees else 1,
        risk_reset='first session of each calendar year; real ledger retained' if annual_brake else 'none',
        macro='index-agnostic ETF policy' if index_agnostic or trend_only or breakout or sector_data or portfolio_brake else 'previous completed index close >= MA60 means cash; otherwise ETF repair/trend policy',
        settlement='T+1' if sector_data else 'T+0',
        strategy_source_sha256=hashlib.sha256(Path(policy.__file__).read_bytes()).hexdigest(),
        replay_source_sha256=hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        data_manifest_sha256=hashlib.sha256((data/'manifest.json').read_bytes()).hexdigest(),
        limitation='Raw ETF distributions not yet independently reconciled; no live or guaranteed returns')
    if recovery_rearm:
        source=Path(recovery_policy.__file__).read_bytes()
        declaration['recovery_source_sha256']=hashlib.sha256(source).hexdigest()
        (destination/'recovery_snapshot.py').write_bytes(source)
    if protected_handoff:
        source=Path(handoff_policy.__file__).read_bytes()
        declaration['handoff_source_sha256']=hashlib.sha256(source).hexdigest()
        (destination/'handoff_snapshot.py').write_bytes(source)
    (destination/'declaration.json').write_text(json.dumps(declaration,indent=2),encoding='utf-8')
    (destination/'strategy_snapshot.py').write_bytes(Path(policy.__file__).read_bytes())
    (destination/'replay_snapshot.py').write_bytes(Path(__file__).read_bytes())
    state=new_state('OFFLINE-ONLY',capital,strategy_id)
    journal=Journal(destination/'not_a_live_state.json',state)
    market=CausalYearMarket(provider,data/'not_used.json',policy)
    market.actions=load_actions(data) if sector_data else []
    if sector_data:
        declaration['corporate_actions_sha256']=hashlib.sha256((data/'corporate_actions.json').read_bytes()).hexdigest()
        (destination/'declaration.json').write_text(json.dumps(declaration,indent=2),encoding='utf-8')
    fills=[]
    curve=[]
    marks=[]
    peak=capital
    drawdown=0.
    for day in sessions:
        handoff=handoff_policy.handoff_cash(state,day) if protected_handoff else None
        day_policy=handoff_policy if handoff else policy
        day_brake=portfolio_brake and not handoff
        market.policy=day_policy
        if handoff:
            provider.index_ok.loc[day]=index_trend.loc[day]
        if annual_brake:
            state['risk_day']=day
        apply_actions(state,day,market.actions,provider.daily)
        market.prepare(day,state)
        if recovery_rearm:
            recovery_policy.prepare_rearm(state,day,market.daily,market.secondary)
        current={code:provider.minutes[code,day] for code in policy.CODES}
        first_value=state['cash']+receivable_value(state)+sum(p['quantity']*float(current[code].iloc[0].close)
            for code,p in state['positions'].items())
        peak=max(peak,first_value)
        drawdown=max(drawdown,1-first_value/peak)
        marks.append(dict(stamp=day+TIMES[0],equity=first_value))
        if day_brake and day_policy.update_risk(state,first_value):
            state.setdefault('risk_stop_signal',day+TIMES[0])
        for i in range(1,len(TIMES)):
            stamp=day+TIMES[i]
            signal=day+TIMES[i-1]
            if stamp[8:]<='145600':
                bars={code:frame.iloc[:i] for code,frame in current.items()}
                stopped=False
                if day_brake:
                    signal_equity=state['cash']+sum(p['quantity']*float(bars[code].iloc[-1].close)
                        for code,p in state['positions'].items())
                    stopped=day_policy.update_risk(state,signal_equity)
                    if stopped:
                        state.setdefault('risk_stop_signal',signal)
                        for position in state['positions'].values():
                            position['exit_reason']='portfolio-drawdown'
                        state['parents']={}
                actual={code:dict(quantity=p['quantity'],sellable=0 if sector_data and p['entry_date']==day else p['quantity'])
                        for code,p in state['positions'].items()}
                available=state['cash']-(handoff['reserve'] if handoff else 0.)
                saved_secondary=market.secondary
                if handoff and state['positions']:
                    # Permit continuation of the held parent without opening a second position.
                    market.secondary={code:dict(rule,leader=rule['leader'] and code in state['positions'])
                                      for code,rule in saved_secondary.items()}
                orders=build_intents(day_policy,market,journal,actual,max(0.,available),stamp,signal,bars)
                market.secondary=saved_secondary
                if stopped:
                    orders=[order for order in orders if order['side']=='SELL']
                    state['parents']={}
                for order in orders:
                    bar=current[order['code']].loc[stamp]
                    quantity,price=execution(order,bar,state,slip)
                    if not bool(bar.tradable) or bar.high==bar.low:
                        quantity=0
                    if double_fees and order['side']=='BUY' and quantity:
                        parent=state['parents'][order['code']]
                        budget=min(state['cash'],parent['budget']-parent['spent'])
                        while quantity and quantity*price+fee(quantity*price,'BUY',day,'secondary')*2>budget:
                            quantity-=100
                    if quantity:
                        charge=fee(quantity*price,order['side'],day,'secondary')*(2 if double_fees else 1)
                        journal.apply_fill(order,quantity,quantity*price,charge,day)
                        if handoff and state['cash']<handoff['reserve']-1e-6:
                            raise ValueError('Protected cash floor violated')
                        if order['side']=='SELL' and order['code'] not in state['positions']:
                            trade=state['trades'][-1]
                            trade['pnl']+=trade.get('dividend_cash',0.)
                        fills.append(dict(order,filled=quantity,price=price,fee=charge))
            value=state['cash']+receivable_value(state)+sum(p['quantity']*float(current[code].loc[stamp,'close']) for code,p in state['positions'].items())
            peak=max(peak,value)
            drawdown=max(drawdown,1-value/peak)
            marks.append(dict(stamp=stamp,equity=value))
            if day_brake and day_policy.update_risk(state,value):
                state.setdefault('risk_stop_signal',stamp)
        for code,position in state['positions'].items():
            if not position['exit_reason']:
                position['exit_reason']=market.recover_secondary_exits(code,position,current[code])
        curve.append(dict(date=day,equity=value,cash=state['cash']))
        print('YEAR',day,round(value,2),flush=True)
    expected=capital+sum((f['notional'] if f['side']=='SELL' else -f['notional'])-f['estimated_fee'] for f in state['fills'])
    expected+=sum(item['amount'] for item in state.get('dividend_payments',[]))
    assert math.isclose(state['cash'],expected,abs_tol=1e-6)
    summary=dict(window=window,start=sessions[0],end=sessions[-1],sessions=len(sessions),capital=capital,
        ending_equity=value,return_pct=(value/capital-1)*100,
        annualized_pct=None if from_date else ((value/capital)**(244/len(sessions))-1)*100,
        max_minute_drawdown_pct=drawdown*100,trades=len(state['trades']),wins=sum(t['pnl']>0 for t in state['trades']),
        fees=sum(f['fee'] for f in fills),open_positions=len(state['positions']))
    for name,data in (('summary',summary),('state',state),('fills',fills)):
        (destination/f'{name}.json').write_text(json.dumps(data,indent=2,allow_nan=False),encoding='utf-8')
    pd.DataFrame(curve).to_csv(destination/'equity.csv',index=False)
    pd.DataFrame(marks).to_csv(destination/'minute_equity.csv',index=False)
    print('RESULT',json.dumps(summary),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--window',choices=('year','known','new'),default='year')
    parser.add_argument('--slip',type=float,default=.001)
    parser.add_argument('--capital',type=float,default=2500.)
    parser.add_argument('--double-fees',action='store_true')
    parser.add_argument('--from-date',default='',help='Verified session YYYYMMDD; start sensitivity diagnostic only, no annualization')
    parser.add_argument('--until-date',default='',help='Verified end session for an explicit diagnostic start; no annualization')
    variants=parser.add_mutually_exclusive_group()
    variants.add_argument('--index-agnostic',action='store_true')
    variants.add_argument('--trend-only',action='store_true')
    variants.add_argument('--breakout',action='store_true')
    variants.add_argument('--sector',action='store_true')
    variants.add_argument('--sector-rebound',action='store_true')
    variants.add_argument('--portfolio-brake',action='store_true')
    variants.add_argument('--annual-brake',action='store_true')
    variants.add_argument('--cross-trend',action='store_true')
    variants.add_argument('--recovery-rearm',action='store_true')
    variants.add_argument('--protected-handoff',action='store_true')
    args=parser.parse_args()
    run(args.window,args.slip,args.index_agnostic,args.trend_only,args.breakout,args.sector,args.sector_rebound,args.portfolio_brake,args.capital,args.double_fees,args.annual_brake,args.from_date,args.cross_trend,args.until_date,args.recovery_rearm,args.protected_handoff)
