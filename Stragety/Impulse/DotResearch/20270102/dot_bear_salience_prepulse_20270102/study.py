from pathlib import Path
import pandas as pd,numpy as np,hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_bear_salience_prepulse_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
I=pd.read_csv(R/'industry72'/'industries.csv',encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry;IND=np.array([I.get(c[3:],'') for c in C]);sectors=sorted(set(IND)-{''})
D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20);er10=etf.adj.pct_change(10);er3=etf.adj.pct_change(3);daily=np.log(D).diff().to_numpy()
raw=(er10<-.04)|(er3>.025);cash=np.ones(len(d),bool);remain=0
for j in range(len(d)):
 if remain>0:cash[j]=False;remain-=1
 elif er10.iloc[j]<-.04:cash[j]=False;remain=11
 elif er3.iloc[j]>.025:cash[j]=False;remain=2
def exec_labels(j,due,a):
 entry=j+1;v=buy[entry,a];price=ho[entry,a];out=np.full(len(a),np.nan);settled=np.zeros(len(a),bool);delay=np.zeros(len(a),int)
 for k in range(due,due+6):
  t=v&np.isnan(out)&sell[k,a];out[t]=ho[k,a[t]];settled[t]=True;delay[t]=k-due
 miss=v&~settled
 if miss.any():
  for k in range(due+5,entry-1,-1):
   z=miss&np.isnan(out)&np.isfinite(hc[k,a]);out[z]=hc[k,a[z]]
 r=np.divide(out,price,out=np.zeros(len(a)),where=v&np.isfinite(out)&np.isfinite(price)&(price>0))-1
 ret=np.zeros(len(a));ret[v]=r[v]-.006
 return float(ret.mean()),int(v.sum()),int(settled.sum()),int((delay>0).sum())
rows=[];state_rows=[]
for g in range(5):
 tgt=np.flatnonzero((G==g)&(IND!=''));res=np.full((len(d),len(tgt)),np.nan);sal=res.copy()
 for k in sectors:
  p=np.flatnonzero((G!=g)&(IND==k));q=np.flatnonzero(IND[tgt]==k)
  if len(p)<10 or not len(q):continue
  H=np.where(eligible[:,p],daily[:,p],np.nan);n=np.isfinite(H).sum(axis=1);med=np.nanmedian(H,axis=1);mad=np.nanmedian(np.abs(H-med[:,None]),axis=1);rr=daily[:,tgt[q]]-med[:,None];rr[n<10,:]=np.nan;res[:,q]=rr;sal[:,q]=np.abs(rr)/np.maximum(mad[:,None],.005)
 sm=pd.DataFrame(sal).rolling(20,min_periods=15).mean().to_numpy();rres=pd.DataFrame(res).rolling(20,min_periods=15).sum().to_numpy();prev='other';lock={'near':-1,'ordinary':-1}
 for j in range(61,len(d)-12):
  if d[j]<pd.Timestamp('2021-01-01'):continue
  p=eligible[j]&(G!=g)&np.isfinite(r20[j]);q=eligible[j,tgt]&np.isfinite(sm[j])&np.isfinite(rres[j]);ix=np.flatnonzero(q)
  if len(ix)<40 or p.sum()<300:prev='other';continue
  bb=float((r20[j,p]>0).mean());bear=er20.iloc[j]<0 and bb<=.40
  state='near' if cash[j] and bear and -.04<=er10.iloc[j]<=-.02 else 'ordinary' if cash[j] and bear and er10.iloc[j]>-.02 else 'other'
  fresh=state!='other' and prev!=state;prev=state;state_rows.append(dict(group=g,date=str(d[j].date()),state=state,breadth=bb,etf10=er10.iloc[j],fresh=fresh))
  if not fresh or j<lock[state]:continue
  lock[state]=j+6;order=ix[np.argsort(sm[j,ix],kind='stable')];lo=order[:len(order)//3];hi=order[-len(order)//3:]
  choose=lambda i,sign:tgt[np.array(sorted(i,key=lambda k:(sign*rres[j,k],C[tgt[k]]))[:5])]
  A=dict(high_loser=choose(hi,1),high_winner=choose(hi,-1),low_loser=choose(lo,1),all_loser=choose(ix,1),highvol=np.array(sorted(tgt[ix],key=lambda k:(-vol[j,k],C[k]))[:5]),whole=tgt[ix])
  due=j+6;priority=next((k+1 for k in range(j+1,due) if raw.iloc[k]),due)
  for pol,end in [('fixed',due),('pulse_priority',priority)]:
   ef=etf.adj_open.iloc[end]/etf.adj_open.iloc[j+1]-1-.002
   for arm,a in A.items():
    r,f,s,z=exec_labels(j,end,a);rows.append(dict(group=g,date=str(d[j].date()),state=state,policy=pol,arm=arm,n=len(a),filled=f,settled=s,delayed=z,net=r,etf=ef,alpha=r-ef,h=end-j-1,pulse_before_exit=priority<due))
P=pd.DataFrame(rows);P.to_csv(O/'paths.csv',index=False);pd.DataFrame(state_rows).to_csv(O/'states.csv',index=False)
out=[]
for (state,pol,arm),W in P.groupby(['state','policy','arm']):
 for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[(W.date>='2024-01-01')&(W.date<='2026-08-06')]),('pre_episode_new',W[W.date>'2026-08-06']),('all',W)]:
  for g,Z in [('ALL',V)]+list(V.groupby('group')):
   if Z.empty:continue
   Q=Z.groupby('date')[['net','etf','alpha','h','pulse_before_exit']].mean();a=Q.alpha
   out.append(dict(state=state,policy=pol,arm=arm,period=per,group=g,dates=len(Q),n=len(Z),net=Q.net.mean(),alpha=a.mean(),trim3=np.sort(a)[:-3].mean() if len(a)>3 else np.nan,trim_net3=np.sort(Q.net)[:-3].mean() if len(a)>3 else np.nan,h=Q.h.mean(),pulse_fraction=Q.pulse_before_exit.mean(),seats=int(Z.n.sum()),filled=int(Z.filled.sum()),settled=int(Z.settled.sum()),delayed=int(Z.delayed.sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);print(S.query("group=='ALL' and arm in ['high_loser','high_winner','all_loser','highvol','whole']")[['state','policy','arm','period','dates','net','alpha','trim3','trim_net3','pulse_fraction']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
(O/'result.json').write_text(json.dumps(dict(paths=len(P),states=len(state_rows),last_price=str(d[-1].date()),trigger_episode_excluded=True),indent=2))
