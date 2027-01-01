from pathlib import Path
O=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_regime_industry_20270101")
s=(O/"study.py").read_text(encoding="utf-8-sig").split("P=pd.DataFrame(paths)")[0]
needle='sector_m_industry=sector_m["peer"],sector_r_industry=sector_r["peer"]'
assert s.count(needle)==1
s=s.replace(needle,needle+',raw_m_peer=raw_m["peer"],raw_r_peer=raw_r["peer"],neutral_m_peer=neut_m["peer"],neutral_r_peer=neut_r["peer"]')
exec(compile(s,"exact_frozen_portfolio_reconstruction","exec"),globals())
Q=pd.DataFrame(diagnostic)
old=pd.read_csv(O/"diagnostic.csv")
assert len(Q)==len(old)
for col in old:
 if pd.api.types.is_numeric_dtype(old[col]):assert np.allclose(Q[col],old[col],equal_nan=True,rtol=1e-10,atol=1e-12),col
 else:assert Q[col].equals(old[col]),col
Q.to_csv(O/"decomp_diagnostic.csv",index=False)
pd.DataFrame({"code":codes,"group":groups,"industry":ind}).to_csv(O/"industry_members.csv",index=False)
print("Exact reconstruction matches",len(Q),len(old.columns),"all previous fields",flush=True)
