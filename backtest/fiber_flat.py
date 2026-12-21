"""Offline exposure study. See DayT_v0674_Flat.md."""
from concurrent.futures import ProcessPoolExecutor
import sys
import numpy as np
import pandas as pd
from backtest.fiber_limits import codes, cost, SOURCE, OUT as PRIOR, starts, LENGTH
from Stragety.MiniQMT_Stragety.DayT.DayT_v0674_Flat import FLOOR, indicators, targets

OUT = SOURCE/'flat'
KEEP = cost.PARAMS.assign(floor=FLOOR)


def gaps(b,trades,end):
    dates = pd.Index(b['days'])
    orders = list(trades.itertuples())
    for j,sale in enumerate(orders):
        if sale.shares!=0:
            continue
        assert sale.quantity<0
        i = dates.get_loc(sale.day)
        buy = orders[j+1] if j+1<len(orders) else None
        if buy:
            assert buy.quantity>0
        last = dates.get_loc(buy.day) if buy else end-1
        price = buy.price if buy else b['mark'][last,-1]
        dividend = b['div'][i+1:last+1].sum()
        yield dict(exit_day=sale.day,last=b['days'][last],days=last-i,closed=buy is not None,
                   sale=sale.price,price=price,dividend=dividend,
                   benefit=100*(sale.price-price-dividend))


def evaluate(code,b,prior,indices,length):
    values = indicators(b['history'])
    assert len(values)==len(b['days']) and b['history'].index.min()>='20200101'
    rows = []
    legs = []
    for start in indices:
        end = start+length
        day = b['days'][start]
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        original = targets(values,start,end,False)
        early = targets(values,start,end,True)
        for slip in [0,1]:
            old = prior.loc[(day,slip)]
            assert old.code==code and old.end==b['days'][end-1]
            key = dict(code=code,start=day,slip=slip)
            row = dict(**key,base=old.base,base_dd=old.base_dd)
            for rule in ['base','keep','early']:
                if (not (original==0).any() or (rule=='early' and np.array_equal(original,early))):
                    row[rule] = old.base
                    row[rule+'_dd'] = old.base_dd
                    continue
                result,trades,curve = cost.run(local,KEEP if rule=='keep' else cost.PARAMS,
                                               start=start,end=end,slip=slip,trace=True,strict_volume=True,
                                               instructions=early if rule=='early' else None)
                assert trades.cash.ge(0).all() and trades.shares.ge(FLOOR if rule=='keep' else 0).all()
                assert abs(result.end.iat[0]-curve[-1])<1e-5 and abs(result.hold.iat[0]-old.hold)<1e-8
                row[rule] = result.net.iat[0]
                row[rule+'_dd'] = result.dd.iat[0]
                if rule=='base':
                    assert abs(row['base']-old.base)<1e-9 and abs(row['base_dd']-old.base_dd)<1e-9
                    legs.extend(dict(**key,**leg) for leg in gaps(local,trades,end))
            rows.append(row)
    return pd.DataFrame(rows),legs


def replay(code):
    b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
    prior = pd.read_csv(PRIOR/(code+'.csv'),dtype={'start':str,'end':str}).set_index(['start','slip'])
    return evaluate(code,b,prior,starts(b['days']),LENGTH)


def save(name,results):
    frames = []
    records = []
    for frame,legs in results:
        frames.append(frame)
        records.extend(legs)
    pd.concat(frames,ignore_index=True).to_csv(OUT/(name+'.csv'),index=False)
    pd.DataFrame(records).to_csv(OUT/(name+'_gaps.csv'),index=False)


def study():
    pool = codes()
    with ProcessPoolExecutor(max_workers=8) as workers:
        save('sample',workers.map(replay,pool[1:]))
    save('fiber',[replay(pool[0])])


def recent():
    prior = pd.read_csv(PRIOR/'recent.csv',dtype={'start':str,'end':str}).set_index(['start','slip'])
    def results():
        for code,b in cost.new_samples():
            assert len(b['days'])==473 and b['div'][0]==0
            yield evaluate(code,b,prior[prior.code==code],[0],473)
    save('recent',results())


def continuous():
    b = cost.load(add_new=True)
    dates = b['days']
    early = targets(indicators(b['history']),0,len(dates),True)
    baseline = pd.read_csv(cost.ROOT/'carry'/'fiber.csv').query('horizon==-1').set_index('slip')
    rows = []
    for slip in [0,1]:
        for rule in ['base','keep','early']:
            result,trades,curve = cost.run(b,KEEP if rule=='keep' else cost.PARAMS,
                                           slip=slip,strict_volume=True,trace=True,
                                           instructions=early if rule=='early' else None)
            assert trades.cash.ge(0).all() and trades.shares.ge(FLOOR if rule=='keep' else 0).all()
            assert abs(result.end.iat[0]-curve[-1])<1e-5
            if rule=='base':
                assert abs(result.net.iat[0]-baseline.at[slip,'net'])<1e-9
                pd.DataFrame(gaps(b,trades,len(dates))).to_csv(OUT/f'continuous_gaps_{slip}.csv',index=False)
            rows.append(dict(rule=rule,slip=slip,**result.iloc[0].to_dict()))
            trades.to_csv(OUT/f'{rule}_{slip}.csv',index=False)
            pd.Series(curve[240::240],index=dates,name='equity').to_csv(OUT/f'equity_{rule}_{slip}.csv')
    data = pd.DataFrame(rows)
    data.to_csv(OUT/'continuous.csv',index=False)
    print(dates[0],dates[-1],data[['rule','slip','net','dd','end','shares','fills']].to_string(index=False))


def report():
    for name,n,months in [('sample',109,32),('fiber',1,55),('recent',222,1)]:
        data = pd.read_csv(OUT/(name+'.csv'))
        assert not data.duplicated(['code','slip','start']).any()
        assert len(data)==2*n*months and data.groupby(['slip','start']).size().eq(n).all()
        monthly = data.groupby(['slip','start']).mean(numeric_only=True)
        monthly.to_csv(OUT/(name+'_monthly.csv'))
        print(name,monthly.groupby('slip').mean().to_string())
        legs = pd.read_csv(OUT/(name+'_gaps.csv')).query('slip==0')
        print(legs.assign(avoided=legs.benefit.clip(lower=0),missed=(-legs.benefit).clip(lower=0))
              .groupby('closed').agg(dict(days=['size','mean','median'],benefit='mean',avoided='sum',missed='sum')))


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    {'study':study,'recent':recent,'continuous':continuous,'report':report}[sys.argv[1]]()
