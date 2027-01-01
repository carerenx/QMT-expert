from pathlib import Path
import numpy as np,pandas as pd,hashlib,json,math
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_wide_daily_20270102';OUT=R/'dot_slow_lowvol_20270102'
exec(compile((SRC/'study.py').read_text(encoding='utf8').split('raw=[];events=[];states=[]')[0],'verified_wide_reader','exec'),globals());O=OUT
# Include observations on ST securities as marks, do not silently carry stale non-ST marks.
M=[];OH=[];S=[];DE=[]
for e in sorted(meta['files'],key=lambda x:x['path']):
 Q=pq.read_table(SRC/Path(e['path']).name,columns=['date','instrument','hfq_close','hfq_open','raw_valid','adjustment_valid','list_state','tradestatus','limit_rule']).to_pandas().sort_values(['date','instrument'])
 assert Q.instrument.to_numpy().reshape(-1,len(C))[0].tolist()==C
 sh=(-1,len(C));rule=Q.limit_rule.astype(str);vv=(Q.raw_valid&Q.adjustment_valid&(Q.tradestatus=='1')&(Q.list_state=='LISTED')).to_numpy().reshape(sh)
 M.append(np.where(vv,Q.hfq_close.to_numpy(dtype=np.float32).reshape(sh),np.nan))
 OH.append(np.where(vv,Q.hfq_open.to_numpy(dtype=np.float32).reshape(sh),np.nan))
 lim=np.where(rule.str.startswith('MAIN_ST_5'),.05,np.where(rule.str.startswith('CHINEXT_20')|rule.str.startswith('STAR_20'),.20,.10)).reshape(sh)
 kn=(rule.str.startswith('MAIN_ST_5')|rule.str.startswith('ORDINARY_10')|rule.str.startswith('CHINEXT_20')|rule.str.startswith('STAR_20')).to_numpy().reshape(sh);n=len(Q)//len(C);start=sum(x.shape[0] for x in S)
 S.append(vv&kn&np.isfinite(pre[start:start+n])&(pre[start:start+n]>0)&(rawopen[start:start+n]>np.round(pre[start:start+n]*(1-lim),2)+.005))
 DE.append((Q.list_state=='DELISTED').to_numpy().reshape(sh));del Q,rule
marks=np.concatenate(M);opens=np.concatenate(OH);sellall=np.concatenate(S);delist=np.concatenate(DE);del M,OH,S,DE
ip=R/'industry72'/'industries.csv';I=pd.read_csv(ip,encoding='utf-8-sig',dtype={'code':str,'industry':str}).drop_duplicates('code').set_index('code').industry
IND=np.array([I.get(c[3:],'') for c in C]);D=pd.DataFrame(hc);r20=(D/D.shift(20)-1).to_numpy();er20=etf.adj.pct_change(20)
eopen=etf.open.to_numpy();eclose=etf.close.to_numpy();ea=etf.adj.to_numpy();eao=etf.adj_open.to_numpy();eref=np.r_[ea[0],ea[:-1]]/(eao/eopen);eb=(eopen<np.round(eref*1.1,3)-.0005);es=(eopen>np.round(eref*.9,3)+.0005);eliq=etf.amount.rolling(20).median().shift(1).to_numpy()
anchor=next(j for j in range(len(d)) if d[j]>=pd.Timestamp('2021-01-01'));plan={}
for g in range(5):
 for clock in [0,20]:
  for j in range(anchor+clock,len(d)-1,41):
   q=eligible[j]&np.isfinite(r20[j]);p=q&(G!=g);t=q&(G==g)&(IND!='')
   if p.sum()<300 or t.sum()<30:continue
   bb=float((r20[j,p]>0).mean());e=er20.iloc[j];st='bull' if e>0 and bb>=.60 else 'bear' if e<0 and bb<=.40 else 'mixed'
   order=np.array(sorted(np.flatnonzero(t),key=lambda i:(vol[j,i],C[i])));plan[(g,clock,j+1)]=(st,order)
def fee(x,stock,sell):return max(5.,x*.0003)+(x*.001 if stock and sell else 0.)
def sim(g,clock,capital,slip,pol):
 cash=float(capital);positions=[];rows=[];nplan=nbuy=nsell=block=ndead=underlot=carry=0;fees=0.;turn=0.
 for j in range(anchor,len(d)):
  z=[]
  for k,u,due,last in positions:
   if k>=0 and delist[j,k]:
    ndead+=1;continue # conservative entire position writeoff, no unverifiable residual proceeds.
   if j>=due:
    can=es[j] if k==-1 else sellall[j,k];op=eao[j] if k==-1 else opens[j,k]
    if can and np.isfinite(op) and op>0:
     gross=u*op*(1-slip);f=fee(gross,k!=-1,True);cash+=gross-f;nsell+=1;fees+=f;turn+=gross;continue
    block+=1
   z.append((k,u,due,last))
  positions=z
  a=plan.get((g,clock,j))
  if a:
   st,order=a;active=st!='bear' or pol=='always5'
   if active:
    picks=[-1] if pol=='etf' else order[:20] if pol=='low20' else order[:5]
    nplan+=len(picks);budget=cash/len(picks)
    if positions:carry+=1
    for k in picks:
     if k in [x[0] for x in positions]:continue
     good=eb[j] if k==-1 else buy[j,k];pr=eopen[j] if k==-1 else rawopen[j,k];adj=eao[j] if k==-1 else ho[j,k];cap=eliq[j]*.001 if k==-1 else liq[j-1,k]*.001
     if not good or not np.isfinite(pr) or pr<=0 or not np.isfinite(adj) or adj<=0 or not np.isfinite(cap):continue
     maxb=min(budget,cash,cap);qty=math.floor(max(0,maxb-5)/(pr*(1+slip)*100))*100
     while qty>0:
      gross=qty*pr*(1+slip);f=fee(gross,k!=-1,False)
      if gross+f<=maxb+1e-8:break
      qty-=100
     if qty<=0:underlot+=1;continue
     cash-=gross+f;assert cash>=-1e-7;nbuy+=1;fees+=f;turn+=gross
     positions.append((int(k),qty*pr/adj,j+40,adj))
  V=0.;z=[]
  for k,u,due,last in positions:
   m=ea[j] if k==-1 else marks[j,k]
   if np.isfinite(m) and m>0:last=m
   V+=u*last;z.append((k,u,due,last))
  positions=z;rows.append(dict(date=str(d[j].date()),eq=cash+V,cash=cash,held=len(positions)))
 return pd.DataFrame(rows),dict(planned=nplan,buy=nbuy,sold=nsell,blocked_sell_days=block,writeoff=ndead,underlot=underlot,carry=carry,open_end=len(positions),fees=fees,turnover_cash=turn)
out=[];trades=[];curves=[]
for g in range(5):
 for clock in [0,20]:
  for capital in [100000,500000]:
   for slip in [.001,.002]:
    for pol in ['low5','low20','always5','etf']:
     Q,X=sim(g,clock,capital,slip,pol);X.update(group=g,clock=clock,capital=capital,slip=slip,policy=pol);trades.append(X);Q['group']=g;Q['clock']=clock;Q['capital']=capital;Q['slip']=slip;Q['policy']=pol;curves.append(Q)
     daily=Q['eq'].pct_change();daily.iloc[0]=Q['eq'].iloc[0]/capital-1
     for per,mask in [('early',Q.date<'2024-01-01'),('recent',(Q.date>='2024-01-01')&(Q.date<='2026-08-06')),('independent',Q.date>'2026-08-06'),('all',np.ones(len(Q),bool))]:
      rr=daily[mask].to_numpy();eq=np.r_[1,np.cumprod(1+rr)];out.append(dict(group=g,clock=clock,capital=capital,slip=slip,policy=pol,period=per,days=len(rr),total=eq[-1]-1,annual=eq[-1]**(252/len(rr))-1,dd=(eq/np.maximum.accumulate(eq)-1).min(),cash_mean=(Q.cash[mask]/Q['eq'][mask]).mean()))
S=pd.DataFrame(out);T=pd.DataFrame(trades);P=pd.concat(curves,ignore_index=True);S.to_csv(O/'summary.csv',index=False);T.to_csv(O/'trades_summary.csv',index=False);P.to_csv(O/'curves.csv',index=False)
A=S.groupby(['clock','capital','slip','policy','period']).agg(total=('total','mean'),annual=('annual','mean'),dd=('dd','mean'),worst_ann=('annual','min'),cash=('cash_mean','mean')).reset_index();A.to_csv(O/'aggregate.csv',index=False)
print(A.query("capital==100000 and slip==0.002")[['clock','policy','period','total','annual','dd','worst_ann','cash']].to_string(index=False,float_format=lambda x:f'{100*x:.3f}'))
print(T.groupby(['capital','slip','policy'])[['planned','buy','sold','blocked_sell_days','writeoff','underlot','carry','open_end']].sum().to_string())
(O/'result.json').write_text(json.dumps(dict(plans=len(plan),accounts=len(T),dates=len(d)-anchor,last=str(d[-1].date()),industry_sha=hashlib.sha256(ip.read_bytes()).hexdigest()),indent=2))
