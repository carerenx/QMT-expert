from pathlib import Path
import pandas as pd,numpy as np,json,hashlib,time
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_actual_st_native_signal_audit_20270102';O.mkdir(exist_ok=True);U=R/'dot_full_daily_actual_market_20270102'
protocol=dict(scope='all 105 original stocks point-in-time actual source trade and ST flags on original 60 fresh signals plus 53 fresh stricter jump signals, and daily holdings in actual simulated trades at three capitals. Native code filters price, volume, turnover and main board but does not itself explicitly check actual ST flags. Test actual selected/held status, not future metadata. Also audit all selected targets in historical seven-pool source tests, 2020 and novel time; classify missing or nontraded from actual daily status, do not fabricate quotes.',execution='source actual ST available at day; filing may change status before trading session. Daily trade=1 does not guarantee 10am tradability; existing real minutes used for execution. This is a compliance/data quality audit not new transaction or trade recommendation.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
while not (U/'result.json').exists():time.sleep(60)
A=np.load(U/'official_daily_safe.npz');codes=list(A['codes']);dates=list(A['dates']);ci={c:k for k,c in enumerate(codes)};di={d:j for j,d in enumerate(dates)};tr=A['trade'];st=A['st'];a=A['amount'];cl=A['close'];ref=A['preclose']
members=pd.read_csv(R/'v157/members.csv',dtype=str).original.dropna().tolist();assert len(members)==105
def sym(c):return ('sh.' if c.startswith('6') else 'sz.')+c
def check(d,c):
 k=ci.get(sym(c));j=di.get(d)
 if k is None or j is None:return -1,-1,np.nan,np.nan,np.nan
 return int(tr[j,k]),int(st[j,k]),float(a[j,k]),float(cl[j,k]),float(ref[j,k])
rows=[];eligible=[]
for cap in [20000,30000,50000]:
 for pol in ['base','strict']:
  q=R/'dot_pulse_capital_replay_20270102'/str(cap) if pol=='base' else R/('dot_native_fixed_threshold_neighborhood_20270102' if cap==50000 else 'dot_native_jump_threshold_multicap_20270102')/(str(cap)+'_jump_strict')
  N=pd.read_csv(q/'minutes.csv');D=pd.read_csv(q/'daily.csv');F=pd.read_csv(q/'fills.csv',dtype={'code':str});fresh=N[((N['mode']=='dip')&(N.left==11))|((N['mode']=='jump')&(N.left==2))]
  for z in fresh.itertuples():
   for c in z.picks.split():
    tt,ss,vol,px,rf=check(z.day,c);rows.append(dict(source='native',capital=cap,profile=pol,date=z.day,group='original',mode=z.mode,code=c,actual_trade=tt,actual_st=ss,actual_amount=vol,actual_close=px,actual_reference=rf))
   if cap==50000:
    allz=[check(z.day,c) for c in members];eligible.append(dict(profile=pol,date=z.day,mode=z.mode,stocks=len(allz),active=sum(v[0]==1 for v in allz),st_active=sum(v[0]==1 and v[1]==1 for v in allz),unknown_st=sum(v[0]==1 and v[1]<0 for v in allz),unknown_trade=sum(v[0]<0 for v in allz)))
  acts=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str,'date':str});split={(x.code,x.date):float(x.split) for x in acts.itertuples()};pos={};ff={d:T for d,T in F.groupby('date')}
  for day in D.day:
   for c,qty in list(pos.items()):
    sf=split.get((c,day),1.);pos[c]=int(np.floor(qty*sf+1e-8))
   held=set(pos)
   for f0 in ff.get(day,pd.DataFrame()).itertuples():
    pos[f0.code]=pos.get(f0.code,0)+int(f0.qty);assert pos[f0.code]>=0
    if not pos[f0.code]:pos.pop(f0.code)
    held.add(f0.code)
   for c in held:
    tt,ss,vol,px,rf=check(day,c);rows.append(dict(source='native_held',capital=cap,profile=pol,date=day,group='original',mode='held',code=c,actual_trade=tt,actual_st=ss,actual_amount=vol,actual_close=px,actual_reference=rf))
  # Fills actually simulated, group date+code (multiple trades same session remain one stock-day for status count).
  for z in F.groupby(['date','code']).qty.agg(['sum','size']).reset_index().itertuples():
   tt,ss,vol,px,rf=check(z.date,z.code);rows.append(dict(source='native_fill',capital=cap,profile=pol,date=z.date,group='original',mode='fill',code=z.code,actual_trade=tt,actual_st=ss,actual_amount=vol,actual_close=px,actual_reference=rf))
for folder in ['dot_jump_threshold_verified_margin_20270102','dot_jump_threshold_2020_verified_entitlement_20270102','dot_pulse_intraday_overnight_verified_actions_20270102','dot_ths_external_late_replay_20270102']:
 p=R/folder/'plans.csv'
 if not p.exists():continue
 T=pd.read_csv(p)
 if not {'picks','start','group'}.issubset(T.columns):continue
 for z in T.itertuples():
  for c in str(z.picks).split():
   if len(c)!=6:continue
   tt,ss,vol,px,rf=check(z.start,c);rows.append(dict(source=folder,capital=getattr(z,'capital',0),profile=getattr(z,'variant','base'),date=z.start,group=z.group,mode='target',code=c,actual_trade=tt,actual_st=ss,actual_amount=vol,actual_close=px,actual_reference=rf))
P=pd.DataFrame(rows);P.to_csv(O/'selected_status_local.csv',index=False);pd.DataFrame(eligible).to_csv(O/'original_universe_status.csv',index=False)
out=[]
for k,V in P.groupby(['source','profile','capital']):
 W=V.drop_duplicates(['date','group','code']);out.append(dict(source=k[0],profile=k[1],capital=k[2],seats=len(V),unique_stock_days=len(W),traded=int((W.actual_trade==1).sum()),suspended=int((W.actual_trade==0).sum()),unknown_trade=int((W.actual_trade<0).sum()),st_active=int(((W.actual_trade==1)&(W.actual_st==1)).sum()),st_any=int((W.actual_st==1).sum()),unknown_st=int(((W.actual_trade==1)&(W.actual_st<0)).sum())))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);bad=P[(P.actual_trade!=1)|(P.actual_st!=0)];bad.to_csv(O/'exceptions.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest(),rows=len(P),unique_stock_days=len(P[['date','code']].drop_duplicates()),exceptions=len(bad),actual_st_rows=int((P.actual_st==1).sum()),unknown_st_rows=int((P.actual_st<0).sum()),untraded_rows=int((P.actual_trade==0).sum())),indent=2));print(S.to_string(index=False),flush=True)

