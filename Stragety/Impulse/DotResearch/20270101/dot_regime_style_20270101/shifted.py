from pathlib import Path
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_style_20270101")
s=(O/"study.py").read_text(encoding="utf-8-sig").split("B=A.merge(ST")[0]
s=s.replace('O=R/"dot_regime_style_20270101"','O=R/"dot_regime_style_20270101"/"shift5"').replace('sched=np.arange(start,len(days)-10,10)','sched=np.arange(start+5,len(days)-10,10)')
(O/"shift5").mkdir(exist_ok=True)
exec(compile(s,"shifted_frozen_factor_reader","exec"),globals())
