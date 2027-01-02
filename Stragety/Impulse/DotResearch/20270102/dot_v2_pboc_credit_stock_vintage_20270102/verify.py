from pathlib import Path
import pandas as pd,hashlib,json
o=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_v2_pboc_credit_stock_vintage_20270102")
a=pd.read_csv(o/"monthly_vintages.csv").set_index("month");b=pd.read_csv(o/"monthly_vintages_v3.csv").set_index("month");d=pd.read_csv(o/"source_candidates_v3.csv")
cols=["tsf_stock","tsf_yoy","loan_stock","loan_yoy","gov_stock","gov_yoy","corp_stock","corp_yoy"];assert len(b)==84 and not b[cols].isna().any().any();assert b.index.tolist()==pd.period_range("2019-12","2026-11",freq="M").astype(str).tolist()
for c in cols:
 j=a[[c]].join(b[[c]],lsuffix="_old",rsuffix="_new");mask=j[c+"_old"].notna();assert (j.loc[mask,c+"_old"]==j.loc[mask,c+"_new"]).all()
for row in d.itertuples():assert hashlib.sha256((o/"raw"/row.raw_file).read_bytes()).hexdigest()==row.sha256
proof=dict(months=len(b),pages=len(d),full_structural_months=int(b[cols].notna().all(axis=1).sum()),old_82_all_existing_values_exact=True,source_class=b.source_class.value_counts().to_dict(),multi_page_months=int((b.verified_mirrors>1).sum()),vintage_sha=hashlib.sha256((o/"monthly_vintages_v3.csv").read_bytes()).hexdigest(),explicit_rejection={"url":"https://www.bjsjs.gov.cn/ztzl/sjsxy/xyyj/202610/t20261015_765223.shtml","reason":"article internally contradicts corporate balance 36.71/9.7 and 36.62/9.3; contemporaneous full PBOC reproduction Shanghai and China News agree 36.62/9.3"})
(o/"proof.json").write_text(json.dumps(proof,indent=2),encoding="utf8");print(proof)
