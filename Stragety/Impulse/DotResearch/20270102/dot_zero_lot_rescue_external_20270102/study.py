from pathlib import Path
import hashlib
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_zero_lot_rescue_external_20270102';O.mkdir(exist_ok=True);p=R/'dot_pulse_variable_seats_20270102'/'study.py';s=p.read_text(encoding='utf-8-sig')
s=s.replace("OUT=ROOT/'dot_pulse_variable_seats_20270102'","OUT=ROOT/'dot_zero_lot_rescue_external_20270102'")
a=s.index('def allocation(s,account,data,names,reserve_fn=None):');b=s.index('# Also allow fewer targets',a)
new='''rescued_runids=set()
active_plan=None
def allocation(s,account,data,names,reserve_fn=None):
    old=original_allocation(s,account,data,names,reserve_fn)
    if active_plan is None or active_plan["variant"]!="zero_rescue" or s["day"]!=active_plan["start"].replace("-","") or s["refill"] or s["opening"] or len(names)!=5:return old
    if any(data[c]["volume"]<=0 or data[c]["outside"] for c in names):return old
    nav=account["cash"];available=nav*s["exposure"]
    assert s["exposure"]==.5
    actual={c:cost(100*ceiling(data[c],1)) for c in names}
    floors={c:math.ceil(actual[c]*102+1e-6)/100 for c in names}
    if not all(old[c]+1e-8<actual[c] for c in names) or sum(floors.values())<=available+1e-8:return old
    from itertools import combinations
    priority=[c for c in active_plan["priority"].split() if c in names]
    assert len(priority)==5
    feasible=[c for c in priority if floors[c]<=nav*.25+1e-8]
    chosen=None
    for k in range(len(feasible),0,-1):
        options=[x for x in combinations(feasible,k) if sum(floors[c] for c in x)<=available+1e-8]
        if options:chosen=options[0];break
    if not chosen:return old
    ans=dict.fromkeys(names,0.);ans.update({c:floors[c] for c in chosen})
    assert sum(ans.values())<=available+1e-6 and max(ans.values())<=nav*.25+1e-6
    rescued_runids.add(active_runid)
    return ans
'''
s=s[:a]+new+s[b:]
old="for variant,ii in [('base',base),('top4',np.array(ordered[:4])),('top3',np.array(ordered[:3]))]:";assert s.count(old)==1;s=s.replace(old,"for variant,ii in [('base',base),('zero_rescue',base)]:")
old="planned_seats=len(names),mean_price=";assert s.count(old)==1;s=s.replace(old,"planned_seats=len(names),priority=' '.join(codes[k] for k in ordered),mean_price=")
s=s.replace("global checkcount,active_runid","global checkcount,active_runid,active_plan").replace("active_runid=runid","active_runid=runid;active_plan=plan")
s=s.replace('checks=checks)\nfor k,plan in enumerate(plans):','checks=checks,rescue_used=runid in rescued_runids)\nfor k,plan in enumerate(plans):')
assert s.count('rescue_used=runid in rescued_runids')==1
(O/'generated.py').write_text(s,encoding='utf8');(O/'source.json').write_text(hashlib.sha256(p.read_bytes()).hexdigest())
exec(compile(s,'frozen_external_single_zero_lot','exec'),globals())

