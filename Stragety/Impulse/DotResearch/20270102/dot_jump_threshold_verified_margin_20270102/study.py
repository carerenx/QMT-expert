from pathlib import Path
import hashlib,json
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_threshold_verified_margin_20270102';O.mkdir(exist_ok=True);P=R/'dot_jump_threshold_external_margin_20270102'
s=(P/'generated.py').read_text(encoding='utf8').replace("OUT=ROOT/'dot_jump_threshold_external_margin_20270102'","OUT=ROOT/'dot_jump_threshold_verified_margin_20270102'")
s=s.replace('listingdates={',"listingdates={('002911','2021-04-22'):(70,'2021-04-22'),")
# All 38 original dates remain frozen, all groups/capitals/pressure variants.
(O/'issuer_proof.json').write_text(json.dumps(dict(code='002911',issuer='2021-043',record='2021-04-21',ex='2021-04-22',first_trade='2021-04-22',payment='2021-04-22',gross_dividend=.6,capital_reserve_transfer=.7,source='https://epaper.cs.com.cn/zgzqb/html/2021-04/16/nw.D110000zgzqb_20210416_8-B010.htm',proposal='https://disc.static.szse.cn/disc/disk02/finalpage/2021-03-23/62cf124f-3b0a-40ac-9d42-6464c9a4f705.PDF'),indent=2))
(O/'protocol.json').write_text(json.dumps(dict(purpose='same 1064 frozen paths, issuer verified 002911 listing only. Descriptive neighboring jump magnitude buckets [2.5,2.6],(2.6,2.7],(2.7,3],>3% to inspect monotonicity and date clustering; do not optimize on these historical buckets. Group-level dates are not independent samples.',source='previous exact minute path and public issuer notice'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'verified_margin_listing','exec'),globals())
pd.testing.assert_frame_equal(pd.read_csv(P/'plans.csv'),pd.read_csv(O/'plans.csv'),check_dtype=False)
Q=pd.read_csv(O/'rounds.csv');Z0=pd.read_csv(P/'rounds.csv');assert set(Q.runid)==set(Z0.runid)
Z=Q.set_index('runid').join(Z0.set_index('runid')[['ret_mark','settled']],rsuffix='_old');changed=Z[(abs(Z.ret_mark-Z.ret_mark_old)>1e-9)|(Z.settled!=Z.settled_old)]
changed.reset_index()[['runid','ret_mark','ret_mark_old','settled','settled_old']].to_csv(O/'changed_paths.csv',index=False)
assert len(changed)<=4
bad=set(pd.read_csv(O/'invalid_quotes.csv').runid) if (O/'invalid_quotes.csv').stat().st_size>5 else set();Q['valid']=Q.settled&~Q.runid.isin(bad);Q['margin']=np.where(Q.etf_short<=.026,'2.5to2.6','above2.6')
Q['bucket']=pd.cut(Q.etf_short,[.025,.026,.027,.03,1.],labels=['2.5–2.6','2.6–2.7','2.7–3.0','>3.0'],include_lowest=True).astype(str)
out=[]
for (cap,pr),T in Q[Q.valid].groupby(['capital','pressure']):
 for scope,V in [('original',T[T.group=='original']),('external',T[T.group!='original']),('all',T)]:
  for var in ['band','margin','bucket']:
   for side,W in V.groupby(var):
    for period,X in [('all',W),('early',W[W.start<'2024-01-01']),('recent',W[W.start>='2024-01-01'])]:
     if X.empty:continue
     z=X.groupby('start').ret_mark.mean();out.append(dict(capital=cap,pressure=pr,scope=scope,classify=var,side=side,period=period,pairs=len(X),dates=len(z),mean=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,wins=int((z>0).sum()),losses=int((z<0).sum()),dd=X.groupby('start').dd.mean().mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);Q[['group','capital','pressure','start','band','margin','bucket','etf_short','valid','ret_mark','dd','corp']].to_csv(O/'date_aggregate.csv',index=False);print('changed',len(changed),flush=True);print(S[(S.capital==50000)&(S.period=='all')&(S.scope!='all')&(S.classify=='bucket')].round(5).to_string(index=False),flush=True)

