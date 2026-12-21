"""Offline monthly retraining. See DayT_v0663_MLReverse.md."""
import numpy as np
import pandas as pd
from backtest import fiber_cost as cost
from backtest import fiber_buyback as high
from backtest.fiber_sell import market
from Stragety.MiniQMT_Stragety.DayT import DayT_v0663_MLReverse as model

OUT = cost.ROOT/'ml'


def samples():
    yield 'fiber','601869.SH',cost.load(add_new=True)
    for group,source in [('develop',cost.old_samples),('validate',cost.new_samples),('high',high.high_samples)]:
        for code,b in source():
            yield group,code,b


def events():
    rows = []
    for group,code,b in samples():
        idx = market().loc[b['days']].values
        for i,j,features in model.candidates(b,idx):
            quote = b['mark'][i,j]
            charges = (model.fee(quote,200)+model.fee(quote,-200))/(200*quote)
            orders = model.execute(b,i,j,-1,np.inf,1,200)
            gross = np.nan
            jump = np.nan
            if orders:
                sale = orders[0][2]
                exit_price = orders[1][2] if len(orders)==2 else b['mark'][i,-1]
                gross = 1-exit_price/sale
                jump = float(b['mark'][i,j+1:j+16].max()>=sale*1.02)
            rows.append([group,code,b['days'][i],j,charges,gross,jump,*features])
    data = pd.DataFrame(rows,columns=['group','code','day','minute','cost','gross','jump',*model.FEATURES])
    data['pool'] = data.group.isin(['develop','validate'])
    data = model.train_predict(data)
    data['selected'] = False
    accepted = data[(data.edge>0)&(data.risk<.2)].sort_values('minute')
    first = accepted.drop_duplicates(['group','code','day'])
    data.loc[first.index,'selected'] = True
    data.to_csv(OUT/'events.csv.gz',index=False,float_format='%.10g')
    print(data.groupby('group').selected.agg(['size','sum']),flush=True)
    return first


def replay(first):
    rows = []
    orders = []
    for group,code,b in samples():
        picks = first[(first.group==group)&(first.code==code)]
        b['signal'] = picks.set_index('day').minute.reindex(b['days'],fill_value=-1).to_numpy()
        for slip in [0,1]:
            for rule in ['cycle','ml']:
                def overlay(bars,i,cash,tick,settled):
                    fills = model.session(bars,i,cash,tick,settled)
                    for minute,qty,price,fee in fills:
                        orders.append([group,code,slip,bars['days'][i],cost.history.TIMES[minute],
                                       qty,price,fee,len(fills),qty*(bars['mark'][i,-1]-price)-fee])
                    return fills
                result,trades,curve = cost.run(b,cost.PARAMS,slip=slip,strict_volume=True,trace=True,
                                               intraday=overlay if rule=='ml' else None)
                assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                assert abs(result.end.iat[0]-curve[-1])<1e-5
                rows.append(dict(group=group,code=code,slip=slip,rule=rule,initial=curve[0],**result.iloc[0].to_dict()))
    frame = pd.DataFrame(rows)
    frame.to_csv(OUT/'accounts.csv',index=False)
    pd.DataFrame(orders,columns=['group','code','slip','day','time','qty','price','fee','legs','pnl']).to_csv(
        OUT/'orders.csv',index=False)
    print(frame.groupby(['group','slip','rule'])[['net','dd','fills','fees']].mean().round(6))


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    replay(events())
