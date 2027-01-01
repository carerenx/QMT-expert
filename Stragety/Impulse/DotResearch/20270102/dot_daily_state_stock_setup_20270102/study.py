from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_daily_state_stock_setup_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='full actual 2020-2026 all-market daily stock data, five disjoint peer universes, known trading/non-ST/current close and lagged liquidity/cap; conservative real next-open daily price, not minute execution',setups='(1) expansion breakout: close above prior 20 adjusted max with prior10 daily log volatility at most .75*prior60; choose highest rel20 from eligible. (2) repair pullback: 20d return>0, prior5d return<-.02, today>0; choose strongest 5d reversal. (3) range selective bounce: 2d prior loss at least 1.5 prior20 vol, current return>0; pick lowest prior2d standardized return. (4) acute baseline highvol. No trading in bear or narrow except narrow ETF if state policy. Missing seats cash, one per cap bin. Compare each setup all states and same exposure base on matched sample; rank fixed no sweep.',timing='close decision, next observed open entry, hold 5 or12 sessions, retry exit up to 5; .6% cost, 4.7% conservative open/ref guard. Fixed clocks h+6 two offsets, fresh nonoverlap. Report matched-date cohorts and capital bin opportunity coverage.',acceptance='positive OOT and late, remove top3, opposite state comparison, no cherry-picked state/clock and no commitment based on daily proxy alone.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
# Limit expensive full matrix overlap: wait for main full daily state experiment, then run independent setup research.
while not (R/'dot_actual_daily_state_strategy_20270102/result.json').exists():time.sleep(60)
src=R/'dot_actual_daily_state_strategy_20270102/study.py'
s=src.read_text(encoding='utf-8-sig').split('states=[];paths=[];prior={};lock={}')[0].replace("O=R/'dot_actual_daily_state_strategy_20270102'","O=R/'dot_daily_state_stock_setup_20270102'")
exec(compile(s,'daily_actual_setup','exec'),globals());(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
L=pd.DataFrame(lr);vol10=L.rolling(10,min_periods=10).std().shift(1).to_numpy(dtype=np.float32);vol60=L.rolling(60,min_periods=60).std().shift(1).to_numpy(dtype=np.float32);prior2=L.rolling(2,min_periods=2).sum().shift(1).to_numpy(dtype=np.float32);prior5=L.rolling(5,min_periods=5).sum().shift(1).to_numpy(dtype=np.float32);hi20=pd.DataFrame(AC).rolling(20,min_periods=20).max().shift(1).to_numpy(dtype=np.float32)
states=[];paths=[];prior={};lock={}
for j,date in enumerate(d):
    if j<85:continue
    ds=str(date.date());poss={}
    for h in [5,12]:
        ent=j+1;t=ent+h
        if t>=len(d):continue
        end=min(t+5,len(d)-1);f=buy[ent];sold=np.zeros(n,bool);price=np.full(n,np.nan);sg=seg[ent]
        for k in range(t,end+1):
            v=f&~sold&buy[k]&(seg[k]==sg);price[v]=AO[k,v];sold[v]=True
        for k in range(end,ent-1,-1):
            v=f&~sold&np.isnan(price)&np.isfinite(AC[k])&(seg[k]==sg);price[v]=AC[k,v]
        r=np.zeros(n);r[f]=price[f]/AO[ent,f]-1-.006;assert np.isfinite(r).all();etf=float(E.adj_open.iloc[t]/E.adj_open.iloc[ent]-1-.002);poss[h]=(r,f,sold,etf,ent,t,end)
    for g in range(5):
        b5=Q.iloc[j,g];b20=Q20.iloc[j,g]
        if not np.isfinite([b5,b20,prevmin.iloc[j,g],e5.iloc[j],e10.iloc[j],e20.iloc[j]]).all():continue
        st0='acute' if e10.iloc[j]<-.04 and b5<=.2 else 'repair' if prevmin.iloc[j,g]<=.2 and b5>=.5 and e5.iloc[j]>0 else 'narrow_bull' if e20.iloc[j]>0 and b20<=.4 else 'bull' if e20.iloc[j]>0 and b20>=.6 else 'bear' if e20.iloc[j]<0 and b20<=.4 else 'range'
        fresh=g in prior and prior[g]!=st0;prior[g]=st0;states.append(dict(date=ds,group=g,state=st0))
        good0=good[j]&(st[j]==0)&(G==g)&(close[j]>3)&(close[j]<90)&np.isfinite(vol[j])&(vol[j]>0)&np.isfinite(r5[j])&np.isfinite(r20[j])&(liq[j]>=1e8)&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(vol10[j])&np.isfinite(vol60[j])&(vol60[j]>0)&np.isfinite(prior2[j])&np.isfinite(prior5[j])&np.isfinite(hi20[j])
        ix=np.flatnonzero(good0)
        if len(ix)<100:continue
        bins=np.array_split(ix[np.argsort(cap[j,ix],kind='stable')],10)
        masks=dict(breakout=(AC[j]>hi20[j])&(vol10[j]<=.75*vol60[j]),pullback=(r20[j]>0)&(prior5[j]<-.02)&(lr[j]>0),bounce=(prior2[j]<=-1.5*vol[j])&(lr[j]>0),highvol=good0)
        scores=dict(breakout=-r20[j],pullback=prior5[j],bounce=prior2[j]/np.maximum(vol[j],1e-8),highvol=-vol[j])
        arms={};controls={}
        for nm,mask in masks.items():
            choose=[];control=[]
            for a in bins:
                e=a[mask[a]]
                if len(e):
                    choose.append(min(e,key=lambda k:(scores[nm][k],C[k])))
                    control.append(min(a,key=lambda k:(-vol[j,k] if nm in ['pullback','highvol'] else -r20[j,k] if nm=='breakout' else vol[j,k],C[k])))
            arms[nm]=np.array(choose,dtype=int);controls[nm]=np.array(control,dtype=int)
        for h,(r,f,sold,etf,ent,t,end) in poss.items():
            clocks=[]
            for offset in [0,(h+6)//2]:
                if (j-85-offset)%(h+6)==0:clocks.append('fixed_'+str(offset))
            if fresh and j>=lock.get((g,h),-1):clocks.append('fresh');lock[g,h]=j+h+7
            if not clocks:continue
            vals={nm:float(r[a].sum()/10) for nm,a in arms.items()};bases={nm:float(r[a].sum()/10) for nm,a in controls.items()}
            pp='highvol' if st0=='acute' else 'pullback' if st0=='repair' else 'breakout' if st0=='bull' else 'bounce' if st0=='range' else 'cash' if st0=='bear' else 'etf'
            for clock in clocks:
                for nm in arms:
                    a=arms[nm];paths.append(dict(h=h,clock=clock,date=ds,entry=str(d[ent].date()),exit=str(d[end].date()),group=g,state=st0,setup=nm,chosen=nm==pp,eligible=len(ix),seats=len(a),filled=int(f[a].sum()),settled=int(sold[a].sum()),net=vals[nm],same_seats_control=bases[nm],same_seats_etf=etf*len(a)/10))
                if pp in arms:
                    v=vals[pp];base=bases[pp];seat=len(arms[pp]);fl=int(f[arms[pp]].sum());se=int(sold[arms[pp]].sum())
                else:v=etf if pp=='etf' else 0.;base=v;seat=0;fl=se=0
                paths.append(dict(h=h,clock=clock,date=ds,entry=str(d[ent].date()),exit=str(d[end].date()),group=g,state=st0,setup='policy',chosen=True,eligible=len(ix),seats=seat,filled=fl,settled=se,net=v,same_seats_control=base,same_seats_etf=etf*seat/10 if pp in arms else v))
    if j%200==0:print('stock setup',j,len(paths),flush=True)
P=pd.DataFrame(paths);P.to_csv(O/'paths_aggregate.csv',index=False);pd.DataFrame(states).to_csv(O/'states.csv',index=False)
out=[];boots=[]
for (h,c,nm),X in P.groupby(['h','clock','setup']):
 for pe,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
  for st0,Z in [('all',Y)]+list(Y.groupby('state')):
   if Z.empty:continue
   Q0=Z.groupby('date')[['net','same_seats_control','same_seats_etf','seats','filled','settled']].mean();n0=len(Q0);z=(Q0.net-Q0.same_seats_control).to_numpy();vv=Q0.net.to_numpy();out.append(dict(h=h,clock=c,period=pe,state=st0,setup=nm,dates=n0,net=vv.mean(),alpha=z.mean(),trim3=np.sort(z)[:-3].mean() if n0>3 else np.nan,mean_seats=Q0.seats.mean(),mean_filled=Q0.filled.mean(),mean_settled=Q0.settled.mean(),vs_etf=(Q0.net-Q0.same_seats_etf).mean(),tail10=np.sort(vv)[:max(1,int(np.ceil(n0*.1)))].mean(),positive=(vv>0).mean()))
   if nm=='policy' and st0=='all' and n0>=10:
    rng=np.random.default_rng(20270102)
    for b in [3,5]:
      ix=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];v=z[ix].mean(1);boots.append(dict(h=h,clock=c,period=pe,dates=n0,block=b,alpha=z.mean(),lo=np.quantile(v,.025),hi=np.quantile(v,.975)))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest(),paths=len(P),dates=P.date.nunique(),states=len(states)),indent=2));print(S[(S.period=='all')&(S.state=='all')].round(4).to_string(index=False),flush=True)

