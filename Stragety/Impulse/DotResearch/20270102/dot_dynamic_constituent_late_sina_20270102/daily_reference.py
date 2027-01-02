from pathlib import Path
import zipfile,json,hashlib
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_dynamic_constituent_late_sina_20270102';P0_SOURCE=R/'research/dot_dynamic_constituent_independent_hf_20270102';P=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_historical_constituent_target_freeze_20270102';T=pd.read_csv(O/'frozen_windows.csv',dtype={'code':str});cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());di={d:i for i,d in enumerate(cal)}
tdx=P0_SOURCE/'hsjday.zip';m=json.loads((P0_SOURCE/'tdx_source_result.json').read_text());assert hashlib.file_digest(tdx.open('rb'),'sha256').hexdigest()==m['sha256'];rights=P0_SOURCE/'rights/gbbq_latest.parquet';rp=P0_SOURCE/'rights/source.json';assert json.loads(rp.read_text())['sha256']=='be6f3892d59470ca7abc21d7687e9644dc3fdd3bc9d92ffa27b437abe6a96736'
G=pd.read_parquet(rights);G=G[(G.category==1)&G.market.isin([0,1])&G.datetime.between(20190101,20261231)].copy();G['symbol']=np.where(G.market==1,'sh.','sz.')+G.code;cols=['hongli_panqianliutong','peigujia_qianzongguben','songgu_qianzongguben','peigu_houzongguben'];G=G.drop_duplicates(['symbol','datetime']+cols);G['day']=pd.to_datetime(G.datetime.astype(str),format='%Y%m%d',errors='coerce').dt.strftime('%Y-%m-%d');G=G[G.day.notna()]
G=G[(G[cols].abs()>1e-8).any(axis=1)]
proof=json.loads((R/'data/issuer_proof.json').read_text());proof.append(dict(code='002281',ex='2026-11-19',payment='2026-11-19',gross=.37,virtual=.37,split=1.,source='https://static.cninfo.com.cn/finalpage/2026-11-11/1225665597.PDF',note='Issuer2026-069, record11/18, exclude repurchased0, cash .37; signal-day before any new holding, no entitlement.'));(O/'new_issuer_proof.json').write_text(json.dumps(proof[-1],indent=2));P0={(x['code'],x['ex']):x for x in proof}
typ=np.dtype([('date','<u4'),('open','<u4'),('high','<u4'),('low','<u4'),('close','<u4'),('amount','<f4'),('volume','<u4'),('reserved','<u4')]);daily=[];issues=[];actions=[];source=[]
with zipfile.ZipFile(tdx) as Z:
 names={x.replace('\\','/'):x for x in Z.namelist()}
 for sym,W in T.groupby('symbol'):
  c=sym[3:];k=f'{sym[:2]}/lday/{sym.replace(".","")}.day';assert k in names,k;raw=Z.read(names[k]);A=np.frombuffer(raw,dtype=typ);V=pd.DataFrame(A);V=V[V.date.between(20190101,20261231)].copy();V['date']=pd.to_datetime(V.date.astype(str),format='%Y%m%d').dt.strftime('%Y-%m-%d');assert V.date.is_unique;V=V.sort_values('date')
  for col in ['open','high','low','close']:V[col]=V[col]/100.
  V['valid']=(V.low>0)&(V.amount>0)&(V.volume>0)&(V.high>=V[['open','close']].max(axis=1))&(V.low<=V[['open','close']].min(axis=1));V=V.set_index('date');trade=V[V.valid].copy();source.append(dict(symbol=sym,rows=len(V),sha256=hashlib.sha256(raw).hexdigest()))
  wanted=set()
  for a in W.itertuples():wanted.update(cal[di[a.date]:di[a.last]+1])
  for date in sorted(wanted):
   before=trade[trade.index<date];prev=float(before.close.iloc[-1]) if len(before) else np.nan;prevdate=before.index[-1] if len(before) else ''
   if date not in trade.index:
    daily.append(dict(symbol=sym,code=c,date=date,active=False,prev=prev,prevdate=prevdate,reference=prev,reference_verified=False,reason='no valid official daily trade'));continue
   q=trade.loc[date];acts=G[(G.symbol==sym)&(G.day>prevdate)&(G.day<=date)];ref=prev;good=np.isfinite(prev);why='normal';cash=0.;pay='';gross=0.
   for day,Q in acts.groupby('day'):
    # Multiple conflicting official records are quarantined even if quote can be adjusted approximately.
    if len(Q)!=1:good=False;why='ambiguous rights rows';issues.append(dict(symbol=sym,date=date,action_date=day,reason=why));continue
    z=Q.iloc[0];ca,rp0,bn,ri=[float(z[v]) for v in cols];ca/=10;bn/=10;ri/=10;p0=P0.get((c,day))
    if p0 and abs(ca-p0['gross'])<=.006 and abs(bn)<1e-8 and abs(ri)<1e-8:
     ref=ref-float(p0['virtual']);cash+=float(p0['gross'])*.8;gross+=float(p0['gross']);pay=p0['payment'];actions.append(dict(symbol=sym,date=date,ex=day,gross=p0['gross'],net=p0['gross']*.8,virtual=p0['virtual'],payment=pay,verified=True,tdx_cash=ca))
    else:
     good=False;why='nonzero unverified corporate action';issues.append(dict(symbol=sym,date=date,action_date=day,reason=why,tdx_cash=ca,bonus=bn,rights=ri));actions.append(dict(symbol=sym,date=date,ex=day,gross=ca,net=np.nan,virtual=np.nan,payment='',verified=False,tdx_cash=ca))
     ref=(ref-ca+ri*rp0)/(1+bn+ri) if 1+bn+ri>0 else np.nan
   # A source proof within window must also have TDX action; fail closed if absent.
   for (pc,pd0),p0 in P0.items():
    if pc==c and prevdate<pd0<=date and pd0 not in set(acts.day):good=False;why='issuer event missing TDX';issues.append(dict(symbol=sym,date=date,action_date=pd0,reason=why))
   avg=float(q.amount)/q.volume;u=1 if q.low*.98<=avg<=q.high*1.02 else 100 if q.low*.98<=avg/100<=q.high*1.02 else 0
   if not u:good=False;why='volume unit unknown'
   daily.append(dict(symbol=sym,code=c,date=date,active=True,prev=prev,prevdate=prevdate,reference=ref,reference_verified=bool(good),reason=why,open=q.open,high=q.high,low=q.low,close=q.close,volume=float(q.volume)*u,amount=float(q.amount),cash_gross=gross,cash_net=cash,payment=pay))
A=pd.DataFrame(daily);A.to_csv(O/'tdx_window_daily.csv',index=False);pd.DataFrame(source).to_csv(O/'tdx_member_manifest.csv',index=False);pd.DataFrame(actions).to_csv(O/'window_actions.csv',index=False);pd.DataFrame(issues,columns=['symbol','date','action_date','reason','tdx_cash','bonus','rights']).to_csv(O/'reference_issues.csv',index=False)
# Frozen original stage signal reference comparison, no substitution, separate cases.
p=P/'ranks_before_quote.csv.manifest.json';import lzma,io
m=json.loads(p.read_text());b=lzma.decompress(b''.join((p.parent/x['name']).read_bytes() for x in m['parts']));assert hashlib.sha256(b).hexdigest()==m['sha256'];R0=pd.read_csv(io.BytesIO(b),dtype={'code':str});S=T.merge(R0[['date','group','code','ref']],on=['date','group','code'],validate='one_to_one').merge(A[['symbol','date','reference','reference_verified','active']],on=['symbol','date'],how='left',validate='many_to_one');S['ref_diff']=S.reference-S.ref;S['ref_match']=S.reference_verified&(S.ref_diff.abs()<=.0051)&S.active
S.to_csv(O/'frozen_signal_reference_crosscheck.csv',index=False)
(O/'daily_reference_result.json').write_text(json.dumps(dict(windows=len(A),active=int(A.active.sum()),verified_refs=int(A.reference_verified.sum()),frozen_seats=len(S),frozen_ref_match=int(S.ref_match.sum()),actions=len(actions),unknown_actions=len([x for x in actions if not x['verified']]),issues=len(issues)),indent=2));print((O/'daily_reference_result.json').read_text(),flush=True)

