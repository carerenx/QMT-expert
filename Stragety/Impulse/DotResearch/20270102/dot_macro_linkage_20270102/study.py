from pathlib import Path
import sys,json,math,re,hashlib
import numpy as np,pandas as pd
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');SRC=R/'dot_cross_asset_20270102';OUT=R/'dot_macro_linkage_20270102'
s=(SRC/'study.py').read_text(encoding='utf8').split('# Continuous simulated held lots')[0];exec(compile(s,'cross_asset_verified_inputs','exec'),globals());O=OUT;SRC=R/'dot_cross_asset_20270102'
names=['macro_map','squeeze_gate','static30','static30_trend','bond','bond_gold','cash']
weights={};states2=[]
for basket,cs,external in [('A',['510300','511010','518880'],['510500','511260','159934']),('B',['510500','511260','159934'],['510300','511010','518880'])]:
 # Market state excludes the equity ETF to be traded, and uses the other bond and gold ETF.
 E=pd.DataFrame({c:F[c].adj for c in F if c!=cs[0]}).reindex(common).pct_change(20);B=prices[external[1]].adj.reindex(common).pct_change(20);J=prices[external[2]].adj.reindex(common).pct_change(20);D=pd.DataFrame({c:prices[c].adj for c in cs}).reindex(common).pct_change(60)
 for j in range(61,len(common)):
  n=int((E.iloc[j-1]>0).sum());bond=B.iloc[j-1]>0;gold=J.iloc[j-1]>0
  st='squeeze' if n<=2 and not bond else 'equity_selloff' if n<=2 and bond else 'rate_pressure' if n>=4 and not bond else 'risk_on' if n>=4 and bond else 'mixed'
  wt={'squeeze':[0.,0.,.3*gold],'equity_selloff':[0.,.7,.3*gold],'rate_pressure':[.3,0.,.3*gold],'risk_on':[.3,.4,.3*gold],'mixed':[.2,.6*bond,.2*gold]}[st]
  static=np.array([.3,.4,.3]);w=dict(macro_map=np.array(wt),squeeze_gate=np.array([0.,0.,.3*gold]) if st=='squeeze' else static,static30=static,static30_trend=static*(D.iloc[j-1].to_numpy()>0),bond=np.array([0.,1.,0.]),bond_gold=np.array([0.,.7,.3]),cash=np.zeros(3))
  for pol,ww in w.items():weights[basket,j,pol]=ww
  states2.append(dict(basket=basket,date=str(common[j].date()),state=st,equity_positive=n,bond20=B.iloc[j-1],gold20=J.iloc[j-1],eq_weight=wt[0],bond_weight=wt[1],gold_weight=wt[2],cash_weight=1-sum(wt)))
pd.DataFrame(states2).to_csv(O/'macro_states.csv',index=False)
tail=(SRC/'study.py').read_text(encoding='utf8').split('# Continuous simulated held lots')[1];tail=tail[tail.index('rows=[];orders=[];'):]
st=tail.index("names=");en=tail.index("for basket,",st);tail=tail[:st]+chr(10)+tail[en:]
old="""if pol.startswith('dynamic'):w=np.array(maps[st])
       elif pol.startswith('static30'):w=np.array([.3,.4,.3])
       elif pol=='static60':w=np.array([.6,.2,.2])
       elif pol=='static_equal':w=np.ones(3)/3
       else:w=np.array([1.,0.,0.])
       if pol.endswith('trend'):w=w*(RR[j-1]>0)"""
assert old in tail;tail=tail.replace(old,"w=weights[(basket,j,pol)]")
state_map={(x['basket'],x['date']):x['state'] for x in states2};tail=tail.replace('st=state_by[j]','st=state_map[basket,ds]')
tail=tail.replace("['dynamic','dynamic_trend','static30','static30_trend','equity']","['macro_map','squeeze_gate','static30','static30_trend','bond','bond_gold','cash']")
exec(compile(tail,'cash_dividend_lot_engine','exec'),globals())
