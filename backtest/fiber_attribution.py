"""Offline analysis only. See DayT_v0652_Attribution.md."""
from concurrent.futures import ProcessPoolExecutor
from itertools import product
from functools import lru_cache
from math import comb
import numpy as np
import pandas as pd

from backtest.fiber_gapfade import cost, load_sample, sample_jobs
from Stragety.MiniQMT_Stragety.DayT.DayT_v0674_Flat import indicators, targets

OUT = cost.ROOT/'attribution'
CASH = 2141.58


def signals(b):
    history = b['history']
    model = cost.strategy.FiberCycle()
    state = []
    changes = []
    for i,(day,close) in enumerate(history.items()):
        invested = model.invested
        peak = model.peak
        model.close_session(day,close)
        if i<59:
            continue
        assert day<b['days'][i-59]
        state.append(2 if model.invested else 0)
        if invested!=model.invested or (peak==0 and model.peak>0):
            action = 'arm' if invested==model.invested else 'enter' if model.invested else 'exit'
            changes.append(dict(day=day,next_day=b['days'][i-59],action=action,
                                distance=close/peak-1 if peak else None))
    independent = targets(indicators(history),0,len(state),False)
    np.testing.assert_array_equal(state,independent)
    return independent,pd.DataFrame(changes)


@lru_cache(None)
def reference():
    b = cost.load(add_new=True)
    return b,signals(b)[0]


def shifted(offset):
    b,state = reference()
    # Ex-post placebo only. Rotate the full calendar, preserving days out of market.
    plan = np.roll(state,offset)
    r,_,_ = replay(b,instructions=plan)
    return dict(offset=offset,net=r.net,dd=r.dd,fills=r.fills)


def sensitivity(b):
    keys = ['window','rise','stop','reset','confirm']
    grid = product([60,80,100],[.75,.8,.85],[.15,.175,.20],[.45,.475,.50],[5,6,7])
    params = pd.DataFrame(grid,columns=keys).assign(floor=0,reinvest=True)
    result = cost.run(b,params,strict_volume=True)
    params['net'] = result.net
    params['fills'] = result.fills
    params.to_csv(OUT/'neighbours.csv',index=False)


def chart(b,trades,curve):
    import matplotlib
    matplotlib.use('Agg')
    import matplotlib.pyplot as plt
    plt.rcParams['font.sans-serif'] = ['Microsoft YaHei','SimHei','DejaVu Sans']
    x = pd.to_datetime(b['days'])
    shares = trades.set_index('day').shares.reindex(b['days']).ffill().fillna(200)
    capped = replay(b,False)[2]
    hold = CASH+200*(b['close'][:,-1]+b['div'].cumsum())
    fig,(ax,pos) = plt.subplots(2,1,figsize=(12,6.8),sharex=True,height_ratios=[3,1])
    fig.subplots_adjust(left=.08,right=.96,top=.82,bottom=.13,hspace=.18)
    ends = curve[1:].reshape(-1,240)[:,-1]
    share = (ends[-1]-ends[x.year==2025][-1])/(curve[-1]-curve[0])
    fig.text(.08,.92,f'长飞光纤   /   2026 年贡献了全段净利润的 {share:.0%}',fontsize=18,weight='bold',color='#16324b')
    fig.text(.08,.865,'期初 8,557.58 元    ·    上图为每日收盘权益（万元，对数刻度）    ·    淡色区为收盘空仓',fontsize=11)
    for panel in (ax,pos):
        panel.spines[:].set_visible(False)
        panel.grid(axis='y',color='#dbe5ea',lw=.7)
        panel.tick_params(length=0,pad=7)
        for row in periods(b,trades).query('shares==0').itertuples():
            panel.axvspan(pd.Timestamp(row.start),pd.Timestamp(row.end),color='#ebf0f5')
    for path,label,color in [(curve,'v0652','#00796e'),(capped,'周期最多 200 股','#3a63ae'),
                             (hold,'持有 200 股','#c26c24')]:
        value = path[1:].reshape(-1,240)[:,-1] if len(path)>len(x) else path
        ax.plot(x,value/10000,label=f'{label}   {value[-1]/10000:.2f}',color=color,lw=1.5)
    ax.set_yscale('log')
    ax.minorticks_off()
    ax.set_yticks([.5,1,2,5,10,20],['0.5','1','2','5','10','20'])
    ax.legend(frameon=False,loc='upper left')
    pos.step(x,shares,where='post',lw=2,color='#00796e')
    pos.set_yticks([0,200,400,700])
    pos.set_ylabel('股数')
    pos.set_xlim(x[0],x[-1])
    fig.text(.08,.03,'2020-04-03 至 2026-12-15    |    前后分钟各限量 1%    |    零滑点，含费用及估算净分红    |    期末仍持有 700 股',color='#44596c')
    fig.savefig(OUT/'wealth.png',dpi=160)
    plt.close(fig)


def replay(b, reinvest=True, instructions=None, start=0, end=None, slip=0, strict=True):
    results,trades,curve = cost.run(b,cost.PARAMS.assign(reinvest=reinvest),trace=True,
        strict_volume=strict,instructions=instructions,start=start,end=end,slip=slip)
    r = results.iloc[0]
    assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
    assert abs(curve[-1]-r.end)<1e-5
    return r,trades,curve


def periods(b,trades):
    """Mark shares between successive fills. Ex-date cash belongs to yesterday's holder."""
    days = b['days']
    indices = {day:i for i,day in enumerate(days)}
    begin = 0
    left = b['open'][0,0]
    cash = CASH
    shares = 200
    rows = []
    for order in [*trades.itertuples(),None]:
        end = indices[order.day] if order else len(days)-1
        right = order.price if order else b['close'][-1,-1]
        dividend = b['div'][begin:end+1].sum()
        change = right-left+dividend
        fee = order.fee if order else 0.
        cash += shares*dividend
        row = dict(start=days[max(begin-1,0)],end=days[end],shares=shares,left=left,right=right,
                   dividend=dividend,fee=fee,pnl=shares*change-fee,hold=200*change,
                   flat=-200*change if shares==0 else 0.,
                   invested=(shares-200)*change if shares else 0.)
        if order:
            cash -= order.quantity*right+fee
            shares += order.quantity
            assert shares==order.shares and abs(cash-order.cash)<1e-5
        rows.append(dict(**row,cash=cash,after=shares,equity=cash+shares*right))
        begin = end+1
        left = right
    return pd.DataFrame(rows)


def factorial(b,start,end,slip):
    initial = CASH+200*b['open'][start,0]
    record = {}
    for cycle,reinvest in product([False,True],repeat=2):
        plan = None if cycle else np.full(len(b['days']),2)
        r,_,curve = replay(b,reinvest,plan,start,end,slip)
        name = ('cycle' if cycle else 'hold')+('_add' if reinvest else '')
        record[name] = r.net
        record[name+'_dd'] = r.dd
        assert abs(curve[0]-initial)<1e-5
        if not cycle and not reinvest:
            assert abs(r.net-r.hold)<1e-9
    record['timing'] = record['cycle']-record['hold']
    record['size'] = record['hold_add']-record['hold']
    record['interaction'] = record['cycle_add']-record['cycle']-record['size']
    record['excess'] = record['cycle_add']-record['hold']
    return record


def sample(job):
    group,code,_ = job
    b = load_sample(*job)
    days = b['days']
    windows = [(0,len(days))]
    if group=='fiber':
        windows += [(s,s+242) for s in range(len(days)-242,-1,-242)]
    rows = []
    for start,end in windows:
        assert b['div'][start]==0
        for slip in (0,1):
            rows.append(dict(group=group,code=code,start=days[start],last=days[end-1],
                             length=end-start,slip=slip,**factorial(b,start,end,slip)))
    return rows


def shapley(values,n):
    # Average the marginal terminal wealth change over every inclusion order.
    assert len(values)==2**n
    result = []
    for i in range(n):
        bit = 1<<i
        result.append(sum((v-values[k^bit])/(n*comb(n-1,bin(k).count('1')-1))
                          for k,v in values.items() if k&bit))
    assert abs(sum(result)-values[2**n-1]+values[0])<1e-5
    return result


def explain():
    b = cost.load(add_new=True)
    days = b['days']
    state,changes = signals(b)
    changes.to_csv(OUT/'signals.csv',index=False)
    sensitivity(b)
    edges = np.flatnonzero(np.diff(state))+1
    assert len(edges)==8 and state[0]==state[-1]==2
    gaps = edges.reshape(-1,2)
    base,trades,curve = replay(b)
    book = periods(b,trades)
    assert abs(book.pnl.sum()+curve[0]-base.end)<1e-5
    assert abs(book.equity.iat[-1]-base.end)<1e-5
    assert abs(book.hold.sum()-base.hold*curve[0])<1e-5
    assert abs(book.flat.sum()+book.invested.sum()-book.fee.sum()-(base.net-base.hold)*curve[0])<1e-5
    book.to_csv(OUT/'intervals.csv',index=False)
    chart(b,trades,curve)
    trades.to_csv(OUT/'orders.csv',index=False)
    _,loose,_ = replay(b,strict=False)
    loose.to_csv(OUT/'loose_orders.csv',index=False)
    balances = pd.Series(curve[1:].reshape(-1,240)[:,-1],index=days)
    year = balances.groupby(balances.index.str[:4]).last()
    year.index.name = 'year'
    year.to_frame('end').assign(pnl=year.diff().fillna(year.iloc[0]-curve[0])).to_csv(OUT/'years.csv')
    cases = []
    effects = []
    for slip in (0,1):
        values = {}
        for mask in range(32):
            plan = np.full(len(days),2)
            for j,(a,z) in enumerate(gaps):
                if mask&(1<<j):
                    plan[a:z] = 0
            r,t,_ = replay(b,bool(mask&16),plan,slip=slip)
            values[mask] = r.end
            cases.append(dict(slip=slip,mask=mask,end=r.end,net=r.net,dd=r.dd,shares=r.shares))
            if mask==31:
                pd.testing.assert_frame_equal(t,replay(b,slip=slip)[1])
        for j,effect in enumerate(shapley(values,5)):
            label = days[gaps[j,0]]+'-'+days[gaps[j,1]] if j<4 else 'reinvest'
            effects.append(dict(slip=slip,feature=label,allocated=effect,
                                without=values[31^(1<<j)],difference=values[31]-values[31^(1<<j)]))
    pd.DataFrame(cases).to_csv(OUT/'cases.csv',index=False)
    pd.DataFrame(effects).to_csv(OUT/'effects.csv',index=False)
    delayed = []
    for lag in (1,3,5):
        for side in ('exit','entry','both'):
            plan = np.full(len(days),2)
            for a,z in gaps:
                plan[a+(lag if side!='entry' else 0):z+(lag if side!='exit' else 0)] = 0
            r,_,_ = replay(b,instructions=plan)
            delayed.append(dict(lag=lag,side=side,net=r.net,dd=r.dd))
    pd.DataFrame(delayed).to_csv(OUT/'delay.csv',index=False)


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    with ProcessPoolExecutor(max_workers=8) as workers:
        results = list(workers.map(sample,sample_jobs()))
        placebo = list(workers.map(shifted,range(0,1625,13)))
    pd.DataFrame(placebo).to_csv(OUT/'placebo.csv',index=False)
    data = pd.DataFrame([r for batch in results for r in batch])
    assert len(data)==566 and not data.duplicated(['group','code','start','last','slip']).any()
    ref = pd.read_csv(cost.ROOT/'onemore'/'accounts.csv',dtype={'start':str}).query('shares==200 and cash==2141.58')
    check = data.merge(ref,on=['group','code','start','slip'],validate='one_to_one')
    assert len(check)==len(ref)==556
    np.testing.assert_allclose(check.cycle_add,check.base,rtol=0,atol=1e-9)
    np.testing.assert_allclose(check.cycle_add_dd,check.base_dd,rtol=0,atol=1e-9)
    data.to_csv(OUT/'samples.csv',index=False)
    explain()
