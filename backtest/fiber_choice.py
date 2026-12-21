"""Matched secondary stock replay. See DayT_v0676_BankChoice.md."""
from concurrent.futures import ProcessPoolExecutor
from functools import lru_cache
from zipfile import ZipFile
import sys
import numpy as np
import pandas as pd
from backtest.fiber_secondary import history, cost, SOURCE, PRIOR, OUT as PREV, BANK, repair, Secondary, codes, starts, LENGTH
from Stragety.MiniQMT_Stragety.DayT.DayT_v0676_BankChoice import CODES, BankChoice, select
from Stragety.MiniQMT_Stragety.DayT.DayT_v0677_OneLot import allocation
from Stragety.MiniQMT_Stragety.DayT.DayT_v0678_EarlyRelease import EarlyRelease
from Stragety.MiniQMT_Stragety.DayT.DayT_v0679_Strength import rankings

OUT = SOURCE/'choice'


def universe():
    audit = pd.read_csv(history.OUT/'audit.csv')
    pool = sorted(set(audit[audit.status=='valid'].code)&set(pd.read_csv(OUT/'recent.csv').code))
    assert len(pool)==8 and not set(pool).intersection(CODES)
    days = pd.read_pickle(PREV/'bank.pkl')['days']
    for code in pool:
        old = pd.read_pickle(history.OUT/(code+'.pkl'))
        folder, = [f for f in cost.recent.OLD+[cost.recent.OUT] if (f/(code+'.pkl')).exists()]
        dates = pd.Index(pd.read_csv(folder/'dates.csv',header=None,dtype=str)[0])
        cut = cost.recent.source.CUT if folder==cost.recent.source.OUT else cost.recent.staged.CUT
        parts = pd.read_pickle(folder/(code+'.pkl'))
        new = cost.recent.source.prepare(code,*parts[1:],dates,cut)[0]
        for b in (old,new):
            h = b['history']
            assert h.index.min()>='20200101' and np.array_equal(h.index[60:],b['days'][:-1])
            assert b['volume'].shape==(len(b['days']),240) and (b['volume'].sum(axis=1)>0).all()
            assert (b['mark']>0).all() and (b['previous']>0).all()
            risk = h.pct_change().rolling(20).std()
            b['risk'] = risk.to_numpy()[59:]
            b['eligible'] = ((risk<=.02)&(h>=h.rolling(20).mean())).to_numpy()[59:]
            b['momentum'] = h.pct_change(20).to_numpy()[59:]
        keys = ['days','div','mark','open','volume','previous','risk','eligible','momentum']
        leg = {k:np.concatenate([old[k],new[k]]) for k in keys}
        assert np.array_equal(leg['days'],days)
        assert all(np.isfinite(leg[k]).all() for k in keys if k!='days')
        print(code,days[0],days[-1],old['eligible'].sum(),new['eligible'].sum())
        pd.to_pickle(leg,OUT/('leg_'+code+'.pkl'))
    pd.Series(pool,name='code').to_csv(OUT/'universe.csv',index=False)


class ReservedChoice(BankChoice):
    def session(self,i,cash,primary,target,slip):
        if not primary and not target and not self.legs[0].shares:
            self.legs[0].fraction = allocation(cash+self.pending,self.quotes[i])
        return super().session(i,cash,primary,target,slip)


def collect():
    folder = cost.recent.source.OUT
    dates = pd.Index(pd.read_csv(folder/'dates.csv',header=None,dtype=str)[0])
    sessions = history.calendar()
    original = pd.read_pickle(PREV/'bank.pkl')
    with ZipFile(history.LOCAL.parents[1]/'股票日线/股票全量数据.zip') as z:
        for code in CODES:
            path = next(x for x in z.namelist() if x.endswith(code+'.csv'))
            raw = pd.read_csv(z.open(path),dtype={'交易日':str}).set_index('交易日').sort_index()
            old = history.prepare(code,raw,sessions,repair if code==BANK else None)
            parts = pd.read_pickle(folder/(code+'.pkl'))
            new = cost.recent.source.prepare(code,*parts[1:],dates,cost.recent.source.CUT)[0]
            for b in [old,new]:
                h = b['history']
                assert h.index.min()>='20200101'
                risk = h.pct_change().rolling(20).std()
                b['risk'] = risk.to_numpy()[59:]
                b['eligible'] = ((risk<=.02)&(h>=h.rolling(20).mean())).to_numpy()[59:]
                print(code,b['days'][0],b['days'][-1],len(b['days']),b['eligible'].sum())
            bank = {k:np.concatenate([old[k],new[k]]) for k in [*original,'risk']}
            assert np.array_equal(bank['days'],original['days'])
            assert all(np.isfinite(bank[k]).all() for k in bank if k!='days')
            if code==BANK:
                assert all(np.array_equal(original[k],bank[k]) for k in original)
            pd.to_pickle(bank,OUT/(code+'.pkl'))


@lru_cache(None)
def universe_bars(group):
    part = {'recent':slice(-473,None),'sample':slice(1152),'fiber':slice(None)}[group]
    pool = {}
    for code in pd.read_csv(OUT/'universe.csv').code:
        b = pd.read_pickle(OUT/('leg_'+code+'.pkl'))
        pool[code] = {k:v[part] for k,v in b.items()}
    return pool


@lru_cache(None)
def inputs(group):
    banks = {}
    for code in CODES:
        b = pd.read_pickle(OUT/(code+'.pkl'))
        part = {'recent':slice(-473,None),'sample':slice(1152),'fiber':slice(None)}[group]
        banks[code] = {k:v[part] for k,v in b.items()}
    choices = {code:np.full(len(banks[code]['days']),j) for j,code in enumerate(CODES)}
    choices['lowest'] = select(banks)
    if group=='fiber':
        prior = pd.read_csv(PREV/'continuous.csv').set_index(['slip','fraction'])
        return banks,choices,prior,None
    prior = pd.read_csv(PREV/(group+'.csv'),dtype={'start':str}).set_index(['code','start','slip','fraction'])
    gaps = pd.read_csv(PRIOR/(group+'_gaps.csv'),dtype={'start':str,'last':str})
    return banks,choices,prior,gaps


def inventory(trades, dates):
    """End of day primary shares on each reference re-entry date."""
    held = trades.set_index('day').shares
    return held.reindex(sorted(dates),method='ffill').fillna(200).to_numpy(dtype=int)


def replay(job):
    group,code,folder,mode = job
    banks,choices,prior,gaps = inputs(group)
    if mode=='exclude':
        choices = {'without_boc':select(banks,True)}
    if mode=='reserve':
        choices = {'reserve':choices[BANK]}
    if mode=='release':
        choices = {'release':choices[BANK]}
    if mode=='strength':
        banks = {c:b for c,b in universe_bars(group).items() if c!=code}
        choices = rankings(banks)
    fractions = {'reserve':[1.],'strength':[.5]}.get(mode,[.5,1.])
    if group=='sample':
        b = pd.read_pickle(SOURCE/(code+'.pkl'))
        indices = starts(b['days'])[::6]
        length = LENGTH
    elif group=='recent':
        dates = pd.Index(pd.read_csv(folder/'dates.csv',header=None,dtype=str)[0])
        cut = cost.recent.source.CUT if folder==cost.recent.source.OUT else cost.recent.staged.CUT
        parts = pd.read_pickle(folder/(code+'.pkl'))
        b = cost.recent.source.prepare(code,*parts[1:],dates,cut)[0]
        indices = [0]
        length = 473
    else:
        b = cost.load(add_new=True)
        indices = [0]
        length = len(b['days'])
    assert all(np.array_equal(v['days'],b['days']) for v in banks.values())
    rows = []
    for start in indices:
        day = b['days'][start]
        local = dict(b,div=b['div'].copy())
        local['div'][start] = 0.
        for slip in [0,1]:
            if group=='fiber':
                events = pd.read_csv(PRIOR/f'continuous_gaps_{slip}.csv',dtype={'last':str})
                base = prior.loc[(slip,0.)].net
                base_dd = prior.loc[(slip,0.)].dd
            else:
                events = gaps[(gaps.code==code)&(gaps.start==day)&(gaps.slip==slip)]
                ref = prior.loc[(code,day,slip,.5)]
                base = ref.base
                base_dd = ref.base_dd
            dates = set(events[events.closed]['last'])
            for name,picks in choices.items():
                for fraction in fractions:
                    for delay in [False,True]:
                        positions = np.empty(0,dtype=int)
                        net = base
                        dd = base_dd
                        missed = 0
                        legs = [Secondary(b,fraction) for b in banks.values()]
                        if mode=='reserve':
                            policy = ReservedChoice(legs,picks,delay)
                            policy.quotes = local['mark'][:,0]
                        else:
                            policy = BankChoice(legs,picks,delay)
                        if len(events):
                            result,trades,curve = cost.run(local,cost.PARAMS,start=start,end=start+length,
                                slip=slip,trace=True,strict_volume=True,secondary=policy,
                                release=EarlyRelease() if mode=='release' else None)
                            assert trades.cash.ge(0).all() and trades.shares.ge(0).all()
                            assert abs(result.end.iat[0]-curve[-1])<1e-5
                            net = result.net.iat[0]
                            dd = result.dd.iat[0]
                            missed = len(dates-set(trades[trades.quantity>0].day))
                            positions = inventory(trades,dates)
                        if not delay:
                            instant = positions
                        short = instant>positions
                        partial = short & (positions>0)
                        if name==BANK and not delay:
                            key = (slip,fraction) if group=='fiber' else (code,day,slip,fraction)
                            assert abs(net-prior.loc[key].net)<1e-9 and abs(dd-prior.loc[key].dd)<1e-9
                        rows.append(dict(code=code,start=day,slip=slip,rule=name,fraction=fraction,
                            delay=delay,base=base,base_dd=base_dd,net=net,dd=dd,missed=missed,
                            rebuys=len(dates),pending=policy.pending,
                            short=int(short.sum()),partial=int(partial.sum()),
                            deficit=int((instant-positions)[short].sum()),reference=int(instant.sum()),
                            **{c:sum(r['qty']>0 for r in leg.orders) for c,leg in zip(banks,legs)}))
    return pd.DataFrame(rows)


def study(mode='study'):
    jobs = []
    for folder in cost.recent.OLD+[cost.recent.OUT]:
        file = 'results.csv' if folder==cost.recent.source.OUT else 'validate.csv'
        jobs.extend(('recent',c,folder,mode) for c in pd.read_csv(folder/file).code.unique() if c not in CODES)
    assert len(jobs)==219 and set(codes()).isdisjoint(CODES)
    with ProcessPoolExecutor(max_workers=9) as workers:
        for group,tasks in [('fiber',[('fiber','601869.SH',None,mode)]),('recent',jobs),
                            ('sample',[('sample',c,None,mode) for c in codes()[1:]])]:
            data = pd.concat(workers.map(replay,tasks),ignore_index=True)
            suffix = '' if mode=='study' else '_'+mode
            data.to_csv(OUT/(group+suffix+'.csv'),index=False)
            print(group,len(data),flush=True)


def strength_report():
    pool = pd.read_csv(OUT/'universe.csv').code.tolist()
    for group,count in [('fiber',1),('recent',219),('sample',654)]:
        data = pd.read_csv(OUT/(group+'_strength.csv'))
        keys = ['slip','delay','rule']
        assert len(data)==8*count and data.groupby(keys).size().eq(count).all()
        assert not data.duplicated(['code','start']+keys).any()
        for code in pool:
            assert data.loc[data.code==code,code].isna().all()
            assert data.loc[data.code!=code,code].notna().all()
        data['gain'] = data.net-data.base
        data['risk'] = data.dd-data.base_dd
        data['wins'] = data.gain>1e-9
        data['losses'] = data.gain< -1e-9
        stats = data.groupby(keys).agg(dict(base='mean',net='mean',gain='mean',risk='mean',
            wins='sum',losses='sum',missed='sum',rebuys='sum'))
        stats = stats.join(data.groupby(keys)[pool].sum())
        if count>3:
            stats['gain_without_top3'] = data.groupby(keys).gain.apply(lambda s:s.sort_values().iloc[:-3].mean())
        paired = data.pivot(index=['code','start','slip','delay'],columns='rule',values='net')
        paired['strong_minus_quiet'] = paired.strong-paired.quiet
        paired.to_csv(OUT/(group+'_strength_pairs.csv'))
        stats.to_csv(OUT/(group+'_strength_summary.csv'))
        print(group,stats.round(5).to_string())


def release_report():
    keys = ['fraction','slip','delay']
    for group,count in [('fiber',1),('recent',219),('sample',654)]:
        old = pd.read_csv(OUT/(group+'.csv'))
        new = pd.read_csv(OUT/(group+'_release.csv'))
        pairs = new.merge(old[old.rule==BANK],on=['code','start']+keys,
                          suffixes=('','_old'),validate='one_to_one')
        assert len(pairs)==len(new)==8*count and pairs.groupby(keys).size().eq(count).all()
        assert pairs.base.eq(pairs.base_old).all() and pairs.rebuys.eq(pairs.rebuys_old).all()
        pairs['gain'] = pairs.net-pairs.net_old
        pairs['risk'] = pairs.dd-pairs.dd_old
        pairs['wins'] = pairs.gain>1e-9
        pairs['losses'] = pairs.gain< -1e-9
        stats = pairs.groupby(keys).agg(dict(net_old='mean',net='mean',gain='mean',risk='mean',
            wins='sum',losses='sum',deficit_old='sum',deficit='sum',reference='sum',
            missed_old='sum',missed='sum',rebuys='sum'))
        stats.to_csv(OUT/(group+'_release_summary.csv'))
        print(group,stats.round(5).to_string())


def report():
    for group,count in [('fiber',1),('recent',219),('sample',109*6)]:
        data = pd.read_csv(OUT/(group+'.csv'))
        extra = pd.read_csv(OUT/(group+'_exclude.csv'))
        assert extra[BANK].eq(0).all()
        reserve = pd.read_csv(OUT/(group+'_reserve.csv'))
        data = pd.concat([data,extra,reserve],ignore_index=True)
        keys = ['slip','delay','fraction','rule']
        assert not data.duplicated(['code','start']+keys).any()
        assert len(data)==count*44 and data.groupby(keys).size().eq(count).all()
        assert (data.partial<=data.short).all() and (data.short<=data.rebuys).all()
        assert (data.deficit<=data.reference).all() and data.loc[~data.delay,'deficit'].eq(0).all()
        data['gain'] = data.net-data.base
        data['risk'] = data.dd-data.base_dd
        summary = data.groupby(keys).agg(dict(base='mean',net='mean',gain='mean',dd='mean',risk='mean',
                                              missed='sum',rebuys='sum',short='sum',partial='sum',
                                              deficit='sum',reference='sum'))
        summary['delay_effect'] = summary.net-summary.net.groupby(level=['slip','fraction','rule']).transform('first')
        summary.to_csv(OUT/(group+'_summary.csv'))
        print(group,summary.groupby(['fraction','rule'])[['gain','risk']].agg({'gain':'min','risk':'max'}))


if __name__=='__main__':
    OUT.mkdir(exist_ok=True)
    if sys.argv[1] in ('study','exclude','reserve','release','strength'):
        study(sys.argv[1])
    else:
        {'collect':collect,'report':report,'release_report':release_report,
         'universe':universe,'strength_report':strength_report}[sys.argv[1]]()
