from pathlib import Path
import json,hashlib,subprocess
import pandas as pd,numpy as np
R=Path.cwd();D=R/'repo/Stragety/Impulse/DotResearch/20270102';P=R/'research/dot_pulse_clock_tick_robustness_20270102';O=R/'research/dot_historical_clock_uncertainty_coverage_20270102';O.mkdir(parents=True,exist_ok=True)
src=subprocess.check_output(['git','-C',str(R/'repo'),'show','42ca5db218f597719afc65279dc0b606bf5720e4:Stragety/Impulse/clock_recovery_core.py']);(O/'clock_recovery_core_source.py').write_bytes(src)
protocol=dict(scope='Independent theoretical empty-account countdown using exact original clock_recovery_core LEFT0..11 and NEXT cash0,jump2,dip11. Actual ETF 10am raw calibrated 1694 dates from324 (1/5/15 separate), 3 missing not fake cash. Compare prior 11/20/40 verified-signal windows and minimum resolved suffix; preserve set of possible countdowns. Alternative ±1-tick possible raw directions propagate uncertainty rather than alter threshold, no future data; source-only clock not native production two-source agreement or actual holding status. Simulate each possible initial countdown and raw direction forward 20 historical days to record first new theoretical signal and whether scheduled holding fits; do not treat many starts resolving to same event as independent trades. Original native account actual first starts and late four frozen source events compare theoretical state, no actual fills/settlement claim. User chose offline history rather than live wait, this tests theoretical time coverage only.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
V=pd.read_csv(P/'actual_clock_tick_daily.csv').set_index('date');cal=sorted(pd.read_csv(R/'data/nav_daily.csv').date.unique());n=len(cal);di={d:i for i,d in enumerate(cal)}
NEXT={'cash':0,'jump':2,'dip':11};ALL=frozenset(range(12));raw=[];tick=[]
for d in cal:
 if d not in V.index:raw.append(set(NEXT));tick.append(set(NEXT));continue
 a=V.loc[d];raw.append({a['mode']})
 # margin signs from exact Decimal previously calculated; epsilon only for displayed tick conversion.
 ds=set()
 for k in [-1,0,1]:
  p=a.dip_margin_ticks+k;q=a.jump_margin_ticks+k;ds.add('dip' if p<0 else 'jump' if q>0 else 'cash')
 tick.append(ds)
def step(prior,dirs):
 after={v-1 for v in prior if v>0}
 if 0 in prior:after.update(NEXT[x] for x in dirs)
 return frozenset(after)
def possible(dirs):
 a=ALL
 for d in dirs:a=step(a,d)
 return a
def min_suffix(dirs):
 # Direct finite-set composition on short observed windows; no unknown assumed cash.
 for k in range(1,len(dirs)+1):
  x=possible(dirs[-k:])
  if len(x)==1:return k,next(iter(x))
 return None,None
rows=[];paths=[];event_counts=[]
for name,dirs in [('actual',raw),('tick1_uncertainty',tick)]:
 a=ALL
 for j,d in enumerate(cal):
  prior=a;a=step(a,dirs[j])
  if j<40:continue
  record=dict(source=name,date=d,full_prior_states=' '.join(map(str,sorted(prior))),full_prior_size=len(prior),current_dirs=' '.join(sorted(dirs[j])))
  for h in [11,20,40]:
   z=possible(dirs[j-h:j]);record['prior'+str(h)+'_size']=len(z);record['prior'+str(h)+'_wait']=next(iter(z)) if len(z)==1 else np.nan
  z,wait=min_suffix(dirs[max(0,j-40):j]);record['minimum_suffix']=z;record['minimum_wait']=wait
  rows.append(record)
  if j+19>=n:continue
  # Forward only for comparison historical first-event labels; initial from prior40 source, no live prediction.
  ini=possible(dirs[j-40:j]);open0={(v,None,None) for v in ini};done=set()
  for k in range(j,j+20):
   new=set()
   for remain,fd,mode in open0:
    if fd is not None:done.add((fd,mode));continue
    if remain>0:new.add((remain-1,None,None));continue
    for direction in dirs[k]:
     if direction=='cash':new.add((0,None,None))
     else:done.add((cal[k],direction))
   open0=new
  if open0:done.add(('none','cash'))
  assert done
  firsts=' '.join(sorted({x[0] for x in done}));modes=' '.join(sorted({x[1] for x in done}));complete=[]
  for x,y in done:
   if x!='none':complete.append(di[x]+NEXT[y]+1<=j+19)
  paths.append(dict(source=name,start=d,initial_states=len(ini),possible_outcomes=len(done),first_dates=firsts,modes=modes,unique=len(done)==1,unique_first_date=next(iter(done))[0] if len(done)==1 else '',unique_mode=next(iter(done))[1] if len(done)==1 else '',all_possible_holds_fit=bool(complete and all(complete) and ('none','cash') not in done),some_possible_holds_fit=bool(complete and any(complete))))
B=pd.DataFrame(rows);B.to_csv(O/'prior_clock_states.csv',index=False);X=pd.DataFrame(paths);X.to_csv(O/'forward20_first_theoretical.csv',index=False)
out=[]
for name,T in B.groupby('source'):
 for period,W in [('all',T),('2020',T[T.date<'2021-01-01']),('native_history',T[(T.date>='2021-01-06')&(T.date<='2026-08-06')]),('late',T[T.date>'2026-08-06'])]:
  if W.empty:continue
  U=X[(X.source==name)&X.start.isin(W.date)];Y=U[U.unique & (U.unique_first_date!='none')]
  out.append(dict(source=name,period=period,dates=len(W),singleton11=int((W.prior11_size==1).sum()),singleton20=int((W.prior20_size==1).sum()),singleton40=int((W.prior40_size==1).sum()),full_prior_single=int((W.full_prior_size==1).sum()),median_minimum_suffix=W.minimum_suffix.median(),forward20_starts=len(U),unique_first_signal=len(Y),distinct_first_signal=Y.unique_first_date.nunique(),all_possible_holds_fit=int(U.all_possible_holds_fit.sum()),unique_no_signal=int((U.unique&(U.unique_first_date=='none')).sum())))
U=pd.DataFrame(out);U.to_csv(O/'summary.csv',index=False)
# Native observed fresh entries versus theoretical empty-account clock following source-only direction.
E=pd.read_csv(D/'dot_lot_residual_paired_episode_20270102/episodes.csv').query("capital==30000 and policy=='har_residual'");f=di['2021-01-06'];end=di['2026-08-06'];theory=[];left=0
for j in range(f,end+1):
 if left:left-=1;continue
 if len(raw[j])!=1:continue
 m=next(iter(raw[j]))
 if m!='cash':theory.append(dict(date=cal[j],mode=m));left=NEXT[m]
Z=pd.DataFrame(theory);J=E[['start','mode']].rename(columns={'start':'date'}).merge(Z,on=['date','mode'],how='outer',indicator=True);J.to_csv(O/'native_vs_theoretical_clock.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(native_fresh=len(E),theoretical_native_window=len(Z),exact_native_match=int((J._merge=='both').sum()),only_native=int((J._merge=='left_only').sum()),only_theoretical=int((J._merge=='right_only').sum()),source_code_sha=hashlib.sha256(src).hexdigest(),rows=len(B),forward_rows=len(X)),indent=2));print(U.to_string(index=False));print((O/'result.json').read_text(),flush=True)

