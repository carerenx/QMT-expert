from pathlib import Path
import sys,json,hashlib,tempfile,types,math
import pandas as pd,numpy as np
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_affordability_preserving_risk_20270102';O.mkdir(exist_ok=True);B0=R/'dot_v193_breadth_continuous_20270102';BASE=R/'dot_pulse_capital_replay_20270102'
s=(B0/'study.py').read_text(encoding='utf-8-sig').split("M=load('original',O).market;")[0].replace("O=R/'dot_v193_breadth_continuous_20270102'","O=R/'dot_native_affordability_preserving_risk_20270102'")
exec(compile(s,'base_setup','exec'),globals())
from order_guard import reserve
F=pd.read_csv(R/'dot_horizon_native_risk_forecast_20270102/forecast_daily.csv').set_index(['date','horizon']).to_dict('index');D=pd.read_csv(R/'dot_cffex_spot_index_source_20270102/spot_daily.csv',dtype={'code':str});dates=D[D.code=='sh.000300'].date.tolist();prev=dict(zip(dates[1:],dates[:-1]));BROAD=dict(zip(B.day,B.broad));policy='har_residual';logs=[]
def factor(day,mode):
 if policy=='breadth_residual':return .5 if mode=='dip' and not BROAD[day] else 1.
 if policy=='uniform_residual':return .75
 h=12 if mode=='dip' else 3;z=F.get((prev[day],h));return float(z['har_factor']) if z else 1.
def roll_residual(previous,current,signal):
 orig_roll(previous,current,signal);mode=current['mode']
 if mode in ['dip','jump']:
  if current['remaining']=={'dip':11,'jump':2}[mode]:current['research_factor']=factor(current['day'],mode);current['research_entry_day']=current['day']
  else:current['research_factor']=previous['research_factor'];current['research_entry_day']=previous['research_entry_day']
 else:current['research_factor']=1.
def pin_residual(state,codes,stamp,*,minute,quotes):
 # Compute the full authoritative native budget first, then only scale the surplus over one affordable lot.
 updated,changed=orig_pin(state,codes,stamp,minute=minute,quotes=quotes);fac=state.get('research_factor',1.)
 if not changed or fac==1:return updated,changed
 old=updated['budget'];need={};minimum={};new={}
 for c,b in old.items():
  q=quotes[c];gross=math.floor(min(q['reference']*1.095,q['close']*1.01)*100+1e-8);cost=reserve(state,gross);need[c]=cost if q['volume']>0 else math.inf
  floor=min(b,math.ceil(cost*102+1e-6)/100) if q['volume']>0 and b+1e-8>=cost else 0.;minimum[c]=floor;new[c]=floor+(b-floor)*fac
 assert all(-1e-8<=new[c]<=old[c]+1e-8 for c in old) and sum(new.values())<=sum(old.values())+1e-6
 old_seats=sum(old[c]+1e-8>=need[c] for c in old);new_seats=sum(new[c]+1e-8>=need[c] for c in old);assert old_seats==new_seats
 logs.append(dict(capital=capital,policy=policy,day=state['day'],mode=state['mode'],factor=fac,old_budget=sum(old.values()),new_budget=sum(new.values()),minimum=sum(minimum.values()),old_affordable=old_seats,new_affordable=new_seats))
 updated['budget']=new;updated['initial_budget']=new.copy();return updated,changed
bc.roll_policy=roll_residual;bc.pin_budget=pin_residual;mc.pin_budget=pin_residual
(O/'protocol.json').write_text(json.dumps(dict(rule='original pinned budget B_i computed first using native logic. If an original seat could fund one actual fee-adjusted lot at snapshot, preserve min(B_i, buffered one-lot requirement). Scale only surplus B_i-floor by fixed market risk factor. Never increase any slot above original, no target replacement, no forced affordability of formerly zero slots. Freeze risk factor throughout original dip/jump and refill. Compare HAR prior forecast, actual breadth half narrow, uniform 75; all previous policy inputs frozen.',note='snapshot capacity preservation only, not actual fill guarantee; exposure reduction may be smaller than naive scaling'),indent=2))
M=load('original',O).market;records=[]
for capital,policy in [(50000,'har_residual'),(50000,'breadth_residual'),(50000,'uniform_residual'),(30000,'har_residual'),(30000,'breadth_residual'),(30000,'uniform_residual')]:
 name=f'{capital}_{policy}';out=O/name;out.mkdir(exist_ok=True);n0=len(logs)
 with tempfile.TemporaryDirectory(dir=out) as tmp:
  q=Path(tmp).resolve();assert q.is_relative_to(out.resolve());frames=simulate(q/'account.db',M,'strict','2021-01-06',capital=capital)
 for k,v in frames.items():v.to_csv(out/(k+'.csv'),index=False)
 Q=frames['daily'];N=frames['minutes'];old=pd.read_csv(BASE/str(capital)/'daily.csv');oldm=pd.read_csv(BASE/str(capital)/'minutes.csv');assert Q.day.tolist()==old.day.tolist() and N['mode'].tolist()==oldm['mode'].tolist() and N.left.tolist()==oldm.left.tolist() and N.picks.fillna('').tolist()==oldm.picks.fillna('').tolist()
 rr=Q.nav.pct_change();rr.iloc[0]=Q.nav.iloc[0]/capital-1;bo=old.nav.pct_change();bo.iloc[0]=old.nav.iloc[0]/capital-1
 for per,mask in [('early',Q.day<'2024-01-01'),('recent',Q.day>='2024-01-01'),('all',np.ones(len(Q),bool))]:
  v=np.r_[1,np.cumprod(1+rr[mask])];b=np.r_[1,np.cumprod(1+bo[mask])];z=Q.loc[mask];bb=old.loc[mask];lz=[x for x in logs[n0:] if x['day'] in set(z.day)];records.append(dict(capital=capital,policy=policy,period=per,days=len(z),annual=v[-1]**(252/len(z))-1,base_annual=b[-1]**(252/len(z))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash=(z.cash/z.nav).mean(),base_cash=(bb.cash/bb.nav).mean(),missing=int(z.missing.sum()),base_missing=int(bb.missing.sum()),pins_changed=len(lz),effective_factor=sum(x['new_budget'] for x in lz)/max(1e-9,sum(x['old_budget'] for x in lz)),affordable_preserved=sum(x['old_affordable'] for x in lz),end_nav=float(z.nav.iloc[-1]),base_end_nav=float(bb.nav.iloc[-1])))
 pd.DataFrame(records).to_csv(O/'summary.csv',index=False);pd.DataFrame(logs).to_csv(O/'budget_aggregate.csv',index=False);print(name,'final',Q.nav.iloc[-1],flush=True)
assert hashes=={n:hashlib.sha256((SRC/n).read_bytes()).hexdigest() for n in names};(O/'result.json').write_text(json.dumps(dict(accounts=6,days_per_account=1353,pins_changed=len(logs),affordable_seats_preserved=sum(x['old_affordable'] for x in logs),sources=hashes,method='preserve each originally affordable single lot at actual observed quote, reduce only surplus budget; all source selection clocks unchanged'),indent=2));print(pd.DataFrame(records).query("period=='all'").to_string(index=False),flush=True)

