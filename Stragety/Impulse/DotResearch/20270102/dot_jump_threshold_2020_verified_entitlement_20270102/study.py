from pathlib import Path
import hashlib,json
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_threshold_2020_verified_entitlement_20270102';O.mkdir(exist_ok=True);P=R/'dot_jump_threshold_2020_time_extension_20270102';s=(P/'generated.py').read_text(encoding='utf8').replace("OUT=ROOT/'dot_jump_threshold_2020_time_extension_20270102'","OUT=ROOT/'dot_jump_threshold_2020_verified_entitlement_20270102'")
s=s.replace('listingdates={',"listingdates={('002084','2020-06-05'):(10,'2020-06-05'),")
# Public actual raw reference corroborated by exact issuer differential repurchase adjustment; keep 0.1 actual holder split.
src=R/'dot_weekly_actual_market_20270102/raw/2020-06-05.csv';x=pd.read_csv(src,dtype={'code':str}).query("code=='sz.002084'").iloc[0];assert x.preclose==7.46
old="if c==k:ref[days.get_loc(dd)]=vv";assert s.count(old)==1;s=s.replace(old,old+"\n if c=='002084':ref[days.get_loc('2020-06-05')]=7.46")
old='if c=="600179":ref[days.get_loc("2020-12-07")]=5.09';assert s.count(old)==1;s=s.replace(old,old+"\n    if c=='002084':ref[days.get_loc('2020-06-05')]=7.46")
(O/'issuer_proof.json').write_text(json.dumps(dict(code='002084',issuer_notice='2020-063',record='2020-06-04',ex='2020-06-05',first_trade='2020-06-05',actual_capital_reserve_transfer=.1,virtual_exchange_share_ratio=.096352,cash=0.,verified_preclose=7.46,source='https://disc.static.szse.cn/disc/disk02/finalpage/2020-05-30/43af43a3-ec2a-4529-8097-3126313bb711.PDF',daily_source_sha=hashlib.sha256(src.read_bytes()).hexdigest()),indent=2))
(O/'protocol.json').write_text(json.dumps(dict(purpose='2020 earlier-time jump experiment same threshold clocks. Repair issuer actual listing and actual independently corroborated 7.46 reference for 002084, retain holder share ratio .1 and no cash. Check selection changes and exact settlement. No adjustment to strategy.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'2020_verified_entitlement','exec'),globals())
Q=pd.read_csv(O/'rounds.csv');Z0=pd.read_csv(P/'rounds.csv');a=pd.read_csv(O/'plans.csv');b=pd.read_csv(P/'plans.csv');assert a[['group','capital','start']].equals(b[['group','capital','start']]);changed_plans=a[a.picks!=b.picks][['group','capital','start','picks']];changed_plans.to_csv(O/'changed_plans.csv',index=False)
bad=set(pd.read_csv(O/'invalid_quotes.csv').runid) if (O/'invalid_quotes.csv').stat().st_size>5 else set();Q['valid']=Q.settled&~Q.runid.isin(bad);Q['margin']=np.where(Q.etf_short<=.026,'2.5to2.6','above2.6')
out=[]
for (cap,pr),T in Q[Q.valid].groupby(['capital','pressure']):
 for scope,V in [('original',T[T.group=='original']),('external',T[T.group!='original']),('all',T)]:
  for var in ['band','margin']:
   for side,W in V.groupby(var):
    z=W.groupby('start').ret_mark.mean();out.append(dict(capital=cap,pressure=pr,scope=scope,classify=var,side=side,pairs=len(W),dates=len(z),mean=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,wins=int((z>0).sum()),losses=int((z<0).sum()),dd=W.groupby('start').dd.mean().mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);Q[['group','capital','pressure','start','band','margin','etf_short','valid','ret_mark','dd','corp']].to_csv(O/'date_aggregate.csv',index=False);print('changed picks',len(changed_plans),flush=True);print(S[(S.capital==50000)&(S.scope!='all')].round(5).to_string(index=False),flush=True)

