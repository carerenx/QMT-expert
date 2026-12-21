"""python -m backtest.fiber_walk. No trading connection."""
import pandas as pd

from backtest import fiber_buyback as high
from backtest import fiber_cost as cost
from Stragety.MiniQMT_Stragety.DayT import DayT_v0662_WalkForward as model

OUT = cost.ROOT/'walk'


def study(group, samples):
    rows = []
    calendar = []
    legs = []
    opportunities = []
    scan = []
    for code,b in samples:
        model.prepare(b)
        for k,series in enumerate(b['events'].T):
            values = pd.Series(series).dropna()
            scan.append([code,k,len(values),values.sum(),(values>0).sum()])
        for i,day in enumerate(b['days']):
            k = b['choices'][i]
            if k>=0:
                opportunities.append([code,day,k,b['starts'][i,k],b['events'][i,k]])
            if i==0 or day[:6]!=b['days'][i-1][:6]:
                calendar.append([code,day,k])
        for slip in [0,1]:
            for rule in ['cycle','walk']:
                def overlay(bars,i,cash,tick,settled):
                    fills = model.session(bars,i,cash,tick,settled)
                    for minute,qty,price,fee in fills:
                        legs.append([code,slip,bars['days'][i],bars['choices'][i],cost.history.TIMES[minute],
                                     qty,price,fee,len(fills),qty*(bars['mark'][i,-1]-price)-fee])
                    return fills
                result,trades,curve = cost.run(b,cost.PARAMS,trace=True,strict_volume=True,slip=slip,
                                               intraday=overlay if rule=='walk' else None)
                assert trades.shares.ge(0).all() and trades.cash.ge(0).all()
                assert abs(result.end.iat[0]-curve[-1])<.001
                rows.append(dict(code=code,slip=slip,rule=rule,initial=curve[0],**result.iloc[0].to_dict()))
    f = pd.DataFrame(rows)
    f.to_csv(OUT/(group+'.csv'),index=False)
    pd.DataFrame(scan,columns=['code','choice','events','total','wins']).to_csv(
        OUT/(group+'_scan.csv'),index=False)
    pd.DataFrame(opportunities,columns=['code','day','choice','signal','net']).to_csv(
        OUT/(group+'_signals.csv'),index=False)
    pd.DataFrame(calendar,columns=['code','day','choice']).to_csv(OUT/(group+'_months.csv'),index=False)
    pd.DataFrame(legs,columns=['code','slip','day','choice','time','qty','price','fee','legs','pnl']).to_csv(
        OUT/(group+'_orders.csv'),index=False)
    print(group, f.groupby(['slip','rule'])[['net','dd','fills','fees']].mean().round(6),flush=True)


if __name__ == '__main__':
    OUT.mkdir(exist_ok=True)
    study('fiber',[('601869.SH',cost.load(add_new=True))])
    study('develop',cost.old_samples())
    study('high',high.high_samples())
    study('validate',cost.new_samples())
