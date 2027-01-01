from pathlib import Path
import hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_dip_diversified_basket_20270102';O.mkdir(exist_ok=True);p=R/'dot_zero_lot_rescue_external_20270102/generated.py';s=p.read_text(encoding='utf8')
s=s.replace("OUT=ROOT/'dot_zero_lot_rescue_external_20270102'","OUT=ROOT/'dot_dip_diversified_basket_20270102'")
old="D[c]={'tenraw':a['tenraw']}";assert s.count(old)==1;s=s.replace(old,"D[c]={'tenraw':a['tenraw'],'log':a['log']}")
old="""  for capital in [20000,30000]:
   for variant,ii in [('base',base),('zero_rescue',base)]:
    names=[codes[k] for k in ii]"""
new="""  shortlist=list(ordered)+[k for k in order if k not in set(ordered)][:10]
  returns=np.stack([D[codes[k]]['log'][j-60:j] for k in shortlist]);corr=np.corrcoef(returns);assert np.isfinite(corr).all()
  cc={k:i for i,k in enumerate(shortlist)};chosen=[shortlist[0]]
  while len(chosen)<5:
   left=[k for k in shortlist if k not in chosen];pairs=[(max(corr[cc[k],cc[x]] for x in chosen),k) for k in left]
   feasible=[k for val,k in pairs if val<=.65]
   chosen.append(feasible[0] if feasible else min(pairs,key=lambda x:(x[0],shortlist.index(x[1])))[1])
  for capital in [30000,50000]:
   for variant,ii in [('base',base),('diverse',np.array(chosen))]:
    names=[codes[k] for k in ii]
    cv=corr[np.ix_([cc[k] for k in ii],[cc[k] for k in ii])];tri=cv[np.triu_indices(5,1)]"""
assert s.count(old)==1;s=s.replace(old,new)
s=s.replace("mean_price=float(np.mean(z[ii,2]))","mean_price=float(np.mean(z[ii,2])),mean_corr=float(tri.mean()),max_corr=float(tri.max()),mean_vol=float(np.mean(z[ii,1])),changed=5-len(set(ii)&set(base))")
(O/'generated.py').write_text(s,encoding='utf8');(O/'source.json').write_text(hashlib.sha256(p.read_bytes()).hexdigest());exec(compile(s,'frozen_diversity_research','exec'),globals())

