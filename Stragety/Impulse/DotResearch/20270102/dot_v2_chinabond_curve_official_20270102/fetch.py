"""Study489: official CCDC public end-of-day gov/bank/corporate yield curve source."""
from pathlib import Path
import argparse,hashlib,io,json,time,urllib.request,urllib.parse
import pandas as pd
BASE="https://yield.chinabond.com.cn/cbweb-pbc-web/pbc/historyQuery"
NAMES={"\u4e2d\u503a\u56fd\u503a\u6536\u76ca\u7387\u66f2\u7ebf":"gov","\u4e2d\u503a\u5546\u4e1a\u94f6\u884c\u666e\u901a\u503a\u6536\u76ca\u7387\u66f2\u7ebf(AAA)":"bank_aaa","\u4e2d\u503a\u4e2d\u77ed\u671f\u7968\u636e\u6536\u76ca\u7387\u66f2\u7ebf(AAA)":"corp_aaa"}
COLS=["curve","date","m3","m6","y1","y3","y5","y7","y10","y30"]
def sha(b):return hashlib.sha256(b).hexdigest()
def fetch(o,start,end,tag):
    q=urllib.parse.urlencode(dict(endDate=end,gjqx=0,locale="cn_ZH",qxId="ycqx",startDate=start)); url=BASE+"?"+q
    f=o/"raw"/(tag+".html")
    if f.exists(): b=f.read_bytes()
    else:
        req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0"})
        with urllib.request.urlopen(req,timeout=45) as r:
            assert r.status==200;b=r.read()
        f.write_bytes(b);time.sleep(.6)
    tables=pd.read_html(io.StringIO(b.decode("utf-8")))
    a=tables[1].iloc[1:].copy();a.columns=COLS
    assert set(a.curve)==set(NAMES);a.curve=a.curve.map(NAMES)
    assert a.date.between(start,end).all() and not a[["curve","date"]].duplicated().any()
    for c in COLS[2:]:a[c]=pd.to_numeric(a[c],errors="coerce")
    assert a[COLS[2:-1]].notna().all().all()
    a=a.sort_values(["date","curve"]).reset_index(drop=True)
    assert (a.groupby("date").size()==3).all()
    return a,dict(tag=tag,url=url,start=start,end=end,rows=len(a),sha256=sha(b),missing_30=int(a.y30.isna().sum()),first=a.date.min(),last=a.date.max())
def main():
    p=argparse.ArgumentParser();p.add_argument("--out",required=True,type=Path);o=p.parse_args().out;(o/"raw").mkdir(parents=True,exist_ok=True)
    ds=[];audit=[];checks=[]
    for y in range(2014,2027):
        a,k=fetch(o,f"{y}-01-01",f"{y}-12-31",str(y));ds.append(a);audit.append(k)
        pd.concat(ds).to_csv(o/"curve_partial.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);print(y,len(a),a.date.min(),a.date.max(),flush=True)
        b,j=fetch(o,f"{y}-12-01",f"{y}-12-31",f"{y}_dec");audit.append(j)
        aa=a[a.date>=""+str(y)+"-12-01"].reset_index(drop=True);pd.testing.assert_frame_equal(aa,b);checks.append(dict(year=y,rows=len(b),exact=True));print("overlap exact",y,len(b),flush=True)
    a=pd.concat(ds,ignore_index=True);assert not a[["curve","date"]].duplicated().any()
    a.to_csv(o/"curve_daily.csv",index=False);pd.DataFrame(audit).to_csv(o/"source_audit.csv",index=False);pd.DataFrame(checks).to_csv(o/"overlap_audit.csv",index=False)
    w=a.set_index(["date","curve"])[COLS[2:]].unstack("curve");w.columns=[c+"_"+k for c,k in w.columns];w.to_csv(o/"wide_daily.csv")
    proof=dict(rows=len(a),dates=a.date.nunique(),first=a.date.min(),last=a.date.max(),all_december_overlap_exact=len(checks),source_sha=sha((o/"curve_daily.csv").read_bytes()),known="17:30 Beijing same-day CCDC, not equity-close; usable next equity session",vintage="current official historical, not archived real-time release",license_notice="research only; no raw data or derived product publication, no benchmark use");(o/"proof.json").write_text(json.dumps(proof,indent=2));print(proof,flush=True)
if __name__=="__main__":main()
