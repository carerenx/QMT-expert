from pathlib import Path
import hashlib,json
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_threshold_point_in_time_st_ref_20270102';O.mkdir(exist_ok=True);P=R/'dot_jump_threshold_verified_margin_20270102';U=R/'dot_full_daily_actual_market_20270102'
S0=np.load(U/'official_daily_safe.npz',allow_pickle=False);ci0={c:k for k,c in enumerate(S0['codes'])};di0={d:k for k,d in enumerate(S0['dates'])};actclose=S0['close'];actref=S0['preclose'];actst=S0['st'];acttrade=S0['trade'];refaudit=[]
s=(P/'generated.py').read_text(encoding='utf8').replace("OUT=ROOT/'dot_jump_threshold_verified_margin_20270102'","OUT=ROOT/'dot_jump_threshold_point_in_time_st_ref_20270102'")
# Add earlier independently timed 2020 events to the 38 date union, use frozen clock rather than new selection.
old="native_dates=sorted(set(orig_picks)|added);jday=[days.get_loc(x) for x in native_dates];assert len(jday)==38"
new="""T0=pd.read_csv(ROOT/'dot_jump_threshold_2020_verified_entitlement_20270102/clock_aggregate.csv');J0={t:set(T0[(T0.threshold==t)&(T0.action=='jump')].date) for t in [.025,.026]}
removed|=J0[.025]-J0[.026];added|=J0[.026]-J0[.025];native_dates=sorted(set(orig_picks)|added|J0[.025]|J0[.026]);jday=[days.get_loc(x) for x in native_dates];assert len(jday)==50
ids=np.array([di0[str(x.date())] for x in days])
"""
assert s.count(old)==1;s=s.replace(old,new)
# For each stock known actual daily traded/ST/ref, preserve original raw minute series and corporate action accounting.
old="R=np.log(close/ref);assert np.isfinite(R).all()"
new="""bad=np.zeros(len(days),bool);eligible_status=np.ones(len(days),bool)
 if c!='510300':
  sym=('sh.' if c.startswith('6') else 'sz.')+c;k=ci0[sym];at=acttrade[ids,k];ast=actst[ids,k];ac=actclose[ids,k];ar=actref[ids,k];loc=v.sum(1)>0
  good=(at==1)&loc&np.isfinite(ar)&(ar>0)&(abs(ac-close)<.0051);bad=(at==1)!=loc;bad|=loc&~good
  oldref=ref.copy();ref[good]=ar[good];eligible_status=(at==1)&(ast==0)&~bad
  refaudit.append(dict(code=c,matched=int(good.sum()),st_active=int(((at==1)&(ast==1)).sum()),status_conflict=int(bad.sum()),reference_changed=int((abs(ref-oldref)>1e-7).sum()),reference_gt_1cent=int((abs(ref-oldref)>.011).sum())))
 R=np.log(close/ref);assert np.isfinite(R).all()
"""
assert s.count(old)==1;s=s.replace(old,new)
old="valid=(pd.Series(amt.sum(axis=1)).rolling(20).median().shift(1).to_numpy()>=1e8)&"
assert s.count(old)==1;s=s.replace(old,"valid=eligible_status&(pd.Series(bad.astype(int)).rolling(20,min_periods=20).sum().shift(1).fillna(1).to_numpy()==0)&(pd.Series(amt.sum(axis=1)).rolling(20).median().shift(1).to_numpy()>=1e8)&")
s=s.replace("D[c]={'tenraw':a['tenraw']}","D[c]={'tenraw':a['tenraw'],'reference':a['ref']}")
# No historical target override on actual corrected source; compare rank differences explicitly later.
a=s.index("  if g=='original':\n");b=s.index("  names=[codes[k] for k in ii]",a);s=s[:a]+s[b:]
old='    assert np.allclose(z[:,30,3],D[c]["tenraw"],rtol=0,atol=1e-9)';assert s.count(old)==1;s=s.replace(old,"    ref=D[c]['reference'].copy()\n"+old)
s=s.replace('ent=before*flow*.8-(extra*.2 if (c,day)==(\'600570\',\'2022-08-18\') else 0.)',"ent=before*flow*.8-(extra*.2 if (c,day)==('600570','2022-08-18') else 0.)+(.08*before if (c,day)==('601601','2021-06-30') else 0.)")
s=s.replace('listingdates={',"listingdates={('002084','2020-06-05'):(10,'2020-06-05'),")
(O/'protocol.json').write_text(json.dumps(dict(scope='50 actual historical jump dates, 7 fixed historical groups 972, same real minute execution and 3/5w/normal-half. Now point-in-time actual non-ST at entry, actual source trade vs minute status match and prior20 clean windows, verified raw close/reference replacement for matched actual sessions. Use true older10-of20 rank and no original override after correction. Frozen original/strict event clock labels, not new time. Compare all original prior plans, record changes and invalid pathways.',caveat='Historical fixed pool still coverage-selected; this repairs actual trading status and reference not survivor selection. Source provider not assumed infallible; mismatched dates excluded, no artificial bars. Actual gross dividend vs exchange price reference distinct.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'pointintime_nonst_and_reference','exec'),globals())
pd.DataFrame(refaudit).to_csv(O/'reference_audit.csv',index=False)
Q=pd.read_csv(O/'rounds.csv');bad=set(pd.read_csv(O/'invalid_quotes.csv').runid) if (O/'invalid_quotes.csv').stat().st_size>5 else set();Q['valid']=Q.settled&~Q.runid.isin(bad);Q['margin']=np.where(Q.etf_short<=.026,'2.5to2.6','above2.6');Q['year_group']=np.where(Q.start.str.startswith('2020'),'2020','2021_26')
out=[]
for (cap,pr),T in Q[Q.valid].groupby(['capital','pressure']):
 for scope,V in [('original',T[T.group=='original']),('external',T[T.group!='original']),('all',T)]:
  for period,X in [('all',V),('2020',V[V.year_group=='2020']),('2021_26',V[V.year_group=='2021_26'])]:
   for side,W in X.groupby('margin'):
    z=W.groupby('start').ret_mark.mean();out.append(dict(capital=cap,pressure=pr,scope=scope,period=period,side=side,pairs=len(W),dates=len(z),mean=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,wins=int((z>0).sum()),losses=int((z<0).sum()),dd=W.groupby('start').dd.mean().mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);Q[['group','capital','pressure','start','band','margin','etf_short','valid','ret_mark','dd','corp']].to_csv(O/'date_aggregate.csv',index=False)
a=pd.read_csv(O/'plans.csv');b=pd.concat([pd.read_csv(P/'plans.csv'),pd.read_csv(R/'dot_jump_threshold_2020_verified_entitlement_20270102/plans.csv')]);K=['group','capital','start'];Z=a.merge(b,on=K,suffixes=('','_old'));assert len(Z)==len(a)==len(b);Z['changed']=Z.picks!=Z.picks_old;Z[K+['picks','picks_old','changed']].to_csv(O/'rank_changes.csv',index=False);print('changed plans',int(Z.changed.sum()),flush=True);print(S[(S.capital==50000)&(S.scope!='all')].round(5).to_string(index=False),flush=True)

