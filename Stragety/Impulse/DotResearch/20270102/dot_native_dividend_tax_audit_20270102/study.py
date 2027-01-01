from pathlib import Path
from collections import defaultdict
import pandas as pd,numpy as np,json,math,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_dividend_tax_audit_20270102';O.mkdir(exist_ok=True)
A=pd.read_csv(R/'v64/data/actions.csv',dtype={'code':str,'date':str,'payment':str});assert not A.duplicated(['code','date']).any();actions={(x.code,x.date):x for x in A.itertuples()};C=pd.read_csv(R/'v64/data/calendar.csv').date.tolist();ix={d:i for i,d in enumerate(C)}
(O/'protocol.json').write_text(json.dumps(dict(method='independently reconstruct original 2/3/5w actual simulated fill cash and shares from archived corporate actions; verify native historical_core already applies 0.8 times gross dividend; compare original modeled i+5 to net archived payment-field scenario, do not deduct twice; no actual personal tax status assumed; fixed-order compatibility, not adaptive rerun.',tax_rule='China State Tax Administration 2015-101; individual publicly traded shares <=1 month full income at 20%, withholding on transfer; native already conservatively nets 20% of all ordinary stock cash dividend, not a claim of the actual investor status.',official_source='https://www.chinatax.gov.cn/chinatax/n810341/n810755/c1797427/content.html'),indent=2));rows=[];ev=[];daily=[]
for cap in [20000,30000,50000]:
 p=R/'dot_pulse_capital_replay_20270102'/str(cap);Q=pd.read_csv(p/'daily.csv');F=pd.read_csv(p/'fills.csv',dtype={'code':str});f={k:v for k,v in F.groupby('date',sort=False)};pos={};cash=float(cap);acash=float(cap);modeldue={};actualdue={};taxreserve=0.;mincompat=1e9;gaps=0;gaps_tax_only=0;maxerr=0.;gross=0.;nfill=0;taxcurve=[];orgcurve=[]
 for q in Q.itertuples():
  day=q.day;j=ix[day]
  for c,n in list(pos.items()):
   a=actions.get((c,day)); 
   if a is None:continue
   val=float(a.cash)*n;factor=float(a.split);modelpay=C[j+5] if val else day;pay=a.payment if isinstance(a.payment,str) and len(a.payment)==10 else None
   if val:
    gross+=val;modeldue[modelpay]=modeldue.get(modelpay,0.)+.8*val;taxreserve+=.2*val
    if pay is not None:
     pi=np.searchsorted(C,pay);assert pi<len(C) and C[pi]>=day;actualpay=C[pi];actualdue[actualpay]=actualdue.get(actualpay,0.)+.8*val
    else:actualpay=None
   else:actualpay=None
   pos[c]=int(math.floor(n*factor+1e-8));ev.append(dict(capital=cap,code=c,date=day,shares=n,cash_per_share=a.cash,split=factor,gross=val,model_payment=modelpay,archived_payment=actualpay,tax_reserve=.2*val))
  cash+=modeldue.pop(day,0.);acash+=actualdue.pop(day,0.);floor=cash;afloor=acash
  for x in f.get(day,pd.DataFrame()).itertuples():
   pos[x.code]=pos.get(x.code,0)+int(x.qty);assert pos[x.code]>=0
   if not pos[x.code]:pos.pop(x.code)
   cost=x.qty*x.price+x.fee;cash-=cost;acash-=cost;floor=min(floor,cash);afloor=min(afloor,acash);nfill+=1
  err=max(abs(cash-q.cash),abs(sum(modeldue.values())-q.due));maxerr=max(maxerr,err);assert err<1e-5,(cap,day,err,cash,q.cash)
  margin=afloor;taxmargin=floor;mincompat=min(mincompat,margin);gaps+=int(margin< -1e-6);gaps_tax_only+=int(taxmargin< -1e-6);adjusted=q.nav;taxcurve.append(adjusted);orgcurve.append(q.nav);daily.append(dict(capital=cap,date=day,original_nav=q.nav,tax_adjusted_nav=adjusted,without_tax_hypothetical_nav=q.nav+taxreserve,tax_reserve=taxreserve,model_cash_floor=floor,payment_field_cash_floor=afloor,after_tax_floor=margin,tax_only_floor=taxmargin))
 assert nfill==len(F);v=np.r_[cap,taxcurve];b=np.r_[cap,orgcurve];rows.append(dict(capital=cap,days=len(Q),gross_dividends=gross,tax_reserve=taxreserve,model_cash_max_error=maxerr,annual=(v[-1]/cap)**(252/len(Q))-1,base_annual=(b[-1]/cap)**(252/len(Q))-1,dd=(v/np.maximum.accumulate(v)-1).min(),base_dd=(b/np.maximum.accumulate(b)-1).min(),cash_floor_min=mincompat,payment_tax_gap_days=gaps,tax_only_gap_days=gaps_tax_only,adjusted_end=v[-1],base_end=b[-1]))
P=pd.DataFrame(rows);E=pd.DataFrame(ev);P.to_csv(O/'summary.csv',index=False);E.to_csv(O/'held_actions_local.csv',index=False);pd.DataFrame(daily).to_csv(O/'daily_aggregate.csv',index=False);E.groupby(['code','date','split','cash_per_share','archived_payment','model_payment'],dropna=False).agg(account_count=('capital','size'),gross=('gross','sum')).reset_index().to_csv(O/'issuer_events_local.csv',index=False)
(O/'result.json').write_text(json.dumps(dict(accounts=len(P),unique_held_actions=int(E[['code','date']].drop_duplicates().shape[0]),held_dividends=int((E.gross>0).sum()),unknown_payment_events=int((E.archived_payment.isna()&(E.gross>0)).sum()),source_sha=hashlib.sha256((R/'v64/data/actions.csv').read_bytes()).hexdigest(),note='native historical_core uses 0.8 gross stock dividends; no second deduction; archived payment field scenario not issuer verification of every payout'),indent=2));print(P.round(5).to_string(index=False));print(pd.read_csv(O/'issuer_events_local.csv').to_string(index=False),flush=True)

