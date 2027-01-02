from pathlib import Path
import hashlib,json
R=Path(r'C:\01MyProject\QMT-expert\output\impulse');O=R/'dot_native_old_5m_breadth_budget_20270102';O.mkdir(exist_ok=True);P=R/'dot_native_old_true_5m_calibration_20270102/study.py'
s=P.read_text(encoding='utf8').replace("O=R/'dot_native_old_true_5m_calibration_20270102'","O=R/'dot_native_old_5m_breadth_budget_20270102'")
s=s.replace("P0=pd.DataFrame(plans);P0.to_csv","P0=pd.DataFrame(plans);P0=P0[P0['mode']=='dip'].copy();assert len(P0)==19;P0.to_csv")
old="p=R/'dot_native_late_true_5m_rounds_20270102/study.py';s=p.read_text"
assert s.count(old)==1;s=s.replace(old,"p=R/'dot_native_late_5m_breadth_budget_20270102/generated.py';s=p.read_text")
old="orders=[];daily=[];results=[];issues=[];checks=[]"
new="""orders=[];daily=[];results=[];issues=[];checks=[]
B=pd.read_csv(R/'dot_full_daily_actual_market_20270102/daily_breadth_aggregate.csv');B=B[B.excluded_group==-1].reset_index(drop=True);bd={d:j for j,d in enumerate(B.date)};breadth={d:float(B.iloc[bd[d]-1].b5) for d in P0.date};policy='base'
pd.DataFrame([dict(date=d,prior_b5=b,broad=b<=.2) for d,b in breadth.items()]).to_csv(O/'breadth_prior.csv',index=False)
"""
assert s.count(old)==1;s=s.replace(old,new)
s=s.replace("for lab in ['normal','joint']:results.append(run(e,cap,lab))","for lab in ['normal','joint']:\n   for policy in ['base','half_narrow','all_half','residual_narrow','all_residual_half']:results.append(run(e,cap,lab))")
# Replace summary analysis after same executor has fully verified all old paths.
a=s.index("old=pd.read_csv(R/'v314/paths.csv'")
s=s[:a]+"""D0=pd.DataFrame(results);K=['date','mode','capital','scenario'];A0=D0[D0.policy=='base'].set_index(K);ref=pd.read_csv(R/'dot_native_old_true_5m_calibration_20270102/summary.csv');ref=ref[ref['mode']=='dip'].set_index(K);assert A0.index.equals(ref.index) and max(abs(A0.ret-ref.ret))<1e-10
out=[]
for po in ['half_narrow','all_half','residual_narrow','all_residual_half']:
 T=D0[D0.policy==po].set_index(K);assert A0.index.equals(T.index);Q=pd.DataFrame(dict(base=A0.ret,candidate=T.ret,delta=T.ret-A0.ret,base_dd=A0.marked_dd,candidate_dd=T.marked_dd,first_seats=T.firstseats,base_first=A0.firstseats,valid=A0.settled&T.settled)).reset_index();Q['policy']=po;Q['prior_b5']=Q.date.map(breadth);Q['broad']=Q.prior_b5<=.2;out.append(Q)
Z=pd.concat(out);Z.to_csv(O/'paired.csv',index=False)
rows=[]
for (cap,sc,po),V in Z[Z.valid].groupby(['capital','scenario','policy']):
 for label,W in [('all',V),('broad',V[V.broad]),('narrow',V[~V.broad])]:
  if W.empty:continue
  x=W.delta.to_numpy();rows.append(dict(capital=cap,scenario=sc,policy=po,scope=label,dates=len(W),base=W.base.mean(),candidate=W.candidate.mean(),delta=x.mean(),trim3=np.sort(x)[:-3].mean() if len(x)>3 else np.nan,dd_delta=(W.candidate_dd-W.base_dd).mean(),mean_seats=W.first_seats.mean(),base_seats=W.base_first.mean(),wins=int((x>0).sum()),losses=int((x<0).sum())))
S=pd.DataFrame(rows);S.to_csv(O/'paired_summary.csv',index=False);(O/'result.json').write_text(json.dumps(dict(paths=len(D0),settled=int(D0.settled.sum()),fills=len(orders),issues=len(issues),actual_stock_codes=len(C),source_sha=hashlib.sha256((U/'official_daily_safe.npz').read_bytes()).hexdigest()),indent=2));print(S[(S.capital==50000)&(S.scope.isin(['all','narrow']))].round(5).to_string(index=False),flush=True)
"""
(O/'generated.py').write_text(s,encoding='utf8');exec(compile(s,'old_5m_same_budget_calibration','exec'),globals())
(O/'protocol.json').write_text(json.dumps(dict(scope='same 19 old qualified native acute dips, 3/5w, normal/joint, actual 1m aggregated 5m executor calibrated report235; same original seats and clocks. Compare full, prior5 breadth narrow half, uniform half, narrow one-lot floor surplus half, uniform residual half. All 5m account differences are actual historical simulation; original 1m exact separate evidence.',note='point-in-time real breadth from report216. Candidate mechanism previously researched from same historical sample, this is calibration not new-time. Need compare two new 5m narrow Oct9/27 independently.'),indent=2))

