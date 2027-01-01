from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_sse_option_pulse_state_20270102';O.mkdir(exist_ok=True);U=R/'dot_sse_option_daily_20270102';man=json.loads((U/'pulse_source_manifest.json').read_text());assert len(man)==76
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));rows=[];agg=[]
for z in man:
 p=U/'raw'/(z['date']+'.json');raw=p.read_bytes();assert hashlib.sha256(raw).hexdigest()==z['sha256'];t=raw.decode('utf8');q=json.loads(t[t.index('{'):t.rindex('}')+1])['result'];assert len(q)==z['rows']
 def num(v):return float(v.replace(',',''))
 parsed=[]
 for x in q:
  assert x['TRADE_DATE'].replace('-','')==z['date'];cv=num(x['CALL_VOLUME']);pv=num(x['PUT_VOLUME']);co=num(x['LEAVES_CALL_QTY']);po=num(x['LEAVES_PUT_QTY']);assert cv+pv==num(x['TOTAL_VOLUME']) and co+po==num(x['LEAVES_QTY']) and cv>0 and co>0
  actual=num(x['CP_RATE']);assert abs(100*pv/cv-actual)<=.0051,(z['date'],x['SECURITY_CODE'],actual,100*pv/cv)
  parsed.append(dict(prior=x['TRADE_DATE'],code=x['SECURITY_CODE'],call_volume=cv,put_volume=pv,call_oi=co,put_oi=po,volume_pcr=pv/cv,oi_pcr=po/co,relative_put_turn=(pv/cv)/(po/co)))
 Q=pd.DataFrame(parsed);rows.extend(parsed);Q=Q[Q.code.isin(['510050','510300'])];assert len(Q)==2
 a=Q.sum(numeric_only=True);x=Q.set_index('code');j=d.get_loc(pd.Timestamp(parsed[0]['prior']));assert j+1<len(d)
 agg.append(dict(date=str(d[j+1].date()),prior=parsed[0]['prior'],vol_pcr=a.put_volume/a.call_volume,oi_pcr=a.put_oi/a.call_oi,rel_turn=(a.put_volume/a.call_volume)/(a.put_oi/a.call_oi),pcr50=x.loc['510050','volume_pcr'],pcr300=x.loc['510300','volume_pcr'],oi50=x.loc['510050','oi_pcr'],oi300=x.loc['510300','oi_pcr'],both_high_vol=bool((Q.volume_pcr>=1).all()),both_high_oi=bool((Q.oi_pcr>=1).all())))
F=pd.DataFrame(agg);F.to_csv(O/'features.csv',index=False);pd.DataFrame(rows).to_csv(O/'source_aggregate.csv',index=False)
# Put/call trades are activity, not proof of net buying, net short positions or actual implied volatility.
for name,x in [('put_volume_dominant',F.vol_pcr>=1),('put_oi_dominant',F.oi_pcr>=1),('put_turn_above_call',F.rel_turn>=1),('both_volume_dominant',F.both_high_vol),('both_oi_dominant',F.both_high_oi),('put50_300_disagree',(F.pcr50>=1)!=(F.pcr300>=1))]:F[name]=x
masks=['put_volume_dominant','put_oi_dominant','put_turn_above_call','both_volume_dominant','both_oi_dominant','put50_300_disagree']
out=[];T=[]
def evaluate(P,name):
 P=P.merge(F[['date']+masks],on='date',validate='many_to_one');T.append(P.assign(sample=name))
 for (cap,group,mode),W in P.groupby(['capital','group','mode']):
  for per,V in [('early',W[W.date<'2024-01-01']),('recent',W[W.date>='2024-01-01']),('all',W)]:
   if V.empty:continue
   Q=V.groupby('date').agg({'net':'mean',**{x:'first' for x in masks}})
   for m in masks:
    for yes in [True,False]:
     flag=Q[m]==yes;v=Q.net;delta=v*(flag-flag.mean());sel=v[flag]
     out.append(dict(sample=name,capital=cap,group=group,mode=mode,period=per,policy=m,kept=yes,dates=len(v),selected=int(flag.sum()),full=v.mean(),selected_net=sel.mean(),same_risk_delta=delta.mean(),trim3=np.sort(delta)[:-3].mean() if len(delta)>3 else np.nan,selected_trim3=np.sort(sel)[:-3].mean() if len(sel)>3 else np.nan))
E=pd.read_csv(R/'dot_v193_breadth_continuous_20270102'/'episode_aggregate.csv');E=E[(E.policy=='base')&E['mode'].isin(['dip','jump'])].rename(columns={'day':'date'});E['group']='native';assert len(E)==120;evaluate(E[['date','capital','group','mode','net']],'native_stage')
for name,path,mode in [('qualified_dip','dot_actual_breadth_minute_budget_20270102','dip'),('qualified_jump','dot_jump_stock_participation_20270102','jump'),('2020','dot_actual_breadth_2020_minute_budget_20270102',None)]:
 P=pd.read_csv(R/path/'rounds.csv');P=P[(P.variant=='base')&(P.pressure=='strict')]
 if 'capital' not in P:P['capital']=50000
 if 'mode' not in P:P['mode']=mode
 if mode:P=P[P['mode']==mode]
 P=P[P.capital==50000].copy();P['group']=np.where(P.group=='original','original','external');P=P.rename(columns={'start':'date','ret_mark':'net'});evaluate(P[['date','capital','group','mode','net']],name)
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);pd.concat(T,ignore_index=True).to_csv(O/'event_aggregate.csv',index=False);(O/'result.json').write_text(json.dumps(dict(prior_dates=len(F),source_rows=len(rows),native_stages=120,paths=sum(len(x) for x in T),hypotheses=len(masks),source_manifest_sha=hashlib.sha256((U/'pulse_source_manifest.json').read_bytes()).hexdigest()),indent=2))
print('native',S.query("sample=='native_stage' and capital==50000 and period=='all' and kept==True")[['mode','policy','dates','selected','full','selected_net','same_risk_delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print('external',S.query("sample!='native_stage' and group=='external' and period=='all' and kept==True")[['sample','mode','policy','dates','selected','full','selected_net','same_risk_delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

