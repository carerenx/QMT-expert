from pathlib import Path
import json,hashlib,zipfile
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_dynamic_constituent_late_eligibility_consensus_20270102';P=R/'research/dot_dynamic_constituent_late_ths_20270102';HF=R/'research/dot_dynamic_constituent_independent_hf_20270102';D=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_historical_constituent_target_freeze_20270102'
G=pd.read_csv(P/'hf_group_audit.csv');A=pd.read_csv(P/'hf_daily_audit.csv');S=pd.read_csv(P/'hf_signal_crosscheck.csv',dtype={'code':str});T=pd.read_csv(P/'frozen_signal_reference_crosscheck.csv',dtype={'code':str});Q=pd.read_csv(D/'observed_rank.csv',dtype={'code':str});Q=Q[Q.date>'2026-08-06'].copy();F=pd.read_csv(P/'frozen_windows.csv',dtype={'code':str})
expected=[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 09:30','2020-01-01 11:30',freq='min')]+[d.strftime('%H:%M') for d in pd.date_range('2020-01-01 13:01','2020-01-01 15:00',freq='min')]
tdx=HF/'hsjday.zip';m=json.loads((HF/'tdx_source_result.json').read_text());assert hashlib.file_digest(tdx.open('rb'),'sha256').hexdigest()==m['sha256']
typ=np.dtype([('date','<u4'),('open','<u4'),('high','<u4'),('low','<u4'),('close','<u4'),('amount','<f4'),('volume','<u4'),('reserved','<u4')])
rejected=json.loads((O/'rejected_manifest.json').read_text());rm={(a['symbol'],a['date']):a for a in rejected};seen=[];res=[]
with zipfile.ZipFile(tdx) as Z:
 names={x.replace('\\','/'):x for x in Z.namelist()}
 for q in Q.itertuples():
  sym=('sz.' if q.code.startswith('00') else 'sh.')+q.code;f=P/(sym+'.parquet') if q.valid else (O/(sym+'_'+q.date+'.parquet')) if (sym,q.date) in rm and rm[sym,q.date]['source']=='new-single-day' else P/(sym+'.parquet')
  if not q.valid and (sym,q.date) not in rm:f=None
  if not q.valid and (sym,q.date) in rm and rm[sym,q.date]['source']=='new-single-day':
   raw=O/'raw'/(sym+'_'+q.date+'.json');assert hashlib.file_digest(raw.open('rb'),'sha256').hexdigest()==rm[sym,q.date]['sha']
  if f is None or not f.exists():V=pd.DataFrame()
  else:U=pd.read_parquet(f);V=U[U.date==q.date].sort_values('timestamp')
  daily=False;actual_p=actual_volume=ref=errp=errv=erra=np.nan;actual=None
  if len(V)==241 and V.timestamp.dt.strftime('%H:%M').tolist()==expected:
   key=f'{sym[:2]}/lday/{sym.replace(".","")}.day';raw=Z.read(names[key]);Z0=np.frombuffer(raw,dtype=typ);row=Z0[Z0['date']==int(q.date.replace('-',''))];assert len(row)==1;d=row[0]
   a=np.array([V.open.iloc[0],V.high.max(),V.low.min(),V.close.iloc[-1]]);b=np.array([d[x]/100 for x in ['open','high','low','close']]);errp=float(np.max(abs(a-b)));vol=float(d['volume']);amt=float(d['amount']);avg=amt/vol;u=1 if b[2]*.98<=avg<=b[1]*1.02 else 100 if b[2]*.98<=avg/100<=b[1]*1.02 else 0;errv=abs(V.volume.sum()/(vol*u)-1) if u else np.inf;erra=abs(V.amount.sum()/amt-1);daily=errp<=.0051 and errv<=.01 and erra<=.01 and u>0
   actual_p=float(V.close.iloc[30]);actual_volume=float(V.volume.iloc[26:31].sum())
   if daily:
    if q.valid:
     x=T[(T.date==q.date)&(T.group==q.group)&(T.code==q.code)];assert len(x)==1;ref=float(x.reference.iloc[0]);assert x.ref_match.iloc[0]
     actual=bool(actual_volume>0 and 3<actual_p<90 and abs(actual_p/ref-1)<.093)
    elif not 3<actual_p<90:actual=False
  res.append(dict(date=q.date,group=q.group,code=q.code,rank=q.rank,frozen_valid=bool(q.valid),frozen_price=q.actual5m_price,actual_price=actual_p,frozen_volume=q.volume,actual_volume=actual_volume,ref=ref,daily_verified=bool(daily),daily_price_error=errp,daily_volume_error=errv,daily_amount_error=erra,actual_valid=actual,eligibility_same=actual is not None and bool(actual)==bool(q.valid)))
j=pd.DataFrame(res);j.to_csv(O/'rank_eligibility.csv',index=False)
cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)};groups=[]
for k,U in F.groupby(['date','group']):
 d,g=k;q=j[(j.date==d)&(j.group==g)];stable=bool(q.eligibility_same.all() and len(q)>=5 and q.frozen_valid.sum()==5 and q.actual_valid.eq(True).sum()==5);good=[]
 for w in U.itertuples():
  last=cal[min(di[w.date]+w.hold,di[w.last])];V=A[(A.symbol==w.symbol)&(A.date>=w.date)&(A.date<=last)]
  good.append(len(V)==di[last]-di[w.date]+1 and V.quality.all())
 x=G[(G.date==d)&(G.group==g)].iloc[0].to_dict();x['rank_consensus']=stable;x['rank_queries']=len(q);x['rank_verified']=int(q.eligibility_same.sum());x['scheduled_daily_seats']=sum(good);x['exact_signal_verified']=x['scheduled_verified'];x['one_tick_signal_verified']=x['scheduled_tick_verified'];x['scheduled_verified']=stable and all(good);x['scheduled_tick_verified']=x['scheduled_verified'];groups.append(x)
Z=pd.DataFrame(groups);Z.to_csv(O/'consensus_group_audit.csv',index=False)
r=dict(rank_queries=len(j),actual_eligible_verified=int(j.eligibility_same.sum()),rank_consensus_groups=int(Z.rank_consensus.sum()),strict_daily_consensus_groups=int(Z.scheduled_verified.sum()),exact_signal_groups=int(Z.exact_signal_verified.sum()),one_tick_signal_groups=int(Z.one_tick_signal_verified.sum()),dates=int(Z[Z.scheduled_verified].date.nunique()))
(O/'result.json').write_text(json.dumps(r,indent=2));print(r);print(Z[['date','group','rank_queries','rank_verified','scheduled_daily_seats','rank_consensus','scheduled_verified']].to_string(index=False))
