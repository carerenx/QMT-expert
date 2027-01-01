from pathlib import Path
import sys,json,hashlib,numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_pre_pulse_20270102';O.mkdir(exist_ok=True)
s=(R/'dot_regime_style_20270101'/'study.py').read_text(encoding='utf8').split('allrows=[];sentinel={}')[0]
s=s.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_pre_pulse_20270102"').replace('sched=np.arange(start,len(days)-10,10);end=sched+10;N=len(sched)','sched=np.arange(start,len(days)-12);end=sched+12;N=len(sched)')
s=s.replace('return dict(r10=r10[sched]', '''ext={}
 for clock,m in [(0,30),(5,35)]:
  ten=scale[sched]*p[sched,m]
  ext[f'morn{clock}']=ten/adj[sched-1]-1
  ext[f'raw10_{clock}']=ten/adj[sched-10]-1
  ext[f'raw3_{clock}']=ten/adj[sched-3]-1
  ext[f'q{clock}']=(liq[sched]>=1e8)&(p[sched,m]>3)&(p[sched,m]<90)&(v[sched,m]>0)&(np.abs(p[sched,m]/ref[sched]-1)<.093)&np.isfinite(vol[sched])&(vol[sched]>0)
  for h in range(1,13):
   ext[f'r{h}_{clock}']=(scale[sched+h]*p[sched+h,m+10])/(scale[sched]*p[sched,m+11])-1
 return dict(**ext,need_dip=.96/(adj[sched-1]/adj[sched-10])-1,need_jump=1.025/(adj[sched-1]/adj[sched-3])-1,r10=r10[sched]''')
exec(compile(s,'verified_reader','exec'),globals())
D=pd.Index(days[sched].strftime('%Y-%m-%d'));S=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day').reindex(D);assert S.eligible.notna().all()
# future exit times are used only for prospective state-priority policy labels, never admission.
close_cash=pd.read_csv(R/'dot_regime_20270101'/'states.csv').set_index('day').eligible
codes=[];grp=[];arr=[]
for g,fp,n in folders:
 f=R/fp;au=pd.read_csv(f/'audit.csv',dtype={'code':str});cs=sorted(c for c in au.loc[au.accepted,'code'] if c!='510300');assert len(cs)==n and not set(cs)&set(codes);ac=actions(f)
 for c in cs:arr.append(read(c,f,ac));codes.append(c);grp.append(g)
 print(g,len(cs),flush=True)
C=np.array(codes);G=np.array(grp);M={k:np.stack([z[k] for z in arr],axis=1) for k in arr[0]};del arr
rows=[]
for g,fp,n in folders:
 for clock in [0,5]:
  for j,t in enumerate(sched):
   if not bool(S.eligible.iloc[j]):continue
   if EF[f'raw10_{clock}'][j]<-.04 or EF[f'raw3_{clock}'][j]>.025:continue
   nd=EF['need_dip'][j]>=-.02;nu=EF['need_jump'][j]<=.02
   if nd==nu:continue
   mode='dip' if nd else 'jump';h=12 if nd else 3;q=M[f'q{clock}'][j];pe=q&(G!=g);ta=q&(G==g);ix=np.flatnonzero(ta)
   if pe.sum()<100 or len(ix)<10:continue
   broad=(M[f'morn{clock}'][j,pe]>0).mean();confirm=EF[f'morn{clock}'][j]>=.003 and broad>=.6
   # All selection known at decision time. No threshold tuned after seeing returns.
   rank=M['vol'][j] if nd else M['old'][j];pick=sorted(ix,key=lambda k:(-rank[k],C[k]))[:5]
   # Priority exit if active original pulse/settlement status at next 10:00. T+1 min.
   hp=h
   for k in range(1,h+1):
    date=days[t+k].strftime('%Y-%m-%d')
    if date in close_cash.index and not bool(close_cash.loc[date]):hp=k;break
   z=dict(group=g,clock=clock,j=j,date=D[j],mode=mode,confirmed=confirm,breadth=broad,morning=EF[f'morn{clock}'][j],need_dip=EF['need_dip'][j],need_jump=EF['need_jump'][j],hold=h,priority_hold=hp,codes=' '.join(C[pick]))
   for pol,k in [('fixed',h),('priority',hp)]:
    rr=M[f'r{k}_{clock}'][j];z.update({f'etf_{pol}':EF[f'r{k}_{clock}'][j],f'whole_{pol}':rr[ix].mean(),f'top_{pol}':rr[pick].mean()})
   rows.append(z)
B=pd.DataFrame(rows);B.to_csv(O/'panel.csv',index=False)
# Nonoverlapping prospective policies; near state vs confirmation, same date ETF and whole.
paths=[]
for (g,clock,mode),Q in B.groupby(['group','clock','mode']):
 for entry_filter in ['all_near','confirmed','unconfirmed']:
  X=Q if entry_filter=='all_near' else Q[Q.confirmed==(entry_filter=='confirmed')]
  for pol in ['fixed','priority']:
   lock=-1
   for r in X.sort_values('j').itertuples():
    if r.j<lock:continue
    h=r.hold if pol=='fixed' else r.priority_hold;lock=r.j+h+1
    for arm,cost in [('etf',.002),('whole',.006),('top',.006)]:
     v=getattr(r,arm+'_'+pol)-cost;base=getattr(r,'etf_'+pol)-.002;whole=getattr(r,'whole_'+pol)-.006
     paths.append(dict(group=g,clock=clock,mode=mode,entry_filter=entry_filter,policy=pol,arm=arm,date=r.date,h=h,net=v,alpha=v-base,stockalpha=v-whole,confirmed=r.confirmed))
P=pd.DataFrame(paths);P.to_csv(O/'paths.csv',index=False);out=[]
for (clock,mode,filt,pol,arm),Z in P.groupby(['clock','mode','entry_filter','policy','arm']):
 for period,V in [('early',Z[Z.date<'2024-01-01']),('recent',Z[Z.date>='2024-01-01']),('all',Z)]:
  for g,X in [('ALL',V)]+list(V.groupby('group')):
   if X.empty:continue
   A=X.groupby('date')[['net','alpha','stockalpha','h']].mean()
   out.append(dict(clock=clock,mode=mode,filter=filt,policy=pol,arm=arm,period=period,group=g,n=len(X),dates=len(A),net=A.net.mean(),alpha=A.alpha.mean(),stockalpha=A.stockalpha.mean(),trim3=np.sort(A.net)[:-3].mean() if len(A)>3 else np.nan,trim3alpha=np.sort(A.alpha)[:-3].mean() if len(A)>3 else np.nan,h=A.h.mean()))
S1=pd.DataFrame(out);S1.to_csv(O/'summary.csv',index=False);print(S1.query("group=='ALL' and filter=='confirmed'").to_string(index=False,float_format=lambda x:f'{100*x:.3f}'));print(B.groupby(['clock','mode','confirmed']).date.nunique(),flush=True)
(O/'result.json').write_text(json.dumps(dict(stocks=len(C),rows=len(B),paths=len(P),states={str(k):int(n) for k,n in B.groupby(['clock','mode','confirmed']).size().items()})),encoding='utf8')
