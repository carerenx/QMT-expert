from pathlib import Path
import hashlib,pandas as pd,numpy as np,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dip_diverse_late_20270102';p=R/'dot_ths_external_late_replay_20270102/replay.py';s=p.read_text(encoding='utf8')
s=s.replace("O=R/'dot_ths_external_late_replay_20270102'","O=R/'dot_dip_diverse_late_20270102'")
s=s.replace("freeze=RANK/'frozen_ranked_targets_local.json'","freeze=O/'frozen_targets_local.json'")
s=s.replace("base0=pd.read_csv(R/'dot_ths_v312_late_round_20270102/v314_summary.csv').set_index(['cash','scenario'])","base0=pd.read_csv(R/'dot_ths_external_late_replay_20270102/paths_summary.csv');base0=base0[base0.variant=='base'].set_index(['group','cash','scenario'])")
old="fn=fn.replace('desk.days.index(\"20260728\")','desk.days.index(\"20261231\")')";assert s.count(old)==1;s=s.replace(old,old+";assert fn.count('ranked[0] == mode and ranked[1][:5] == names')==1;fn=fn.replace('ranked[0] == mode and ranked[1][:5] == names','ranked[0] == mode and ranked[1][:5] == frozen_base_names and names == frozen_diverse_names')")
s=s.replace("group=g['group'];names=g['ranked_targets'];","group=g['group'];names=g['diverse'];base_names=g['base'];scope['frozen_base_names']=base_names;scope['frozen_diverse_names']=names;")
s=s.replace("p=p if p.exists() else R/'dot_ths_native_late_minute_20270102/raw'/(c+'.json')","old=R/'dot_ths_external_late_replay_20270102/raw'/(c+'.json');p=p if p.exists() else old if old.exists() else R/'dot_ths_native_late_minute_20270102/raw'/(c+'.json')")
s=s.replace("rk[1][:5]==names and len(rk[1])","rk[1][:5]==base_names and len(rk[1])")
s=s.replace("for capital in [20000,30000,50000]:","for capital in [30000,50000]:")
s=s.replace("for variant,policies in [('base',st.PLAN),('zero_rescue',[st.PLAN[0],st.PLAN[-1]])]:","for variant,policies in [('diverse',st.PLAN)]:")
s=s.replace("st.allocation=original if variant=='base' else rescue","st.allocation=original")
a=s.index("     if variant=='base':");b=s.index("     results.append",a)
s=s[:a]+"""     if set(names)==set(base_names):
      q=base0.loc[(group,capital,policy.name)];assert abs(r['net']-q.net)<1e-5 and abs(r['fees']-q.fees)<1e-5 and abs(r['dd']-q.dd)<1e-6 and r['orders']==q.orders
"""+s[b:]
(O/'replay_generated.py').write_text(s,encoding='utf8');exec(compile(s,'frozen_diversity_exact_executor','exec'),globals())
F=pd.read_csv(O/'paths_summary.csv');B=pd.read_csv(R/'dot_ths_external_late_replay_20270102/paths_summary.csv');B=B[(B.variant=='base')&B.cash.isin([30000,50000])];Q=B.merge(F,on=['group','cash','scenario'],validate='one_to_one',suffixes=('_base','_diverse'));Q['delta_pct']=Q.pct_diverse-Q.pct_base;Q['dd_delta']=Q.dd_diverse-Q.dd_base;Q['valid_pair']=Q.valid_base&Q.valid_diverse;V=pd.read_csv(O/'rank_aggregate.csv');Q=Q.merge(V,on='group',validate='many_to_one');Q.to_csv(O/'paired_results.csv',index=False);X=Q[Q.valid_pair].groupby(['cash','scenario']).agg(groups=('group','size'),changed=('changed',lambda x:(x>0).sum()),base=('pct_base','mean'),diverse=('pct_diverse','mean'),delta=('delta_pct','mean'),dd_delta=('dd_delta','mean'),wins=('delta_pct',lambda x:(x>1e-10).sum()),losses=('delta_pct',lambda x:(x< -1e-10).sum())).reset_index();X.to_csv(O/'paired_summary.csv',index=False);print(Q[(Q.scenario.isin(['base','joint']))][['group','cash','scenario','changed','pct_base','pct_diverse','delta_pct','dd_delta']].round(4).to_string(index=False));print(X[X.scenario.isin(['base','joint'])].round(4).to_string(index=False),flush=True)

