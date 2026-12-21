"""Monthly account restarts. See DayT_v0652_Starts.md. No broker access."""
from concurrent.futures import ProcessPoolExecutor
import sys
import numpy as np
import pandas as pd

from backtest.fiber_holdout import OUT as SOURCE
from backtest.fiber_minute import cost, signal

OUT = SOURCE/'starts'
LENGTH = 480
LIMITED = cost.PARAMS.assign(reinvest=False)


def starts(days):
    # 60 completed warm-up closes precede index 0.
    return [i for i in range(20,len(days)-LENGTH+1) if days[i][:6]!=days[i-1][:6]]


def weighted(b,i):
    return signal(b,i,'weighted')


def window(b,start):
    end = start+LENGTH
    local = dict(b,div=b['div'].copy())
    local['div'][start] = 0.
    initial = 2141.58+200*b['open'][start,0]
    cash = 2141.58+200*local['div'][start:end].cumsum()
    hold = np.r_[initial,(cash[:,None]+200*b['mark'][start:end]).ravel()]
    row = dict(start=b['days'][start],end=b['days'][end-1],hold=hold[-1]/initial-1,
               hold_dd=(1-hold/np.maximum.accumulate(hold)).max())
    for slip in [0,1]:
        record = dict(row,slip=slip)
        for rule in ['base','limited','cap']:
            params = LIMITED if rule=='limited' else cost.PARAMS
            result,trades,curve = cost.run(local,params,start=start,end=end,slip=slip,trace=True,
                                           strict_volume=True,add_minute=weighted if rule=='cap' else None,
                                           cap_add=rule=='cap')
            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
            assert len(curve)==1+240*LENGTH and abs(result.hold.iat[0]-row['hold'])<1e-8
            assert abs(curve[-1]-result.end.iat[0])<1e-5
            if rule=='limited':
                assert trades.shares.le(200).all()
            record[rule] = result.net.iat[0]
            record[rule+'_dd'] = result.dd.iat[0]
            record[rule+'_fills'] = len(trades)
        yield record


def replay(code):
    b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
    assert len(b['history'])==len(b['days'])+59
    assert b['history'].index.min()>='20200101'
    assert np.isfinite(b['mark']).all() and b['mark'].shape==(len(b['days']),240)
    indices = starts(b['days'])
    assert len(indices)==(55 if code=='601869.SH' else 32)
    return [dict(code=code,**row) for start in indices for row in window(b,start)]


def study():
    audit = pd.read_csv(SOURCE/'audit.csv')
    codes = audit.query("status=='valid'").code.tolist()
    assert len(set(codes))==len(codes)==109 and '601869.SH' not in codes
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as pool:
        for j,rows in enumerate(pool.map(replay,['601869.SH']+codes)):
            pd.DataFrame(rows).to_csv(OUT/(rows[0]['code']+'.csv'),index=False)
            if j%10==0:
                print(j,'of 109 plus fiber',flush=True)


def first_month():
    codes = pd.read_csv(SOURCE/'audit.csv').query("status=='valid'").code
    rows = []
    for code in ['601869.SH']+codes.tolist():
        b = cost.load(add_new=True) if code=='601869.SH' else pd.read_pickle(SOURCE/(code+'.pkl'))
        for start in starts(b['days']):
            day = b['days'][start]
            end = next(i for i in range(start+1,len(b['days'])) if b['days'][i][:6]!=day[:6])
            local = dict(b,div=b['div'].copy())
            local['div'][start] = 0.
            trades = cost.run(local,cost.PARAMS,start=start,end=end,trace=True,strict_volume=True)[1]
            rows.append(dict(code=code,start=int(day),added=bool((trades.shares>200).any())))
            if code=='601869.SH' and day in ('20240801','20241008'):
                full = cost.run(local,cost.PARAMS,start=start,end=start+LENGTH,trace=True,strict_volume=True)
                full[1].to_csv(OUT/(day+'_trades.csv'),index=False)
    pd.DataFrame(rows).to_csv(OUT/'first_month.csv',index=False)


def report():
    codes = pd.read_csv(SOURCE/'audit.csv').query("status=='valid'").code
    for name,pool in [('sample',codes),('fiber',['601869.SH'])]:
        data = pd.concat([pd.read_csv(OUT/(code+'.csv')) for code in pool],ignore_index=True)
        assert not data.duplicated(['code','start','slip']).any()
        assert data.groupby(['slip','start']).size().eq(len(pool)).all()
        table = data.groupby(['slip','start','end']).mean(numeric_only=True).reset_index()
        assert len(table)==(64 if name=='sample' else 110)
        table.to_csv(OUT/(name+'_monthly.csv'),index=False)
        for slip,d in table.groupby('slip'):
            print(name,slip,d[['hold','limited','base','cap','hold_dd','limited_dd','base_dd','cap_dd']].mean().round(6).to_dict())
            for left,right in [('base','hold'),('limited','hold'),('base','limited'),('cap','base')]:
                diff = d[left]-d[right]
                print(left,right,'median,wins,losses,min,max',round(diff.median(),6),
                      sum(diff>1e-9),sum(diff< -1e-9),d.loc[diff.idxmin(),'start'],round(diff.min(),6),
                      d.loc[diff.idxmax(),'start'],round(diff.max(),6))
        zero = data[data.slip==0].groupby('code').mean(numeric_only=True)
        print('stocks beating hold',sum(zero.base>zero.hold+1e-9))
        initial = pd.read_csv(OUT/'first_month.csv')
        grouped = data[data.slip==0].merge(initial,on=['code','start'],validate='one_to_one')
        assert len(grouped)==len(data)//2
        print(grouped.groupby('added')[['base','hold','limited']].mean(),grouped.added.value_counts())


if __name__=='__main__':
    {'study':study,'first':first_month,'report':report}[sys.argv[1] if len(sys.argv)>1 else 'study']()
