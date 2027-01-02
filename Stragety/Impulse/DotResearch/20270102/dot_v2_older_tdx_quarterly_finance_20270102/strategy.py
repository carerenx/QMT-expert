"""Study501: earlier TDX official raw quarterly data, normal ZIP range retrieval."""
from pathlib import Path
import argparse,importlib.util,json,time,urllib.request,hashlib
def main():
 p=argparse.ArgumentParser();p.add_argument("--root",required=True,type=Path);p.add_argument("--out",required=True,type=Path);a=p.parse_args();r=a.root;o=a.out
 source=r/"dot_tdx_fundamental_20270102";spec=importlib.util.spec_from_file_location("zip_reader",source/"remote_zip.py");mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod);mod.R=o/"raw";mod.R.mkdir(parents=True,exist_ok=True)
 manifest=json.loads((source/"financial_source.json").read_text());url="https://data.tdx.com.cn/vipdoc/tdxfin.zip"
 req=urllib.request.Request(url,headers={"User-Agent":"Mozilla/5.0","Referer":"https://www.tdx.com.cn/article/stockfin.html","Range":"bytes=0-0"})
 with urllib.request.urlopen(req,timeout=30) as resp:
  assert resp.status==206 and resp.headers["Content-Range"].startswith("bytes 0-0/") and resp.read()==b"P";L=int(resp.headers["Content-Range"].split("/")[-1]);etag=resp.headers["ETag"]
 u,rng,mem=mod.folder("tdxfin.zip",L)
 names=[f"gpcw{y}{q}.dat" for y in range(2011,2020) for q in ("0331","0630","0930","1231")]
 missing=[n for n in names if n not in mem];assert not missing,missing
 out=[]
 for i,n in enumerate(names):
  a=mod.download(u,rng,mem[n]);out.append(a);(o/"source_manifest.json").write_text(json.dumps(dict(url=u,archive_bytes=L,archive_etag=etag,files=out),indent=2));print(i+1,len(names),n,a["size"],flush=True);time.sleep(.8)
 (o/"proof.json").write_text(json.dumps(dict(files=len(out),first=names[0],last=names[-1],archive_bytes=L,archive_etag=etag,official_page=manifest["official_page"],field_doc=manifest["field_doc"],current_archive_not_original_vintage=True,overlap2019={n:hashlib.sha256((source/n).read_bytes()).hexdigest()==hashlib.sha256((mod.R/n).read_bytes()).hexdigest() for n in names if n.startswith("gpcw2019") and (source/n).exists()}),indent=2))
if __name__=="__main__":main()

