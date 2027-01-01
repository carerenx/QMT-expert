from pathlib import Path
import hashlib,json,time
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_daily_residual_rotation_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
# Reuse only the verified daily setup (source, causal filters, cap recognition, benchmark and peer groups).
src=R/'dot_actual_daily_state_strategy_20270102/study.py'
s=src.read_text(encoding='utf-8-sig').split('states=[];paths=[];prior={};lock={}')[0].replace("O=R/'dot_actual_daily_state_strategy_20270102'","O=R/'dot_daily_residual_rotation_state_20270102'")
exec(compile(s,'verified_daily_setup','exec'),globals())
protocol=dict(scope='actual full daily public source; no synthetic minutes; all selection at actual close, trade next actual open plus fees; market state from disjoint peer groups; keep fixed clocks and independent regime episodes',signal='calculate prior-only 60d beta of each stock to ETF log return, residual return using beta estimated through prior close; 5d residual mean-reversion when breadth recovers from capitulation, 20d residual strength in broad expansion, low residual volatility in range. Require residual 60d history of 60, no backfill. Higher dispersion follows risk concentration and not automatically an opportunity.',states='repair: prior 5 sessions peer breadth5<=20%, current>=50%, ETF5>0; expansion: ETF20>0, breadth20>=60%; decline: ETF20<0, breadth20<=40%; narrow up: ETF20>0, breadth20<=40%; range otherwise. For repair, buy residual losers (most negative 5d residual per cap bin); expansion residual winners; range low idiosyncratic risk. Decline cash, narrow ETF. Control policies same regimes and exposure, raw momentum/reversal/lowvol, highvol repair, ETF/cash.',interpretation='predefined no optimization, early/2024-2026/late after Aug6, 10/20 day clocks non-overlap, block uncertainty, remove best3, daily open not full execution. Test incremental residualization vs raw factor at identical horizon and dates.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
# Residuals use beta from prior 60 days. ETF log return must be aligned, actual.
m=np.log(E.adj/E.adj.shift(1)).to_numpy()
lm=pd.DataFrame(lr);sm=pd.Series(m);mx=sm.rolling(60,min_periods=60).mean();vx=sm.rolling(60,min_periods=60).var()
mean=lm.rolling(60,min_periods=60).mean()
cov=lm.mul(m,axis=0).rolling(60,min_periods=60).mean()-mean.mul(mx,axis=0)
beta=(cov.div(vx*59/60,axis=0).shift(1)).to_numpy(dtype=np.float32);res=lr-beta*m[:,None]
R5=pd.DataFrame(res).rolling(5,min_periods=5).sum().to_numpy(dtype=np.float32);R20=pd.DataFrame(res).rolling(20,min_periods=20).sum().to_numpy(dtype=np.float32);RV=pd.DataFrame(res).rolling(20,min_periods=20).std().shift(1).to_numpy(dtype=np.float32)
del mean,cov,beta,res,lm
B0=B[B.excluded_group>=0].pivot(index='date',columns='excluded_group',values='dispersion').reindex(d)
Bhi=B0.shift(1).rolling(252,min_periods=126).quantile(.75)
states=[];paths=[];prior={};lock={}
for j,date in enumerate(d):
    if j<130:continue
    ds=str(date.date());poss={}
    for h in [10,20]:
        ent=j+1;t=ent+h;end=min(t+5,len(d)-1)
        if t>=len(d):continue
        f=buy[ent];sold=np.zeros(n,bool);price=np.full(n,np.nan);sg=seg[ent]
        for k in range(t,end+1):
            v=f&~sold&buy[k]&(seg[k]==sg);price[v]=AO[k,v];sold[v]=True
        for k in range(end,ent-1,-1):
            v=f&~sold&np.isnan(price)&np.isfinite(AC[k])&(seg[k]==sg);price[v]=AC[k,v]
        r=np.zeros(n);r[f]=price[f]/AO[ent,f]-1-.006
        assert np.isfinite(r).all()
        etf=float(E.adj_open.iloc[t]/E.adj_open.iloc[ent]-1-.002);poss[h]=(r,f,sold,etf,ent,t,end)
    for g in range(5):
        b5=Q.iloc[j,g];b20=Q20.iloc[j,g];disp=B0.iloc[j,g];hi=Bhi.iloc[j,g]
        if not np.isfinite([b5,b20,disp,hi,prevmin.iloc[j,g],e5.iloc[j],e20.iloc[j]]).all():continue
        st0='repair' if prevmin.iloc[j,g]<=.2 and b5>=.5 and e5.iloc[j]>0 else 'expansion' if e20.iloc[j]>0 and b20>=.6 else 'decline' if e20.iloc[j]<0 and b20<=.4 else 'narrow' if e20.iloc[j]>0 and b20<=.4 else 'range'
        fresh=g in prior and prior[g]!=st0;prior[g]=st0;states.append(dict(date=ds,group=g,state=st0,high_disp=bool(disp>=hi),b5=b5,b20=b20,dispersion=disp,dispersion_threshold=hi))
        good0=good[j]&(st[j]==0)&(G==g)&(close[j]>3)&(close[j]<90)&np.isfinite(vol[j])&(vol[j]>0)&np.isfinite(r5[j])&np.isfinite(r20[j])&(liq[j]>=1e8)&np.isfinite(cap[j])&(cap[j]>0)&np.isfinite(R5[j])&np.isfinite(R20[j])&np.isfinite(RV[j])
        ix=np.flatnonzero(good0)
        if len(ix)<100:continue
        # Stable fixed cap bins, one seat per bin, avoid size concentration.
        bins=np.array_split(ix[np.argsort(cap[j,ix],kind='stable')],10)
        def pick(x,sgn):return np.array([sorted(a,key=lambda k:(sgn*x[k],C[k]))[0] for a in bins])
        a=dict(raw_rev=pick(r5[j],1),raw_mom=pick(r20[j],-1),raw_lowvol=pick(vol[j],1),highvol=pick(vol[j],-1),res_rev=pick(R5[j],1),res_mom=pick(R20[j],-1),res_lowvol=pick(RV[j],1),whole=ix)
        for h,(r,f,sold,etf,ent,t,end) in poss.items():
            clocks=[]
            for offset in [0,(h+6)//2]:
                if (j-130-offset)%(h+6)==0:clocks.append('fixed_'+str(offset))
            if fresh and j>=lock.get((g,h),-1):clocks.append('fresh');lock[g,h]=j+h+7
            if not clocks:continue
            values={k:float(r[v].mean()) for k,v in a.items()};values['etf']=etf;values['cash']=0.
            pp='res_rev' if st0=='repair' else 'res_mom' if st0=='expansion' else 'cash' if st0=='decline' else 'etf' if st0=='narrow' else 'res_lowvol'
            bp='raw_rev' if st0=='repair' else 'raw_mom' if st0=='expansion' else 'cash' if st0=='decline' else 'etf' if st0=='narrow' else 'raw_lowvol'
            hp='highvol' if st0=='repair' else bp
            values['res_policy']=values[pp];values['raw_policy']=values[bp];values['highvol_policy']=values[hp];values['same_state_lowvol']=0. if st0=='decline' else etf if st0=='narrow' else values['raw_lowvol']
            for clock in clocks:paths.append(dict(h=h,clock=clock,date=ds,entry=str(d[ent].date()),exit=str(d[end].date()),group=g,state=st0,high_disp=bool(disp>=hi),eligible=len(ix),**values,stock_selected=pp,stock_filled=int(f[a[pp]].sum()) if pp in a else 0,stock_settled=int(sold[a[pp]].sum()) if pp in a else 0))
    if j%200==0:print('residual rotation',j,len(paths),flush=True)
S=pd.DataFrame(states);P=pd.DataFrame(paths);S.to_csv(O/'states.csv',index=False);P.to_csv(O/'paths_aggregate.csv',index=False)
rows=[];boots=[]
arms=['res_policy','raw_policy','highvol_policy','same_state_lowvol','res_rev','res_mom','res_lowvol','raw_rev','raw_mom','raw_lowvol','highvol','etf','whole','cash']
for (h,c),X in P.groupby(['h','clock']):
    for pe,Y in [('all',X),('early',X[X.date<'2024-01-01']),('recent',X[(X.date>='2024-01-01')&(X.date<='2026-08-06')]),('late',X[X.date>'2026-08-06'])]:
        for st0,Z in [('all',Y)]+list(Y.groupby('state'))+[('dispersion_high',Y[Y.high_disp]),('dispersion_other',Y[~Y.high_disp])]:
            if Z.empty:continue
            Q0=Z.groupby('date')[arms].mean();n0=len(Q0)
            for k in arms:
                base={'res_policy':'raw_policy','res_rev':'raw_rev','res_mom':'raw_mom','res_lowvol':'raw_lowvol'}.get(k,'etf');z=Q0[k];dd=z-Q0[base]
                rows.append(dict(h=h,clock=c,period=pe,state=st0,arm=k,base=base,dates=n0,mean=z.mean(),delta=dd.mean(),trim3=np.sort(dd)[:-3].mean() if n0>3 else np.nan,tail10=np.sort(z)[:max(1,int(np.ceil(n0*.1)))].mean(),positive=(z>0).mean()))
            if st0=='all' and pe in ['all','recent','late'] and n0>=10:
                dd=(Q0.res_policy-Q0.raw_policy).to_numpy();rng=np.random.default_rng(20270102)
                for b in [3,5]:
                    ii=((rng.integers(0,n0,size=(5000,int(np.ceil(n0/b))))[:,:,None]+np.arange(b))%n0).reshape(5000,-1)[:,:n0];v=dd[ii].mean(1);boots.append(dict(h=h,clock=c,period=pe,dates=n0,block=b,delta=dd.mean(),lo=float(np.quantile(v,.025)),hi=float(np.quantile(v,.975))))
A0=pd.DataFrame(rows);A0.to_csv(O/'summary.csv',index=False);pd.DataFrame(boots).to_csv(O/'paired_block.csv',index=False);(O/'result.json').write_text(json.dumps(dict(source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest(),states=len(S),paths=len(P),dates=P.date.nunique(),state_counts=S.state.value_counts().to_dict()),indent=2));print(A0[(A0.period=='all')&(A0.state=='all')&A0.arm.isin(['res_policy','raw_policy','highvol_policy','same_state_lowvol'])].round(4).to_string(index=False),flush=True)

