from pathlib import Path
import numpy as np,pandas as pd,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_lot_residual_paired_episode_20270102';O.mkdir(exist_ok=True)
B=R/'dot_pulse_capital_replay_20270102';A=R/'dot_native_affordability_preserving_risk_20270102';M=R/'dot_lot_residual_actual_minute_risk_20270102'
protocol=dict(scope='fixed identical native mode/target clocks for original and three residual budget variants at both 3w/5w, 1353-day exact accounts; no new replay, paired statistical robustness not proof of future performance',episode='start at each mode fresh entry; cut immediately before next fresh episode, include following cash days and settlement; cash-only leading period separately; compare log NAV differences at same episode boundaries and minute drawdown within same chronological window',uncertainty='paired block bootstrap of log-return difference, preserve 3/5/10 consecutive episodes; report remove1/3 best episode, all vs 2024+, annual result; no selection from observed result; mode subgroups descriptive only')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
rows=[];years=[];episodes=[];boots=[]
for cap in [30000,50000]:
    b=pd.read_csv(B/str(cap)/'daily.csv');bn=pd.read_csv(B/str(cap)/'minutes.csv');d=b.day.to_numpy();starts=np.flatnonzero(((bn['mode']=='dip')&(bn.left==11))|((bn['mode']=='jump')&(bn.left==2)))
    assert len(starts)==60;cuts=list(starts)+[len(b)]
    V=np.load(M/('dot_pulse_capital_replay_20270102_'+str(cap)+'_minute_local.npz'))['nav'];assert np.max(abs(V[:,-1]-b.nav))<1e-5
    for policy in ['har_residual','breadth_residual','uniform_residual']:
        N=pd.read_csv(A/(str(cap)+'_'+policy)/'daily.csv');NN=pd.read_csv(A/(str(cap)+'_'+policy)/'minutes.csv');W=np.load(M/('dot_native_affordability_preserving_risk_20270102_'+str(cap)+'_'+policy+'_minute_local.npz'))['nav']
        assert N.day.tolist()==b.day.tolist() and NN['mode'].tolist()==bn['mode'].tolist() and NN.left.tolist()==bn.left.tolist() and NN.picks.fillna('').tolist()==bn.picks.fillna('').tolist() and np.max(abs(W[:,-1]-N.nav))<1e-5
        x=np.log(np.r_[cap,N.nav]);y=np.log(np.r_[cap,b.nav])
        def dd(v):return float((v/np.maximum.accumulate(v)-1).min())
        ep=[]
        for st,en in zip(cuts[:-1],cuts[1:]):
            p=x[en]-x[st];q=y[en]-y[st];vw=np.r_[np.exp(x[st]),W[st:en].ravel()];vb=np.r_[np.exp(y[st]),V[st:en].ravel()]
            rec=dict(capital=cap,policy=policy,start=d[st],last=d[en-1],mode=bn['mode'].iloc[st],days=en-st,net=float(np.expm1(p)),base=float(np.expm1(q)),log_delta=float(p-q),minute_dd=dd(vw),base_minute_dd=dd(vb),delta_dd=dd(vw)-dd(vb),cash=float((N.cash.iloc[st:en]/N.nav.iloc[st:en]).mean()),base_cash=float((b.cash.iloc[st:en]/b.nav.iloc[st:en]).mean()))
            ep.append(rec);episodes.append(rec)
        e=pd.DataFrame(ep)
        # All exact terminal log difference accounted by partition, or initial partition is separately reported.
        assert abs(e.log_delta.sum()-(x[-1]-y[-1])+(x[starts[0]]-y[starts[0]]))<1e-10
        for per,Q in [('all',e),('early',e[e.start<'2024-01-01']),('recent',e[e.start>='2024-01-01']),('dip',e[e['mode']=='dip']),('jump',e[e['mode']=='jump'])]:
            z=Q.log_delta.to_numpy();nr=len(z);r=np.sort(z);p0=Q.delta_dd.to_numpy()
            rows.append(dict(capital=cap,policy=policy,period=per,episodes=nr,log_total=float(z.sum()),geom_diff=float(np.expm1(z.sum())),mean_delta_pp=float(z.mean()*100),positive=int((z>1e-9).sum()),negative=int((z< -1e-9).sum()),same=int((abs(z)<=1e-9).sum()),trim1=float(r[:-1].sum()),trim3=float(r[:-3].sum()),min_delta=float(z.min()),max_delta=float(z.max()),dd_mean=float(p0.mean()),dd_improved=int((p0>1e-9).sum()),dd_worse=int((p0< -1e-9).sum())))
            if per in ['all','early','recent']:
                for k in [3,5,10]:
                    rng=np.random.default_rng(20270102);ix=((rng.integers(0,nr,size=(12000,int(np.ceil(nr/k))))[:,:,None]+np.arange(k))%nr).reshape(12000,-1)[:,:nr];v=z[ix].sum(1);boots.append(dict(capital=cap,policy=policy,period=per,block=k,episodes=nr,actual=float(z.sum()),lo=float(np.quantile(v,.025)),hi=float(np.quantile(v,.975)),prob_positive=float((v>0).mean())))
        for yr in sorted(set(c[:4] for c in d)):
            ids=np.flatnonzero(np.char.startswith(d.astype(str),yr));st=ids[0];en=ids[-1]+1
            years.append(dict(capital=cap,policy=policy,year=yr,days=len(ids),net=float(np.expm1(x[en]-x[st])),base=float(np.expm1(y[en]-y[st])),log_delta=float(x[en]-x[st]-y[en]+y[st]),minute_dd=dd(np.r_[np.exp(x[st]),W[st:en].ravel()]),base_minute_dd=dd(np.r_[np.exp(y[st]),V[st:en].ravel()])))
pd.DataFrame(rows).to_csv(O/'summary.csv',index=False);pd.DataFrame(years).to_csv(O/'yearly.csv',index=False);pd.DataFrame(episodes).to_csv(O/'episodes.csv',index=False);pd.DataFrame(boots).to_csv(O/'bootstrap.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(accounts=6,paired_episodes=len(episodes),original_source=hashlib.sha256((A/'summary.csv').read_bytes()).hexdigest(),minutes_source=hashlib.sha256((M/'summary.csv').read_bytes()).hexdigest()),indent=2))
print(pd.DataFrame(rows).query("period=='all'").round(5).to_string(index=False),flush=True);print(pd.DataFrame(boots).query("period=='all' and block==5").round(5).to_string(index=False),flush=True)

