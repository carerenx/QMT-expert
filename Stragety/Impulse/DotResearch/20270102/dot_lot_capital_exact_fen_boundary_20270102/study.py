from pathlib import Path
from decimal import Decimal as D,ROUND_FLOOR,ROUND_CEILING,ROUND_HALF_UP
import json,math
import pandas as pd,numpy as np
R=Path.cwd();O=R/'research/dot_lot_capital_exact_fen_boundary_20270102';O.mkdir(parents=True,exist_ok=True);P=R/'repo/Stragety/Impulse/DotResearch/20270102/dot_pulse_capital_minimum_viability_20270102';Q=R/'research/dot_dynamic_constituent_lot_feasibility_20270102'
protocol=dict(scope='Pure deterministic exact-cent implementation diagnostic, no new allocation, prices from 270 original and302 frozen dynamic actual signal-seat quotes. Preserve original price cap 1% observed quote and 9.5% reference, min5/.03% plus .252% friction historical proxy; this is not new current brokerage fee or user funding recommendation. Canonical actual stock price/reference cent rounded half-up (raw discrepancies must within 0.0051); compare prior float calculation and exact Decimal, round required cash conservatively up to one fen, compare aggregate vs separately round fee terms, derive equal per-seat integer cent feasibility for factor .25/.5/1. For 20/30/40/50/60/80/100k check changed ideal seat counts; edge tests at minimum1/3/5 threshold ±1fen use floor of per-seat available from exact total factor, not actual order guarantee. No new production edits, no float threshold repair claim without actual source. Diagnostic reserve factor only, no actual trade outcomes.')
(O/'protocol.json').write_text(json.dumps(protocol,indent=2))
A=pd.read_csv(P/'lot_cost_local.csv',dtype={'code':str});A['group']='original';A=A.rename(columns={'reference':'ref'});B=pd.read_csv(Q/'seat_costs.csv',dtype={'code':str});X=pd.concat([A[['date','mode','group','code','price','ref','limit','one_lot_cost']],B[['date','mode','group','code','price','ref','limit','one_lot_cost']]],ignore_index=True);assert len(X)==1010
cent=D('.01')
def q2(x):return D(str(x)).quantize(cent,rounding=ROUND_HALF_UP)
def ceilfen(x):return int((x*100).to_integral_value(rounding=ROUND_CEILING))
rows=[]
for a in X.itertuples():
 p=q2(a.price);ref=q2(a.ref);assert abs(float(p)-a.price)<.0051 and abs(float(ref)-a.ref)<.0051
 cap=min(p*D('1.01'),ref*D('1.095')).quantize(cent,rounding=ROUND_FLOOR);gross=cap*100;commission=max(D('5'),gross*D('.0003'));friction=gross*D('.00252');total=gross+commission+friction
 rawdecimal=min(D(str(a.price))*D('1.01'),D(str(a.ref))*D('1.095')).quantize(cent,rounding=ROUND_FLOOR)
 fen=ceilfen(total);splitfen=int(gross*100)+ceilfen(commission)+ceilfen(friction)
 oldfen=int(math.ceil(a.one_lot_cost*100-1e-7))
 rows.append(dict(date=a.date,mode=a.mode,group=a.group,code=a.code,price_raw=a.price,ref_raw=a.ref,canonical_price=float(p),canonical_ref=float(ref),old_limit=a.limit,raw_decimal_limit=float(rawdecimal),exact_limit=float(cap),limit_diff_fen=int(round((float(cap)-a.limit)*100)),old_cost=a.one_lot_cost,old_cost_fen=oldfen,exact_cost_fen=fen,separate_fee_fen=splitfen,cost_delta_fen=fen-oldfen,separate_fee_delta=splitfen-fen))
T=pd.DataFrame(rows);T.to_csv(O/'seat_decimal_audit.csv',index=False);out=[];edge=[]
for key,W in T.groupby(['date','mode','group']):
 assert len(W)==5
 for factor in ([D('.5'),D('.25')] if key[1]=='dip' else [D('1')]):
  e=np.sort(W.exact_cost_fen.to_numpy(np.int64));old=np.sort(W.old_cost_fen.to_numpy(np.int64));sep=np.sort(W.separate_fee_fen.to_numpy(np.int64));r=dict(date=key[0],mode=key[1],group=key[2],factor=float(factor))
  def threshold(val):return int((D(int(val))*5/factor).to_integral_value(rounding=ROUND_CEILING))
  for k in [1,3,5]:
   th=threshold(e[k-1]);oth=threshold(old[k-1]);sth=threshold(sep[k-1]);r[f'min{k}_fen']=th;r[f'old_min{k}_fen']=oth;r[f'sep_min{k}_fen']=sth
   # Exact cents available per seat after total factor and even sharing; test boundary.
   for z in (-1,0,1):
    capital=th+z;available=int((D(capital)*factor/5).to_integral_value(rounding=ROUND_FLOOR));n=int((e<=available).sum());expected=n>=k
    if z==-1:assert not expected
    if z>=0:assert expected
    oldavail=(capital/100)*float(factor)/5; oldraw=int((W.old_cost.to_numpy()<=oldavail+1e-9).sum())
    edge.append(dict(date=key[0],mode=key[1],group=key[2],factor=float(factor),seat=k,delta_fen=z,capital_fen=capital,budget_fen=available,exact_seats=n,old_float_seats=oldraw,seats_changed=n!=oldraw))
  for cap in (20000,30000,40000,50000,60000,80000,100000):
   available=int((D(cap*100)*factor/5).to_integral_value(rounding=ROUND_FLOOR));r[f'exact_seats_{cap}']=int((e<=available).sum());r[f'old_seats_{cap}']=int((W.old_cost.to_numpy()<=cap*float(factor)/5+1e-9).sum())
  out.append(r)
U=pd.DataFrame(out);U.to_csv(O/'capital_boundaries.csv',index=False);E=pd.DataFrame(edge);E.to_csv(O/'one_fen_edge_tests.csv',index=False)
summary=[]
for g,W in T.groupby('group'):
 V=U[U.group==g];Z=E[E.group==g]
 summary.append(dict(group=g,seats=len(W),limit_changed=int((W.limit_diff_fen!=0).sum()),cost_changed=int((W.cost_delta_fen!=0).sum()),max_cost_abs_fen=int(W.cost_delta_fen.abs().max()),separate_fee_diff=int((W.separate_fee_delta!=0).sum()),fixed_capital_checks=len(V)*7,fixed_capital_changed=sum(int((V[f'exact_seats_{c}']!=V[f'old_seats_{c}']).sum()) for c in (20000,30000,40000,50000,60000,80000,100000)),edge_checks=len(Z),edge_changed=int(Z.seats_changed.sum())))
pd.DataFrame(summary).to_csv(O/'summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(seats=len(T),threshold_rows=len(U),edge_tests=len(E),fixed_capital_seat_changes=sum(x['fixed_capital_changed'] for x in summary),edge_changes=sum(x['edge_changed'] for x in summary)),indent=2));print(pd.DataFrame(summary).to_string(index=False),flush=True)

E.groupby('delta_fen').agg(checks=('seats_changed','size'),changed=('seats_changed','sum')).reset_index().to_csv(O/'edge_direction.csv',index=False)
