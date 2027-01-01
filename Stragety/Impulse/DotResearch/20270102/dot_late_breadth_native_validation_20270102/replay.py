from pathlib import Path
import hashlib,pandas as pd,numpy as np,json,shutil
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_late_breadth_native_validation_20270102';D=R/'dot_ths_external_late_replay_20270102';p=D/'replay.py';s=p.read_text(encoding='utf8');shutil.copyfile(O/'result.json',O/'breadth_result.json');assert pd.read_csv(O/'breadth_audit.csv').broad.all()
s=s.replace("O=R/'dot_ths_external_late_replay_20270102'","O=R/'dot_late_breadth_native_validation_20270102';DATA=R/'dot_ths_external_late_replay_20270102'")
s=s.replace("(O/'protocol.json').read_text()","(DATA/'protocol.json').read_text()").replace("(O/'source_result.json').read_text()","(DATA/'source_result.json').read_text()").replace("(O/'source_manifest.json').read_text()","(DATA/'source_manifest.json').read_text()").replace("p=O/'raw'/(c+'.json')","p=DATA/'raw'/(c+'.json')")
a=s.index('def rescue(s,account,data,names,reserve_fn=None):');b=s.index('results=[];',a)
new="""def reduced(s,account,data,names,reserve_fn=None):
 fac=.5 if variant=='uniform_half' else .75
 if s['refill']:
  assets={c:account['pos'].get(c,0)*data[c]['close'] for c in s['targets']};nav=account['cash']+math.fsum(assets.values());gaps={c:max(0.,nav*fac/5-assets[c]) for c in names};total=math.fsum(gaps.values());return {c:v*(min(1.,account['cash']/total) if total else 0.) for c,v in gaps.items()}
 return original(dict(s,exposure=s['exposure']*fac),account,data,names,reserve_fn)
"""
s=s[:a]+new+s[b:];s=s.replace("for capital in [20000,30000,50000]:","for capital in [30000,50000]:");s=s.replace("for variant,policies in [('base',st.PLAN),('zero_rescue',[st.PLAN[0],st.PLAN[-1]])]:","for variant,policies in [('uniform_half',[st.PLAN[0],st.PLAN[-1]]),('uniform_75',[st.PLAN[0],st.PLAN[-1]])]:");s=s.replace("st.allocation=original if variant=='base' else rescue","st.allocation=reduced")
a=s.index("     if variant=='base':");b=s.index("     results.append",a);s=s[:a]+s[b:]
(O/'replay_generated.py').write_text(s,encoding='utf8');exec(compile(s,'frozen_uniform_risk_control_new_broad_event','exec'),globals())
F=pd.read_csv(O/'paths_summary.csv');B=pd.read_csv(DATA/'paths_summary.csv');B=B[(B.variant=='base')&B.cash.isin([30000,50000])&B.scenario.isin(['base','joint'])];Q=F.merge(B[['group','cash','scenario','pct','dd','first']],on=['group','cash','scenario'],suffixes=('_reduced','_base'),validate='many_to_one');Q['delta_pct']=Q.pct_reduced-Q.pct_base;Q['dd_delta']=Q.dd_reduced-Q.dd_base;Q.to_csv(O/'paired_results.csv',index=False);S=Q[Q.valid].groupby(['cash','scenario','variant']).agg(groups=('group','size'),base=('pct_base','mean'),reduced=('pct_reduced','mean'),delta=('delta_pct','mean'),dd_delta=('dd_delta','mean'),wins=('delta_pct',lambda x:(x>0).sum()),losses=('delta_pct',lambda x:(x<0).sum())).reset_index();S.to_csv(O/'paired_summary.csv',index=False);print(S.round(4).to_string(index=False),flush=True)

