from pathlib import Path
import importlib.util,pandas as pd,json,hashlib
o=Path(r"C:\01MyProject\QMT-expert\output\impulse\dot_v2_repo_official_daily_20270102")
s=importlib.util.spec_from_file_location("fetch",o/"fetch.py");m=importlib.util.module_from_spec(s);s.loader.exec_module(m);audit=[]
for y in range(2014,2027):
 z,h=m.get("https://www.chinamoney.com.cn",y,o/"raw"/f"repo_{y}_0.json");w,j=m.get("https://www.shibor.sh.cn",y,o/"raw"/f"repo_{y}_2.json");pd.testing.assert_frame_equal(z,w);audit.append(dict(year=y,rows=len(z),primary_sha256=h,alias_sha256=j))
pd.DataFrame(audit).to_csv(o/"alias_verified.csv",index=False);p=json.loads((o/"proof.json").read_text());p["alias_exact_years_shibor_host"]=len(audit);p["alternate_org_tls_errors_retained"]=p["alias_errors"];(o/"proof.json").write_text(json.dumps(p,indent=2),encoding="utf8");print(p)
