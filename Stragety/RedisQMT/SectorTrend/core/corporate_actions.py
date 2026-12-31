"""Point-in-time price units and non-spendable dividend receivables."""
import hashlib
import json


def load_actions(data):
    registry=json.loads((data/'corporate_actions.json').read_text())
    for event in registry['events']:
        path=data/'corporate_sources'/event['url'].rsplit('/',1)[1]
        if hashlib.sha256(path.read_bytes()).hexdigest()!=event['sha256']:
            raise ValueError('Corporate action source hash changed')
        if event['announcement_date']>event['record_date']:
            raise ValueError('Late corporate action notice')
    return registry['events']


def adjusted_daily(raw,day,events):
    result={code:frame.loc[frame.index<day].tail(300).copy() for code,frame in raw.items()}
    for event in sorted(events,key=lambda item:item['ex_date']):
        if event['ex_date']>day:
            continue
        frame=result[event['code']]
        before=frame.index<event['ex_date']
        if not before.any():
            continue
        prior=float(raw[event['code']].loc[raw[event['code']].index<event['ex_date']].close.iloc[-1])
        factor=(1-event['cash_per_share']/prior)/event['ratio']
        frame.loc[before,['open','high','low','close']]*=factor
        frame.loc[before,'volume']*=event['ratio']
    return result


def apply_actions(state,day,events,raw):
    receivables=state.setdefault('receivables',[])
    payments=state.setdefault('dividend_payments',[])
    applied=state.setdefault('corporate_events',[])
    for event in events:
        if event['ex_date']!=day:
            continue
        code=event['code']
        position=state['positions'].get(code)
        if not position:
            continue
        quantity=position['quantity']
        dividend=quantity*event['cash_per_share']
        if dividend:
            receivables.append(dict(code=code,amount=dividend,pay_date=event['pay_date']))
            position['dividend_cash']=position.get('dividend_cash',0.)+dividend
        ratio=event['ratio']
        prior=float(raw[code].loc[raw[code].index<day].close.iloc[-1])
        factor=(1-event['cash_per_share']/prior)/ratio
        for name in ('trend_peak','commodity_close_peak'):
            if name in position:
                position[name]*=factor
        position['quantity']=int(position['quantity']*ratio)
        position['bought']=int(position['bought']*ratio)
        applied.append(dict(code=code,date=day,previous_quantity=quantity,quantity=position['quantity'],dividend=dividend))
    for item in list(receivables):
        if item['pay_date']<=day:
            state['cash']+=item['amount']
            payments.append(dict(item,paid_date=day))
            receivables.remove(item)


def receivable_value(state):
    return sum(item['amount'] for item in state.get('receivables',[]))
