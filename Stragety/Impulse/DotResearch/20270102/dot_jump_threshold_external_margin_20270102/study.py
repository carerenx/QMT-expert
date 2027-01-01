from pathlib import Path
import hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_threshold_external_margin_20270102';O.mkdir(exist_ok=True);p=R/'dot_jump_stock_participation_20270102/study.py'
s=p.read_text(encoding='utf-8-sig').replace("OUT=ROOT/'dot_jump_stock_participation_20270102'","OUT=ROOT/'dot_jump_threshold_external_margin_20270102'")
a=s.index("r=pd.read_csv(ROOT/'v306/rounds.csv'");b=s.index('def read(c,f,acts):',a)
s=s[:a]+"""native0=pd.read_csv(ROOT/'dot_pulse_capital_replay_20270102/50000/minutes.csv');base=native0[(native0['mode']=='jump')&(native0.left==2)];assert len(base)==37
native1=pd.read_csv(ROOT/'dot_native_fixed_threshold_neighborhood_20270102/50000_jump_strict/minutes.csv');new=native1[(native1['mode']=='jump')&(native1.left==2)]
orig_picks={x.day:x.picks.split() for x in base.itertuples()};new_picks={x.day:x.picks.split() for x in new.itertuples()};diff=pd.read_csv(ROOT/'dot_native_fixed_threshold_neighborhood_20270102/clock_difference.csv');removed=set(diff[(diff.capital==50000)&(diff.policy=='jump_strict')&(diff.kind=='removed')].day);added=set(diff[(diff.capital==50000)&(diff.policy=='jump_strict')&(diff.kind=='new')].day);assert len(removed)==8 and len(added)==1
native_dates=sorted(set(orig_picks)|added);jday=[days.get_loc(x) for x in native_dates];assert len(jday)==38
"""+s[b:]
a=s.index("  S=dict(base=order[:5]");b=s.index(" print('group planned'",a)
s=s[:a]+"""  ds=str(days[j].date());ii=order[:5];short=float(E['ten_adj'][j]/E['adj'][j-3]-1);long=float(E['ten_adj'][j]/E['adj'][j-10]-1);assert short>.025 and long>=-.04
  band='removed' if ds in removed else 'new' if ds in added else 'kept'
  if g=='original':
   act=orig_picks[ds] if ds in orig_picks else new_picks[ds];assert len(act)==5
   if set(act)!=set(codes[k] for k in ii):ii=np.array([codes.index(c) for c in act]);assert np.all(z[ii,0]>0)
  names=[codes[k] for k in ii]
  for capital in [30000,50000]:
   plans.append(dict(group=g,variant='base',rep=-1,scope='core',capital=capital,start=ds,formed=ds,eligible=len(ix),picks=' '.join(names),confirmed=False,band=band,etf_short=short,etf_long=long,morning_rel=float(z[ii,4].mean()),recent_rel=float(z[ii,3].mean()),old_return=float(z[ii,2].mean())))
  for c in names:need_events[c].add(j)
"""+s[b:]
s=s.replace("{group}/{variant}/{rep}/","{int(capital)}/{group}/{variant}/{rep}/")
old='    variant=plan["variant"];group=plan["group"]';assert s.count(old)==1;s=s.replace(old,'    capital=float(plan["capital"])\\n    variant=plan["variant"];group=plan["group"]'.replace('\\n','\n'))
s=s.replace('50000.','capital').replace('/50000','/capital').replace('replay_20270102/capital/minutes.csv','replay_20270102/50000/minutes.csv').replace('neighborhood_20270102/capital_jump_strict/','neighborhood_20270102/50000_jump_strict/')
# Confirm initial equity becomes actual account capital, not a different constant.
assert 'old=dict(cash=capital' in s and 'curve=[capital]' in s and 'ret_mark=arr[-1]/capital' in s
s=s.replace('listingdates={',"listingdates={('603179','2022-04-26'):(30,'2022-04-27'),('600850','2026-06-26'):(20,'2026-06-26'),('000625','2021-07-01'):(40,'2021-07-01'),")
s=s.replace('ent=before*flow',"ent=before*flow*.8-(extra*.2 if (c,day)==('600570','2022-08-18') else 0.);assert ent>=-1e-8")
(O/'protocol.json').write_text(json.dumps(dict(scope='all 37 original continuous fresh jump dates plus one new date from +0.1pp exploratory stricter threshold, seven fixed historical pools 972, 3/5w, true minute normal/half liquidity reset paths, same baseline old10-of20 momentum and 3day hold; actual native original target for original pool',classification='removed/new/kept from exact native continuous clock; record actual 10am short return; not all removed necessarily short <=2.6 because scheduling feedback. Compare low margin 2.5-2.6 separately; this is conditional retrospective analysis, same dates, external groups not fresh time.',tax='conservative 20% ordinary cash, confirmed 600570 bonus tax, verified listing dates. No transport, no actual trading.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');(O/'source.json').write_text(hashlib.sha256(p.read_bytes()).hexdigest());exec(compile(s,'jump_threshold_external_margin','exec'),globals())
Q=pd.read_csv(O/'rounds.csv');bad=set(pd.read_csv(O/'invalid_quotes.csv').runid) if (O/'invalid_quotes.csv').stat().st_size>5 else set();Q['valid']=Q.settled&~Q.runid.isin(bad);Q['margin']=np.where(Q.etf_short<=.026,'2.5to2.6','above2.6');out=[]
for (cap,pr),Z in Q[Q.valid].groupby(['capital','pressure']):
 for scope,V in [('original',Z[Z.group=='original']),('external',Z[Z.group!='original']),('all',Z)]:
  for var in ['band','margin']:
   for side,W in V.groupby(var):
    z=W.groupby('start').ret_mark.mean();o=dict(capital=cap,pressure=pr,scope=scope,classify=var,side=side,pairs=len(W),dates=len(z),mean=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,wins=int((z>0).sum()),losses=int((z<0).sum()),dd=W.groupby('start').dd.mean().mean())
    out.append(o)
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);Q[['group','capital','pressure','start','band','margin','etf_short','valid','ret_mark','dd','corp']].to_csv(O/'date_aggregate.csv',index=False);print(S[(S.capital==50000)&(S.scope!='all')].round(5).to_string(index=False),flush=True)

