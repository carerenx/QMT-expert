from pathlib import Path
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_transition_20270101")
s=(O/"analyze.py").read_text(encoding="utf-8-sig")
s=s.replace('O=Path(r"C:\\01MyProject\\QMT-expert\\output\\impulse\\dot_regime_transition_20270101")','O=Path(r"C:\\01MyProject\\QMT-expert\\output\\impulse\\dot_regime_transition_20270101")')
# Read root daily files, write subdirectory outputs; retain the verified schedule, analysis and control.
s=s.replace('start=A["first"];','O=O/"maturity";O.mkdir(exist_ok=True)\nstart=A["first"];')
s=s.replace('methods=["repeat","first","flip","confirm","breadth_first","sector_first"]','methods=["repeat","mature4_first","mature4_repeat","confidence5","joint"]')
s=s.replace('if method in ["repeat","first","flip","confirm"]:\n    trigger=x.state!="C" if method=="repeat" else bool(getattr(x,method))','''if method in methods:
    if method=="repeat":trigger=x.state!="C"
    elif method=="mature4_first":trigger=x.state!="C" and x.age==4
    elif method=="mature4_repeat":trigger=x.state!="C" and x.age>=4
    elif method=="confidence5":trigger=x.state!="C" and (x.votes>=5 if x.state=="M" else x.neg_votes>=5)
    else:trigger=x.state!="C" and x.state==x.sector_state''')
s=s.replace('col="state" if method in ["repeat","first","flip","confirm"] else "breadth_state" if method=="breadth_first" else "sector_state"','col="state"')
assert 'mature4_first":trigger' in s and 'O=O/"maturity"' in s
a=s.split("# Compare same state age")[0];b="Gates={}" + s.split("Gates={}",1)[1].split('print(T[T.metric')[0]
exec(compile(a+b,"maturity_same_event_controls","exec"),globals())
# spell duration audit, fully observed nonneutral spells only; end-of-sample censored marked separately
out=[]
for g,W in S.groupby("group"):
 W=W.sort_values("i");runs=(W.state!=W.state.shift()).cumsum()
 for _,z in W.groupby(runs):
  st=z.state.iloc[0]
  if st=="C":continue
  out.append(dict(group=g,state=st,start=z.day.iloc[0],last=z.day.iloc[-1],length=len(z),censored=bool(z.i.iloc[0]==W.i.iloc[0] or z.i.iloc[-1]==W.i.iloc[-1])))
Q=pd.DataFrame(out);Q.to_csv(O/"spells.csv",index=False);Q=Q[~Q.censored].copy();Q["period"]=np.where(Q.start<"2024-01-01","early","late")
rows=[]
for (g,st),W in Q.groupby(["group","state"]):
 for per,T in [("all",W),("early",W[W.period=="early"]),("late",W[W.period=="late"])]:
  rows.append(dict(group=g,state=st,period=per,n=len(T),median=T.length.median(),one=(T.length==1).mean(),atleast4=(T.length>=4).mean(),atleast10=(T.length>=10).mean()))
Z=pd.DataFrame(rows);Z.to_csv(O/"spell_summary.csv",index=False)
print("SPELL AUDIT",Z.groupby(["state","period"]).agg(n=("n","sum"),median=("median","mean"),one=("one","mean"),atleast4=("atleast4","mean"),atleast10=("atleast10","mean")).to_string(),flush=True)
