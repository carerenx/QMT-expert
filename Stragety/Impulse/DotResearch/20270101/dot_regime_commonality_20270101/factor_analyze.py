from pathlib import Path
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_commonality_20270101")
s=(O/"analyze.py").read_text(encoding="utf-8-sig")
for name in ["equal_factor","group_sync"]:
 t=s.replace('O=Path(r"C:\\01MyProject\\QMT-expert\\output\\impulse\\dot_regime_commonality_20270101")','O=Path(r"C:\\01MyProject\\QMT-expert\\output\\impulse\\dot_regime_commonality_20270101")/'+repr(name))
 assert t!=s
 exec(compile(t,"frozen_analysis_"+name,"exec"),{})
