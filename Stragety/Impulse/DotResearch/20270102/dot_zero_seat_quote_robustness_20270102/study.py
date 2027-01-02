from pathlib import Path
from decimal import Decimal,ROUND_FLOOR,ROUND_CEILING
import pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_zero_seat_quote_robustness_20270102';O.mkdir(exist_ok=True);D=Path(r'C:\01MyProject\QMT-expert-dot-research-20270101\Stragety\Impulse\DotResearch\20270102')
P=D/'dot_pulse_capital_minimum_viability_20270102';Q=pd.read_csv(P/'lot_cost_local.csv',dtype={'code':str});assert len(Q)==400
pr=dict(scope='Verify zero-initial-lot signal defined using conservative actual completed 10am quote-limit/fee. Reproduce 80 date-pools independently in exact fen, compare plus/minus one/two stock quote ticks and plausible 1% reduced quote sensitivity WITHOUT interpreting as executable price; 61 actual original historical reset events, three capitals, matching actual first seat count. No choosing sensitivity after return; no new trading rule. Distinguish conservative threshold from actual inability to fill, entire-round returns and later first trade.')
(O/'protocol.json').write_text(json.dumps(pr,indent=2))
def cents(x):return Decimal(str(round(float(x),2)))
def cost(p,r):
 lim=min(p*Decimal('1.01'),r*Decimal('1.095')).quantize(Decimal('.01'),rounding=ROUND_FLOOR)
 g=lim*100;return (g+max(Decimal(5),g*Decimal('.0003'))+g*Decimal('.00252')).quantize(Decimal('.01'),rounding=ROUND_CEILING)
rows=[]
for k,W in Q.groupby(['date','mode','cohort']):
 fac=Decimal('.5') if k[1]=='dip' else Decimal(1)
 for c in [20000,30000,50000]:
  bud=Decimal(c)*fac/5
  vals={}
  for nm,dp in [('base',0),('minus2',-2),('minus1',-1),('plus1',1),('plus2',2)]:
   v=[cost(cents(x.price)+Decimal(dp)/100,cents(x.reference)) for x in W.itertuples()]
   vals[nm]=sum(x<=bud for x in v)
   if nm=='base':margin=float(min(v)*5/fac-Decimal(c))
  # 1% quote repricing diagnostic, still not executable actual price.
  v=[cost((cents(x.price)*Decimal('.99')).quantize(Decimal('.01'),rounding=ROUND_FLOOR),cents(x.reference)) for x in W.itertuples()]
  vals['repriced_minus1pct']=sum(x<=bud for x in v)
  rows.append(dict(date=k[0],mode=k[1],cohort=k[2],capital=c,budget=float(bud),min_capital_margin=margin,**vals,zero_stable_ticks=vals['minus2']==vals['plus2']==0,zero_unstable=(vals['minus2']==0)!=(vals['plus2']==0)))
A=pd.DataFrame(rows);A.to_csv(O/'quote_thresholds.csv',index=False)
E=pd.read_csv(P/'event_thresholds.csv').query("policy=='base'")
for cap in [20000,30000,50000]:
 z=A[A.capital==cap].merge(E,on=['date','mode','cohort'],validate='one_to_one');print(cap,'base seat diff',int((z.base!=z[f'seats_{cap}']).sum()),'zero disagree',int(((z.base==0)!=(z[f'seats_{cap}']==0)).sum()))
# Original actual true5m reset results, 3w and5w full 61, added targeted 2w zero events.
B=[]
for n in ['dot_2020_original_true_5m_pulse_calibration_20270102','dot_native_old_true_5m_calibration_20270102','dot_native_late_true_5m_rounds_20270102']:B.append(pd.read_csv(R/n/'summary.csv'))
B=pd.concat(B);assert len(B)==244 and not B.duplicated(['date','mode','capital','scenario']).any()
U=pd.read_csv(R/'dot_dynamic_constituent_2w_affordability_fallback_20270102/local_all_paths.csv').query("capital==20000 and component!='dynamic_local'")
V=pd.read_csv(R/'dot_zero_seat_etf_all_events_20270102/nov19_summary.csv').query("capital==20000")
B=pd.concat([B,U,V]);A=A.drop(columns='cohort').merge(B[['date','mode','capital','scenario','firstseats','ret','orders','confirmed']],on=['date','mode','capital'],how='inner',validate='one_to_many');A['seat_error']=A.firstseats-A.base;A['zero_forecast']=A.base==0;A['zero_actual']=A.firstseats==0;A['later_trade_after_zero']=A.zero_actual&(A.orders>0)
A.to_csv(O/'actual_seat_comparison.csv',index=False)
S=[]
for k,W in A.groupby(['capital','scenario']):
 S.append(dict(capital=k[0],scenario=k[1],dates=len(W),same_seats=int((W.seat_error==0).sum()),underforecast=int((W.seat_error>0).sum()),overforecast=int((W.seat_error<0).sum()),zero_forecast=int(W.zero_forecast.sum()),actual_zero=int(W.zero_actual.sum()),forecast_zero_actual_nonzero=int((W.zero_forecast&~W.zero_actual).sum()),forecast_nonzero_actual_zero=int((~W.zero_forecast&W.zero_actual).sum()),later_trade_after_zero=int(W.later_trade_after_zero.sum()),zero_tick_unstable=int(W.zero_unstable.sum()),zero_pct_reprice=int((W.zero_forecast&(W.repriced_minus1pct>0)).sum())))
S=pd.DataFrame(S);S.to_csv(O/'summary.csv',index=False)
print(S.to_string(index=False));print(A[A.zero_forecast & (A.scenario=='joint')][['date','capital','base','min_capital_margin','minus2','plus2','repriced_minus1pct','firstseats','ret','orders','confirmed']].to_string(index=False))
(O/'result.json').write_text(json.dumps(dict(quote_groups=len(Q)//5,capital_scenarios=len(A),verified_original_3_5w_paths=244,extra_2w_paths=12),indent=2))
