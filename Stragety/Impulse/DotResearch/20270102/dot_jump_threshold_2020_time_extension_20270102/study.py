from pathlib import Path
import hashlib,json
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_jump_threshold_2020_time_extension_20270102';O.mkdir(exist_ok=True);P=R/'dot_jump_threshold_external_margin_20270102'
s=(P/'generated.py').read_text(encoding='utf8').replace("OUT=ROOT/'dot_jump_threshold_external_margin_20270102'","OUT=ROOT/'dot_jump_threshold_2020_time_extension_20270102'")
a=s.index("native0=pd.read_csv(ROOT/'dot_pulse_capital_replay_20270102");b=s.index('def read(c,f,acts):',a)
s=s[:a]+s[b:]
old="f=ROOT/'v64/data';E=read('510300',f,pd.read_csv(f/'actions.csv',dtype={'code':str}));M=E['log'];groups={};D={};plans=[];need_events=defaultdict(set)"
new="""f=ROOT/'v64/data';E=read('510300',f,pd.read_csv(f/'actions.csv',dtype={'code':str}));M=E['log'];groups={};D={};plans=[];need_events=defaultdict(set)
clock=[];jump={};dip={}
for threshold in [.025,.026]:
 mode='cash';left=0;jump[threshold]=set();dip[threshold]=set()
 for j in range(20,len(days)):
  if days[j].year!=2020:break
  short=float(E['ten_adj'][j]/E['adj'][j-3]-1);long=float(E['ten_adj'][j]/E['adj'][j-10]-1)
  if left>0:left-=1;a='carry'
  elif long<-.04:mode='dip';left=11;a='dip';dip[threshold].add(j)
  elif short>threshold:mode='jump';left=2;a='jump';jump[threshold].add(j)
  else:mode='cash';left=0;a='cash'
  clock.append(dict(date=str(days[j].date()),threshold=threshold,mode=mode,left=left,action=a,etf_short=short,etf_long=long))
pd.DataFrame(clock).to_csv(OUT/'clock_aggregate.csv',index=False)
jday=sorted(jump[.025]|jump[.026]);removed={str(days[j].date()) for j in jump[.025]-jump[.026]};added={str(days[j].date()) for j in jump[.026]-jump[.025]}
print('2020 genuine previous time',len(jday),'removed',sorted(removed),'added',sorted(added),'dip diff',len(dip[.025]^dip[.026]),flush=True)
"""
assert s.count(old)==1;s=s.replace(old,new)
a=s.index("  if g=='original':\\n".replace('\\n','\n')) if "  if g=='original':\n" in s else -1
assert a!=-1;b=s.index("  names=[codes[k] for k in ii]",a);s=s[:a]+s[b:]
s=s.replace('listingdates={',"listingdates={('002911','2021-04-22'):(70,'2021-04-22'),")
(O/'protocol.json').write_text(json.dumps(dict(scope='2020 previously untested threshold time extension, true 241 minute source; start after 20 complete sessions with specified initial cash; both same original dual mode holding clocks, compare 2.5/2.6% only; union actual fresh jump dates, seven historical fixed 972 groups, integer 3/5w normal/half 3day exact reset',warning='2020 is chronologically earlier but stock pools selected with retrospective 2020/future coverage, cannot treat as point-in-time independent stock universe or forward guarantee. No native production targets available; rank same known older10of20 return on actual eligible universe. Do not optimize on this small sample.'),indent=2))
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'actual_2020_jump_threshold_extension','exec'),globals())
Q=pd.read_csv(O/'rounds.csv');bad=set(pd.read_csv(O/'invalid_quotes.csv').runid) if (O/'invalid_quotes.csv').stat().st_size>5 else set();Q['valid']=Q.settled&~Q.runid.isin(bad);Q['margin']=np.where(Q.etf_short<=.026,'2.5to2.6','above2.6')
out=[]
for (cap,pr),T in Q[Q.valid].groupby(['capital','pressure']):
 for scope,V in [('original',T[T.group=='original']),('external',T[T.group!='original']),('all',T)]:
  for var in ['band','margin']:
   for side,W in V.groupby(var):
    z=W.groupby('start').ret_mark.mean();out.append(dict(capital=cap,pressure=pr,scope=scope,classify=var,side=side,pairs=len(W),dates=len(z),mean=z.mean(),trim3=np.sort(z)[:-3].mean() if len(z)>3 else np.nan,wins=int((z>0).sum()),losses=int((z<0).sum()),dd=W.groupby('start').dd.mean().mean()))
S=pd.DataFrame(out);S.to_csv(O/'summary.csv',index=False);Q[['group','capital','pressure','start','band','margin','etf_short','valid','ret_mark','dd','corp']].to_csv(O/'date_aggregate.csv',index=False);print(S[(S.capital==50000)&(S.scope!='all')].round(5).to_string(index=False),flush=True)

