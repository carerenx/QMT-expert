from pathlib import Path
import pandas as pd,numpy as np,json,hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_cffex_skew_pulse_20270102';O.mkdir(exist_ok=True);U=R/'dot_cffex_skew_term_20270102';F=pd.read_csv(U/'pulse_features.csv');assert len(F)==76
d=pd.DatetimeIndex(pd.to_datetime(np.load(R/'dot_all_monthly_universe_20270102'/'raw_daily.npz')['dates']));F['prior']=F.date;F['date']=[str(d[d.get_loc(pd.Timestamp(x))+1].date()) for x in F.prior]
masks={'put_skew_positive':(F.settle_skew30.notna(),F.settle_skew30>0),'front_inversion':(F.settle_inversion.notna(),F.settle_inversion>0),'both_stress':(F.settle_skew30.notna()&F.settle_inversion.notna(),(F.settle_skew30>0)&(F.settle_inversion>0)),'actual_close_skew':(F.close_skew30.notna(),F.close_skew30>0),'actual_close_inversion':(F.close_inversion.notna(),F.close_inversion>0)}
for n,(v,q) in masks.items():F[n]=q&v;F[n+'_valid']=v
F.to_csv(O/'features.csv',index=False)
s=(R/'dot_cffex_pulse_state_20270102'/'study.py').read_text(encoding='utf-8-sig').split('out=[];T=[]')[1].split('pairs=F[')[0]
exec(compile('out=[];T=[]'+s,'frozen_event_evaluation','exec'),globals())
(O/'result.json').write_text(json.dumps(dict(dates=len(F),paths=sum(len(x) for x in T),coverage={k:int(v[0].sum()) for k,v in masks.items()},source_sha=hashlib.sha256((U/'pulse_features.csv').read_bytes()).hexdigest(),method='settlement and actual traded close risk skew/term inversion, same eligible dates and matched risk'),indent=2))
print(S.query("sample=='native_stage' and capital==50000 and period=='all' and kept==True")[['mode','policy','dates','selected','full','selected_net','same_risk_delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'))
print(S.query("sample!='native_stage' and period=='all' and group=='external' and kept==True")[['sample','mode','policy','dates','selected','same_risk_delta','trim3']].to_string(index=False,float_format=lambda x:f'{x:.4f}'),flush=True)

