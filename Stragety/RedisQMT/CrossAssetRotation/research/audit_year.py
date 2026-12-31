"""Independent fill/cash/full-240-minute mark audit, without strategy signal calls.

python -m Stragety.RedisQMT.CrossAssetRotation.research.audit_year --result trend_year_causal
python -m Stragety.RedisQMT.CrossAssetRotation.research.audit_year --result sector_year_causal --sector
"""
import argparse
from collections import defaultdict
import hashlib
import json
import math

import pandas as pd

from .year_data import ROOT
from .tactical_year import OUT,valuation_frame
from Stragety.RedisQMT.A144.core.dual_regime_runtime import TIMES,normalize


def audit(result,sector=False):
    destination=OUT/result
    data=ROOT/('output/analysis/sector_year_20251117_20261116' if sector else 'output/analysis/etf_year_20251117_20261116')
    manifest=json.loads((data/'manifest.json').read_text())
    declaration=json.loads((destination/'declaration.json').read_text())
    summary=json.loads((destination/'summary.json').read_text())
    state=json.loads((destination/'state.json').read_text())
    for filename,key in (('strategy_snapshot.py','strategy_source_sha256'),('replay_snapshot.py','replay_source_sha256')):
        path=destination/filename
        if path.exists() and hashlib.sha256(path.read_bytes()).hexdigest()!=declaration[key]:
            raise ValueError('Source snapshot hash mismatch')
    recovery=declaration['strategy']=='ETFTACTICALV14'
    protected_handoff=declaration['strategy']=='ETFTACTICALV15'
    if recovery and hashlib.sha256((destination/'recovery_snapshot.py').read_bytes()).hexdigest()!=declaration['recovery_source_sha256']:
        raise ValueError('Recovery source snapshot hash mismatch')
    if protected_handoff and hashlib.sha256((destination/'handoff_snapshot.py').read_bytes()).hexdigest()!=declaration['handoff_source_sha256']:
        raise ValueError('Handoff source snapshot hash mismatch')
    events=[]
    if 'corporate_actions_sha256' in declaration:
        source=data/'corporate_actions.json'
        if hashlib.sha256(source.read_bytes()).hexdigest()!=declaration['corporate_actions_sha256']:
            raise ValueError('Corporate action registry changed')
        events=json.loads(source.read_text())['events']
    if hashlib.sha256((data/'manifest.json').read_bytes()).hexdigest()!=declaration['data_manifest_sha256']:
        raise ValueError('Input manifest changed')
    if not manifest['complete']:
        raise ValueError('Incomplete data')
    records={(row['code'],row['date']):row for row in manifest['verified']}
    fills=defaultdict(list)
    for fill in json.loads((destination/'fills.json').read_text()):
        stamp=fill['execution_stamp']
        signal=fill['signal']
        if stamp[:8]!=signal[:8] or TIMES.index(stamp[8:])!=TIMES.index(signal[8:])+1:
            raise ValueError('Fill was not the next minute')
        fills[stamp].append(fill)
    daily={}
    preflight=ROOT/('output/analysis/sector_year_preflight_20261117' if sector else 'output/analysis/etf_year_preflight_20261117')
    traded={fill['code'] for values in fills.values() for fill in values}
    recovery_codes=('159980.SZ','159981.SZ','159985.SZ')
    verify_codes=traded|set(recovery_codes if recovery or protected_handoff else ())
    if protected_handoff:
        verify_codes.add('000905.SH')
    for code in verify_codes:
        path=preflight/f'{code}_daily.pkl'
        if hashlib.sha256(path.read_bytes()).hexdigest()!=manifest['daily_hashes'][code]:
            raise ValueError('Daily hash changed')
        daily[code]=normalize(pd.read_pickle(path),summary['end'])
    cash=float(summary['capital'])
    positions={}
    bought_today=defaultdict(int)
    curve=[]
    high=cash
    drawdown=0.
    brake_signal=None
    has_annual_brake=declaration['strategy'] in ('ETFTACTICALV7','ETFTACTICALV8','ETFTACTICALV14','ETFTACTICALV15')
    has_brake=has_annual_brake or declaration['strategy']=='ETFTACTICALV6'
    risk_high=cash
    risk_year=None
    risk_cycles=[]
    fee_total=0.
    fill_count=0
    receivables=[]
    flat_days=0
    rearmed_years=set()
    rebuilt_recovery=[]
    rebuilt_handoff=None
    min_post_handoff_cash=None
    for day in declaration['sessions']:
        if protected_handoff and rebuilt_handoff is None and brake_signal and not positions:
            rebuilt_handoff=dict(day=day,from_stop=brake_signal,starting_cash=cash,reserve=cash*.75)
            min_post_handoff_cash=cash
        if has_annual_brake and rebuilt_handoff is None and risk_year!=day[:4]:
            if risk_year is not None:
                risk_cycles.append(dict(year=risk_year,peak=risk_high,stopped=brake_signal is not None,stop_signal=brake_signal))
            risk_year=day[:4]
            risk_high=None
            brake_signal=None
            flat_days=0
        elif recovery and brake_signal and not positions and risk_year not in rearmed_years:
            if flat_days>=20:
                bread=0
                eligible={}
                for code in recovery_codes:
                    history=daily[code].loc[daily[code].index<day].tail(61)
                    price=float(history.close.iloc[-1])
                    average=float(history.close.tail(20).mean())
                    bread+=int(price>average)
                    score=price/float(history.close.iloc[0])-1
                    if price>average>float(history.close.tail(60).mean()) and score>0 and history.amount.tail(20).mean()>=3e7:
                        eligible[code]=(score,history.close)
                leader=max(eligible,key=lambda code:eligible[code][0]) if eligible else None
                closes=eligible[leader][1] if leader else None
                if bread>=2 and closes is not None and closes.iloc[-1]>closes.iloc[-21:-1].max():
                    rebuilt_recovery.append(dict(date=day,leader=leader,flat_sessions=flat_days,breadth=bread,
                                                 signal_asof=str(closes.index[-1]),prior_stop=brake_signal,cash=cash))
                    risk_high=cash
                    brake_signal=None
                    rearmed_years.add(risk_year)
            flat_days+=1
        else:
            flat_days=0
        bought_today.clear()
        for event in events:
            code=event['code']
            if event['ex_date']==day and code in positions:
                amount=positions[code]*event['cash_per_share']
                if amount:
                    receivables.append(dict(amount=amount,pay_date=event['pay_date']))
                positions[code]=int(positions[code]*event['ratio'])
        for item in list(receivables):
            if item['pay_date']<=day:
                cash+=item['amount']
                receivables.remove(item)
        minutes={}
        for code in traded:
            record=records[code,day]
            path=data/'minutes'/f'{code}_{day}.pkl'
            if hashlib.sha256(path.read_bytes()).hexdigest()!=record['sha256']:
                raise ValueError('Minute hash changed')
            real=normalize(pd.read_pickle(path),day+'150000',daily=False)
            prior=float(daily[code].loc[daily[code].index<day].close.iloc[-1])
            mark=record['daily_close'] if record.get('closing_mark_only') else None
            minutes[code]=valuation_frame(real,code,day,prior,mark)
        for time in TIMES:
            stamp=day+time
            for fill in fills.pop(stamp,[]):
                code=fill['code']
                bar=minutes[code].loc[stamp]
                quantity=fill['filled']
                price=fill['price']
                buy=fill['side']=='BUY'
                if has_brake and brake_signal and buy and rebuilt_handoff is None:
                    raise ValueError('New buy after account drawdown brake')
                if quantity<=0 or quantity%100 or not bar.tradable or bar.high==bar.low:
                    raise ValueError('Illegal quantity, halt or locked-bar fill')
                if quantity>math.floor(float(bar.volume)*.05)*100:
                    raise ValueError('Current-minute capacity exceeded')
                if not float(bar.low)-1e-9<=price<=float(bar.high)+1e-9:
                    raise ValueError('Fill outside actual minute range')
                if (buy and price>fill['limit']+1e-9) or (not buy and price<fill['limit']-1e-9):
                    raise ValueError('Limit violation')
                charge=max(5.,quantity*price*.0001)*declaration.get('fee_multiplier',1)
                if not math.isclose(charge,fill['fee'],abs_tol=1e-7):
                    raise ValueError('Fee mismatch')
                if buy:
                    cash-=quantity*price+charge
                    if rebuilt_handoff:
                        if cash<rebuilt_handoff['reserve']-1e-6 or any(held!=code for held in positions):
                            raise ValueError('Handoff cash protection or portfolio width violated')
                        index=daily['000905.SH'].loc[daily['000905.SH'].index<day].close.tail(60)
                        if len(index)!=60 or index.iloc[-1]>=index.mean():
                            raise ValueError('Handoff buy lacks weak index confirmation')
                        qualify={}
                        for symbol in recovery_codes:
                            hist=daily[symbol].loc[daily[symbol].index<day].tail(21)
                            last=hist.close.iloc[-1]
                            momentum=last/hist.close.iloc[0]-1
                            if last>hist.close.tail(20).mean() and momentum>0 and hist.amount.tail(20).mean()>=3e7:
                                qualify[symbol]=momentum
                        if not qualify or max(qualify,key=qualify.get)!=code:
                            raise ValueError('Handoff buy failed independent commodity ranking')
                        min_post_handoff_cash=min(min_post_handoff_cash,cash)
                    positions[code]=positions.get(code,0)+quantity
                    bought_today[code]+=quantity
                else:
                    sellable=positions.get(code,0)-(bought_today[code] if sector else 0)
                    if quantity>sellable:
                        raise ValueError('Position or T+1 violation')
                    positions[code]-=quantity
                    if positions[code]==0:
                        del positions[code]
                    cash+=quantity*price-charge
                if cash<-.000001:
                    raise ValueError('Borrowed cash')
                fee_total+=charge
                fill_count+=1
            equity=cash+sum(item['amount'] for item in receivables)+sum(quantity*float(minutes[code].loc[stamp,'close']) for code,quantity in positions.items())
            high=max(high,equity)
            drawdown=max(drawdown,1-equity/high)
            if has_brake and rebuilt_handoff is None:
                risk_high=equity if risk_high is None else max(risk_high,equity)
                if brake_signal is None and equity<=risk_high*.90:
                    brake_signal=stamp
            curve.append(dict(stamp=stamp,equity=equity))
    if fills:
        raise ValueError('Unmatched fill dates')
    if not math.isclose(cash,state['cash'],abs_tol=1e-6) or positions!={code:p['quantity'] for code,p in state['positions'].items()}:
        raise ValueError('Ledger did not reconcile')
    if not math.isclose(equity,summary['ending_equity'],abs_tol=1e-6):
        raise ValueError('Ending equity mismatch')
    if has_brake and brake_signal!=state.get('risk_stop_signal'):
        raise ValueError('Risk brake trigger did not reconcile')
    if has_annual_brake and risk_cycles!=state.get('risk_cycles',[]):
        raise ValueError('Annual risk history did not reconcile')
    if recovery:
        stored=state.get('recovery_events',[])
        if len(stored)!=len(rebuilt_recovery):
            raise ValueError('Recovery event count did not reconcile')
        for expected,actual in zip(rebuilt_recovery,stored):
            if any(expected[key]!=actual[key] for key in expected if key!='cash') or not math.isclose(expected['cash'],actual['cash'],abs_tol=1e-6):
                raise ValueError('Recovery event timing, eligibility or ledger did not reconcile')
    if protected_handoff:
        actual=state.get('momentum_handoff')
        if bool(actual)!=bool(rebuilt_handoff) or (actual and (
                any(actual[key]!=rebuilt_handoff[key] for key in ('day','from_stop')) or
                any(not math.isclose(actual[key],rebuilt_handoff[key],abs_tol=1e-6) for key in ('starting_cash','reserve')))):
            raise ValueError('Handoff timing or initial cash did not reconcile')
    audited=pd.DataFrame(curve).set_index('stamp')
    saved=pd.read_csv(destination/'minute_equity.csv',dtype={'stamp':str}).set_index('stamp')
    if not (audited.equity.reindex(saved.index)-saved.equity).abs().lt(1e-6).all():
        raise ValueError('Saved minute equity mismatch')
    audited.to_csv(destination/'audit_minute_equity.csv')
    report=dict(result=result,full_minute_marks=len(curve),fills=fill_count,fees=fee_total,
        cash=cash,ending_equity=equity,net_return_pct=(equity/summary['capital']-1)*100,
        max_full_minute_drawdown_pct=drawdown*100,settlement='T+1' if sector else 'T+0',
        independently_rebuilt_risk_stop=brake_signal,
        status='passed',scope='Independent cash/holdings/fees/limits/volume/halt/T+1 checks; signal validity and distributions require separate evidence')
    if recovery:
        report['independent_recoveries']=rebuilt_recovery
    if protected_handoff:
        report.update(independent_handoff=rebuilt_handoff,min_post_handoff_cash=min_post_handoff_cash)
    (destination/'independent_audit.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report),flush=True)


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--result',required=True)
    parser.add_argument('--sector',action='store_true')
    args=parser.parse_args()
    audit(args.result,args.sector)
