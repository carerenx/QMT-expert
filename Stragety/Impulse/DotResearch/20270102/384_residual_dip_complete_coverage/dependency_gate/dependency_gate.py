"""Dependency audit: stock fills/marks need verified stock bars. ETF minute data
is read only at signal day 10:00; t+3 confirmation uses independent daily
close/reference, never future ETF minute. Keep original matrices immutable."""
from pathlib import Path
import argparse,hashlib,numpy as np,pandas as pd
def main():
 p=argparse.ArgumentParser(description=__doc__);p.add_argument("--out",type=Path,required=True);a=p.parse_args();out=a.out
 m=pd.read_csv(out/"stage2_matrix_manifest.csv");rows=[]
 for x in m.itertuples():
    f=out/"matrices"/x.file
    assert hashlib.sha256(f.read_bytes()).hexdigest()==x.sha
    with np.load(f) as v:
      q=v["quality"];s=v["strict"];active=v["active"];bars=v["bars"];price=v["price"];ref=v["reference"]
      assert q[0,0] and s[0,0] and np.isfinite(bars[0,5,0]).all() and bars[0,5,0,4]>0
      assert np.isfinite(price[:3,0]).all() and np.isfinite(ref[:3,0]).all() and (price[:3,0]>0).all() and (ref[:3,0]>0).all()
      regular=bool((q[:,1:]|~active[:,1:]).all());strict=bool((s[:,1:]|~active[:,1:]).all())
      rows.append(dict(date=x.date,group=x.group,policy=x.policy,old_regular=x.clean,old_strict=x.strict_clean,new_regular=regular,new_strict=strict,unused_etf_bad=" ".join(v["dates"][~q[:,0]].tolist())))
      m.loc[x.Index,"clean"]=regular;m.loc[x.Index,"strict_clean"]=strict
 pd.DataFrame(rows).to_csv(out/"dependency_coverage.csv",index=False);m.to_csv(out/"matrix_manifest.csv",index=False)
 print(m.groupby(["policy","clean","strict_clean"]).size())
if __name__=="__main__":main()
