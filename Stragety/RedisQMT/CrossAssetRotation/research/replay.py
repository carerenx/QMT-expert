"""Fixed ETF mechanism, verified archived minutes, no broker connection."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import pandas as pd

from .. import ETFRotation_v1_WeeklyTrend as policy
from Stragety.RedisQMT.A144.core.dual_regime_runtime import normalize,TIMES
from Stragety.RedisQMT.A144.core.dual_regime_execution import fee

ROOT=Path(__file__).resolve().parents[4]
CACHE=ROOT/'output/analysis/a144_v12_recent3m_20261104'
OUT=ROOT/'output/analysis/crossasset_weekly_20261117'


def run(stage,capital,slip):
    OUT.mkdir(parents=True,exist_ok=True)
    all_days=pd.read_csv(CACHE/'equity.csv',dtype={'date':str}).date.tolist()
    declaration=dict(capital=capital,slippage=slip,policy='WeeklyTrend v1',train=all_days[:40],validation=all_days[40:],
        risk=.03,hard_stop=.04,weekly='Monday 10:00',selection='single fixed mechanism; validation only after positive train',
        prior='A144 archived ETF success is known; this is not an unseen-universe discovery',
        limitations='Previously observed window; distributions and real limit queues not fully verified')
    path=OUT/'declaration.json'
    if path.exists() and json.loads(path.read_text())!=declaration:
        raise ValueError('Existing declaration differs')
    path.write_text(json.dumps(declaration,indent=2),encoding='utf-8')
    sessions=all_days[:40] if stage=='train' else all_days[40:] if stage=='validation' else all_days
    daily={}
    hashes={}
    for code in policy.CODES:
        path=CACHE/'daily'/f'{code}_none.pkl'
        frame=pd.read_pickle(path)
        frame.index=frame.stime.astype(str)
        daily[code]=policy.features(normalize(frame,all_days[-1]))
        hashes[str(path.relative_to(ROOT))]=hashlib.sha256(path.read_bytes()).hexdigest()
    proof={(item['code'],item['date']):item for item in json.loads((CACHE/'minute_audit.json').read_text())}
    cash=capital
    position=None
    fills=[]
    trades=[]
    curve=[]
    minute_curve=[]
    peak=capital
    drawdown=0.
    for day in sessions:
        frames={}
        for code in policy.CODES:
            path=CACHE/'minutes'/f'{code}_{day}.pkl'
            digest=hashlib.sha256(path.read_bytes()).hexdigest()
            if proof[code,day]['sha256']!=digest:
                raise ValueError('Minute hash mismatch: '+str(path))
            frame=pd.read_pickle(path)
            frame.index=frame.stime.astype(str)
            frame=normalize(frame,day+'150000',daily=False)
            if list(frame.index)!=[day+t for t in TIMES]:
                raise ValueError('Incomplete ETF minute session')
            if not math.isclose(float(frame.close.iloc[-1]),float(daily[code].loc[day,'close']),abs_tol=1e-5):
                raise ValueError('ETF minute/daily close mismatch')
            frames[code]=frame
            hashes[str(path.relative_to(ROOT))]=digest
        rows={code:frame.loc[frame.index<day].iloc[-1] for code,frame in daily.items()}
        weekly=pd.Timestamp(day).weekday()==0 or day==sessions[0]
        leader=policy.choose(rows,position['code'] if position else None)
        sellable=position['quantity'] if position else 0
        pending_exit=position.get('exit_reason','') if position else ''
        buy_attempted=False
        for i,clock in enumerate(TIMES[:-1]):
            stamp=day+TIMES[i+1]
            if stamp[8:]>'145700':
                continue
            signal=day+clock
            side=''
            code=None
            if position:
                code=position['code']
                pending_exit=pending_exit or policy.exit_reason(position,float(frames[code].loc[signal,'close']),bool(rows[code].eligible))
                if weekly and clock>='100000' and leader!=code:
                    pending_exit=pending_exit or 'rotation'
                position['exit_reason']=pending_exit
                if pending_exit and sellable:
                    side='SELL'
            elif weekly and clock>='100000' and not buy_attempted and leader:
                code=leader
                history=frames[code].loc[:signal]
                vwap=history.amount.sum()/(history.volume.sum()*100.) if history.volume.sum()>0 else float('inf')
                if history.close.iloc[-1]>vwap:
                    side='BUY'
                    buy_attempted=True
            if side:
                signal_price=float(frames[code].loc[signal,'close'])
                limit=(math.ceil(signal_price*1.002*1000) if side=='BUY' else math.floor(signal_price*.998*1000))/1000
                bar=frames[code].loc[stamp]
                quantity=policy.quantity(cash,cash,limit) if side=='BUY' else sellable
                quantity=min(quantity,math.floor(float(bar.volume)*.05)*100)
                price=min(limit,float(bar.open)*(1+slip)) if side=='BUY' else max(limit,float(bar.open)*(1-slip))
                price=(math.ceil(price*1000-1e-8) if side=='BUY' else math.floor(price*1000+1e-8))/1000
                if bar.high==bar.low or price<bar.low-1e-8 or price>bar.high+1e-8 or (side=='BUY' and price>limit) or (side=='SELL' and price<limit):
                    quantity=0
                if quantity:
                    charge=fee(quantity*price,side,day,'secondary')
                    if side=='BUY':
                        cash-=quantity*price+charge
                        position=dict(code=code,quantity=quantity,entry=price,peak=price,entry_date=day,buy_notional=quantity*price,buy_fee=charge)
                        sellable=0
                    else:
                        cash+=quantity*price-charge
                        position['quantity']-=quantity
                        sellable-=quantity
                        position['sell_notional']=position.get('sell_notional',0.)+quantity*price
                        position['sell_fee']=position.get('sell_fee',0.)+charge
                        if position['quantity']==0:
                            trades.append(dict(position,exit_date=day,reason=pending_exit,pnl=position['sell_notional']-position['sell_fee']-position['buy_notional']-position['buy_fee']))
                            position=None
                            pending_exit=''
                    fills.append(dict(code=code,side=side,date=day,signal=signal,stamp=stamp,quantity=quantity,price=price,fee=charge))
            value=cash+(position['quantity']*float(frames[position['code']].loc[stamp,'close']) if position else 0.)
            peak=max(peak,value)
            drawdown=max(drawdown,1-value/peak)
            minute_curve.append(dict(stamp=stamp,equity=value))
        ending=cash+(position['quantity']*float(frames[position['code']].close.iloc[-1]) if position else 0.)
        curve.append(dict(date=day,cash=cash,equity=ending,held=position['code'] if position else ''))
    expected=capital+sum((1 if f['side']=='SELL' else -1)*f['quantity']*f['price']-f['fee'] for f in fills)
    assert math.isclose(cash,expected,abs_tol=1e-7)
    result=dict(stage=stage,start=sessions[0],end=sessions[-1],capital=capital,ending_equity=ending,
        return_pct=(ending/capital-1)*100,annualized_pct=((ending/capital)**(244/len(sessions))-1)*100,
        max_minute_drawdown_pct=drawdown*100,trades=len(trades),wins=sum(t['pnl']>0 for t in trades),
        fees=sum(f['fee'] for f in fills),open_positions=int(position is not None))
    folder=OUT/stage
    folder.mkdir(parents=True,exist_ok=True)
    for name,value in [('result',result),('fills',fills),('trades',trades),('hashes',hashes)]:
        (folder/f'{name}.json').write_text(json.dumps(value,indent=2,allow_nan=False),encoding='utf-8')
    pd.DataFrame(curve).to_csv(folder/'equity.csv',index=False)
    pd.DataFrame(minute_curve).to_csv(folder/'minute_equity.csv',index=False)
    print(json.dumps(result),flush=True)
    return result


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--stage',choices=('train','validation','continuous'),default='train')
    parser.add_argument('--capital',type=float,default=2500.)
    args=parser.parse_args()
    if args.stage!='train':
        prior=json.loads((OUT/'train/result.json').read_text())
        if prior['return_pct']<=0:
            raise ValueError('Training did not qualify; no validation selection')
    run(args.stage,args.capital,.001)


if __name__=='__main__':
    main()
